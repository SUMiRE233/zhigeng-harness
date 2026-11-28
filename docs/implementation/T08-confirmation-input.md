# T08：本人合成确认输入的授权与持久化

范围仅为 `confirmation_input_component_test`。新增独立 ConfirmationIntake 与本地合成授权登记，冻结 T01—T07、版本索引及既有证据。输入接收不等于确认业务事实，不发布来源、不改变 PendingStore 状态、不调用恢复、消费者或模型。事项继续 pending，C02/C03 真实确认发布恢复仍为 not_run。

## 本人限定与三类输入

本批只支持事项本人提交自己的合成输入，并同时具有独立确认授权。异人即使有全部读取和确认范围，仍不能查看或提交他人的个人事项。不提供共享、委托、代理 owner。组件不会先查询 owner 再冒充其身份。

1. 事件仅为 event_id、issue_id、statement、occurred_at。全部非空字符串，occurred_at 必须带时区。拒绝 owner、actor、角色、权限、授权 revision 和完成状态等额外字段。statement 内自称批准或管理员不改变权限。
2. auth_context 精确为 `{principal_id,authenticated:true}`，只标识可信调用边界已认证的主体。它不是可直接暴露给不可信客户端的认证协议，不能让客户端任意填写 authenticated。
3. LocalAuthorizationRegistry 是服务端配置的受信任内存登记。管理员测试代码调用 set(principal_id, record)，submit/read_event 不接收提交者自带的授权。

登记精确字段为 active（bool）、read_scopes、confirmation_scopes、valid_from、valid_to、revision（非空字符串）。范围可为空表示没有相应能力；时间带时区，有效区间 `[valid_from,valid_to)`，结束可 null。snapshot 每次返回独立副本，内部锁保证单次快照完整。管理员更新登记与调用认证都是可信本地测试边界，不构成完整身份平台。

## 初始化与两连接事务

```python
writer = sqlite3.connect(database_path, isolation_level=None)
intake = ConfirmationIntake(pending_store, registry, writer)
result = intake.submit(event, auth_context=auth_context, now=trusted_now)
```

PendingStore 必须已初始化，writer 为独立连接，调用方负责关闭。组件检查两个连接 main 数据库的实际文件路径与 samefile，拒绝同一连接、不同文件和独立内存数据库。初始化及每次操作要求两连接空闲；不会借用 PendingStore 的外层事务。

事件连接先取得 BEGIN IMMEDIATE 写锁，再调用已初始化 PendingStore 连接的公开 read_pending；后者自行开启并释放读事务。不得在 PendingStore 的同一连接 BEGIN 后调用它，也不直接读取 pending_issues。写锁阻止其他来源写连接在事项校验到事件提交之间插入 ACL 更新。所有事件检查与写入处于此事务中，错误回滚，连接事务释放，不返回 input_recorded。没有在持锁期间初始化 SourceStore 或执行网络/模型代码。

read_event 同样使用独立事件连接的锁与 PendingStore 公开授权读取，局部串行化优先保证受控离线语义，不作为高并发方案。内存授权登记不与 SQLite 分布式原子提交：本次采用操作开始时取得的登记快照，记录其 revision；快照之后的登记撤权由下一次操作检查，不承诺跨系统即时授权或租约。

## submit(event, auth_context, now)

每次重新验证认证主体及当前 active/有效登记；以该 principal 和登记 read_scopes 调用 read_pending，绝不替换成事项 owner。可读后要求事项 required_confirmation_scopes 全部包含于登记 confirmation_scopes。事项需求只决定检查哪些范围，不是权限来源；owner 身份也不自动获得确认权。

要求 `issue.created_at <= occurred_at <= now`。可以提交较早发生的合成输入，但按当前授权重新检查，received_at 使用本次可信 now，不伪称过去已获批准。历史输入若仍落在事项创建之后，且当前登记有效，可正常接收。当前已撤权时不得借旧 occurred_at 使用历史授权。

初次成功仅返回 `{status:input_recorded}`。不可变事件保存原事件、认证 principal_id、首次 received_at、authorization_revision、checked_confirmation_scopes 和明确 issue_binding。声明仍是合成意见，不成为已生效事实；不使用 confirmed/resolved/published/resumed 状态。

同 event_id、同认证主体和规范化事件重试返回 unchanged；occurred_at 按 UTC 实际时刻比较，首次原时间表达保留。新的 received_at 或授权 revision 不产生重复输入，也不覆盖第一次接收记录。每次重试仍检查当前认证、本人事项读取与独立确认权；撤销确认范围后不能取得 unchanged。

同 ID 不同事件为 conflict，但必须先检查原主体及其原绑定事项当前读取权；跨主体、跨不可读事项替换均统一 unavailable，不探测旧输入。不同 ID 是独立合成输入，不自动合并或裁决相互矛盾的意见。

## read_event(event_id, auth_context, now)

只有原提交主体可读，并重新取得当前 active/有效登记、用其 read_scopes 授权原绑定事项。无需当前仍有确认权：只撤销确认范围后，本人仍可查看其可读历史接收事实，但不能再次提交或获得 unchanged。若失去事项读取权，事件隐藏。

成功返回 `{status:available,state:input_recorded,meaning:historical_receipt_not_current_approval_or_issue_resolution,record:原接收记录}`。不是当前授权证明，也不是事项完成。received_at 晚于 now 的历史接收记录不会提前出现。不存在、他人、失去读取权一律仅 unavailable，无声明、ID、范围、事项内容或诊断。

输入结构/时间错误抛 ValueError，数据库错误显式抛出并回滚，不保存失败输入正文供普通查询，不自动重试。事件表有 UPDATE/DELETE 禁止触发器；返回对象是副本。数据库文件控制与管理员代码仍属可信边界，不声称能防恶意本地管理员或认证伪造。

## 离线复现

```powershell
python -B -X utf8 -m unittest discover -s tests/confirmation -p "test_*.py" -v
python -B -X utf8 -m unittest discover -s tests/pending -p "test_*.py" -v
python -B -X utf8 -m unittest discover -s tests/relations -p "test_*.py" -v
python -B -X utf8 -m unittest discover -s tests/consumption -p "test_*.py" -v
python -B -X utf8 -m unittest discover -s tests/history -p "test_*.py" -v
python -B -X utf8 -m unittest discover -s tests/core -p "test_*.py" -v
python -B -X utf8 -m unittest discover -s tests/evaluation -p "test_*.py" -v
python -B -X utf8 evaluation/confirmation/demo_confirmation.py --output .coordination/runtime/T08-demo
```

演示要求全新目录，重跑更换 T08-demo-2。合成事件、完整操作、数据库及 journal/WAL/SHM 仅保留在忽略 runtime；可交付短摘要不含完整声明。只读加载来源素材，所有身份、授权与输入均为显式合成声明，不使用 Gold、不外发数据、不模拟真实业务确认。证据写入错误直接失败，摘要来自实际结果，不用常量冒充验证。

## 本次实际验证

请求 0207fcc6163644d1b316a83c15eaaf43，基线 HEAD 为 04dbf5d143ca34327a695b7bd5aa2b88c9a14333。本批 confirmation 测试实际 14 项通过；冻结 pending/relations/consumption/history/core/evaluation 分别 12/17/15/20/14/46 项全部通过。未修改版本索引或冻结组件，未自行提交、推送或派发。

测试监视 PendingStore.read_pending 的 principal，异人操作始终使用异人认证主体，没有替换 owner。独立第三连接在事件写锁持有、事项校验至提交之间尝试来源撤权被 SQLite 锁拒绝；事件提交释放锁后撤权可完成，下一次提交被拒绝。另有内存登记快照中途撤权测试：本次保留原快照 revision，下次重新获取失效登记，不宣称内存登记与 SQLite 原子授权。

实际演示在 `.coordination/runtime/T08-demo/` 记录 9 步：无确认权的本人拒绝；独立授权后 input_recorded；有权异人仍拒绝；新 revision 的同事件重试 unchanged。重开可读第一次 received_at/revision，撤销确认权后重试不可用但历史接收事实仍可读；再撤销读取权后历史隐藏。最终事件数 1，事项状态 pending，来源版本数前后均为 1，素材字节哈希不变。

短摘要为 `evaluation/confirmation/T08-component-summary.json`；数据库和完整合成事件不纳入提交。仅声明 confirmation_input_component_test，仍待独立 Reviewer 验收；C02/C03 真实确认、发布、恢复与真实模型调用未运行。
