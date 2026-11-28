# T07：待确认事项创建与当前授权查看

范围仅为 `pending_issue_component_test`，新增 PendingStore；不实现列表、通知、确认提交、发布来源或恢复调用。状态始终由组件固定为 pending，无人回复时反复读取和重开数据库均不改变状态。C02/C03 确认、发布和恢复闭环仍为 not_run。

## 接口与可信边界

`PendingStore(source_store)` 复用冻结 SourceStore 的同一 SQLite 连接，仅新增 pending_ 前缀表与不可变触发器。SourceStore 负责 close。初始化或操作要求连接空闲，不借用调用方已有事务，避免旧授权快照；并发工作者使用独立连接。

身份、权限及带时区 now 由可信调用边界提供。本模块不认证登录身份、不推断自然语言权限，不验证谁有权批准业务决定。事项 ID、owner、问题、缺口、范围、引用和时间均按敏感内容处理。

### create_pending(record, current_principal_id, current_read_scopes, now)

record 精确包含以下字段，未知字段或缺少字段均拒绝：

| 字段 | 要求 |
|---|---|
| issue_id / owner_id | 非空字符串；current_principal_id 必须等于 owner_id |
| question / gap | 非空原始合成问题和明确合成缺口，不使用 Gold 或模型补写 |
| required_confirmation_scopes | 非空字符串集合，仅声明未来需要哪个范围确认 |
| required_read_scopes | 非空字符串集合，当前读取权限必须全部包含 |
| evidence_refs | 非空来源/版本/段落引用集合，规范化排序去重 |
| created_at | 带时区时间，不晚于 now、不早于每份依据的发布时间与接入时间 |

引用精确为 `{source_key:{namespace,upstream_source_id},version_id,paragraph_id}`，拒绝未知字段。所有依据必须真实存在并通过公开 SourceStore.read_paragraph 的当前及绑定版本检查；required_confirmation_scopes 不授予读取权，也不等于发布权已验证。

在一个 BEGIN IMMEDIATE 事务中检查本人归属、全部读取范围和全部依据；初次成功返回 `{status:stored}`。同 ID 规范化同内容返回 `{status:unchanged}`，不同内容为 `{status:conflict}`，不覆盖、不回显原内容。判断重试或冲突前同样检查原事项授权，不能用更窄的新声明或其他 owner 探测旧事项。

规范化包括两个范围集合及引用排序去重，比较用 created_at 的实际 UTC 时刻；保存第一次原时间表达，不静默改写时间或问题空白。created_at 回填到依据可见时间之前被拒绝，即使本次 now 已较晚。组件不接受调用方 state/status，包括 confirmed/resolved 等字段。

输入结构/时间错误抛 ValueError；身份、权限、来源不可用统一返回 `{status:unavailable}`。数据库错误回滚并显式抛出，不返回已保存或部分内容。单条不可变 JSON 记录在事务内完整落库，UPDATE/DELETE 由触发器拒绝。调用方须处理数据库错误，不将底层诊断当用户可见的事项查询响应。

### read_pending(issue_id, current_principal_id, current_read_scopes, now)

每次用一个新 BEGIN 读事务读取持久化事项，检查 owner、created_at、全部 required_read_scopes 以及所有依据当前可读性。成功返回 `{status:available,state:pending,record:原记录}`；不存在、他人、缺权限或任一依据不可用均仅返回 unavailable，不附问题、缺口、ID、范围或隐藏诊断。返回值是独立副本，修改不会污染存储。

旧版本号不能绕过当前来源撤权；回拨时钟不恢复权限。多依据事项只要一份不可读，整条事项隐藏，不做局部文本删改。确认范围不参与读取授权。所有来源检查复用公开方法，不复制来源 ACL SQL，也不新增来源版本或调用消费者。

## 快照与限制

当前身份范围在入口复制；一次读取的全部依据检查复用同一连接读快照，结束 COMMIT/异常 ROLLBACK 并释放。WAL 确定性测试让另一连接在首项依据检查后提交撤权，本次保持一致快照，下次调用重新检查并隐藏。不能承诺返回后的权限永久有效。

调用方显式声明依据覆盖事项，不自动发现缺漏、生成缺口或把某个人的答复升级为正式来源。当前无回复入口、超时自动批准、修改/撤销生命周期和共享事项。组件不防恶意数据库管理员修改 schema，也不将 required_confirmation_scopes 当成身份认证。

## 离线复现

```powershell
python -B -X utf8 -m unittest discover -s tests/pending -p "test_*.py" -v
python -B -X utf8 -m unittest discover -s tests/relations -p "test_*.py" -v
python -B -X utf8 -m unittest discover -s tests/consumption -p "test_*.py" -v
python -B -X utf8 -m unittest discover -s tests/history -p "test_*.py" -v
python -B -X utf8 -m unittest discover -s tests/core -p "test_*.py" -v
python -B -X utf8 -m unittest discover -s tests/evaluation -p "test_*.py" -v
python -B -X utf8 evaluation/pending/demo_pending.py --output .coordination/runtime/T07-demo
```

演示要求全新输出目录，重跑更换 T07-demo-2；完整内容、操作和 SQLite/journal/WAL/SHM 仅留忽略 runtime，不提交。输入只读加载既有来源素材，原问题、缺口与所需确认范围均为显式合成声明，不读取 Gold，不调用模型或网络，不模拟真实业务确认。

示例展示保存、重试、重开、无人回复仍 pending、冲突不覆盖、他人拒绝和来源撤权。摘要从实际结果计算，证据写入失败会显式失败，不伪造运行成功。

## 本次实际验证

请求 6fc1d8e9408a40cfa75ce32121c153f3，基线 HEAD 为 2d7d29bae61f2d6bd9ee4bc13594a2c51339876c。本批 pending 测试实际 12 项通过；冻结 relations/consumption/history/core/evaluation 分别 17/15/20/14/46 项全部通过。未修改冻结组件，未自行提交或派发。

测试覆盖原事项授权不可被新声明绕过、owner 隔离、确认范围不能授予读取权、唯一/多依据撤权、旧版本与回拨时钟、创建时间回填、未知完成状态字段、写入故障回滚、读取中途异常和返回副本隔离。临时数据库 WAL 测试验证单次多依据检查快照一致，下一次调用采用新权限。反复读取与数据库重开不新增来源版本，仍为 pending。

演示实际在 `.coordination/runtime/T07-demo/` 记录 9 步：stored、unchanged、conflict 均符合预期；三次无回复的读取状态均为 pending；他人和撤权后均只返回 unavailable。素材字节哈希前后相同。可交付短摘要为 `evaluation/pending/T07-component-summary.json`；数据库、完整问题与操作记录仅保留在忽略目录。

结果仅为 pending_issue_component_test，仍待独立 Reviewer 验收。C02/C03 的确认、发布、恢复和真实模型调用未运行；预算不在本轮自动重置，也不启动下一任务。
