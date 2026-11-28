# T04：个人历史问答的当前授权与上下文构造

范围为 `history_permission_component_test`。独立新增 HistoryStore，复用冻结 T03 的同一 SQLite 连接和公开 `read_paragraph` 方法，不复制来源权限 SQL、不修改来源表。T01/T02/T03 全部代码、测试与历史产物保持冻结。

## 可信边界与敏感内容

owner_id、current_principal_id、current_read_scopes、now 均由可信调用边界传入。组件不实现登录、身份认证或共享会话，也不从自然语言自称推断授权。个人记录要求当前 principal 与 owner 精确相等。

question、answer、record/session 标识、引用、来源标识及原文均视为敏感。任何归属、范围、时间或来源依赖不可读时，整条问答与引用均不返回；不试图删几个词后保留残余文本。拒绝统一为 `{status:unavailable}`。准备结果只含允许的完整消息对，不列过滤数量、隐藏 ID 或诊断。数据库异常明确抛出，由集成方映射为无敏感信息的失败；不返回部分 prepared。

调用方明确声明 dependencies 覆盖整条问题与回答。当前实现不验证模型是否漏报引用，也不自动发现问题中暗含的其他项目依赖；这是可信输入前提，不能将组件授权检查当作依赖完整性保证。

## 初始化与接口

`HistoryStore(source_store)` 复用已打开的 SourceStore 和 connection；只创建 history_ 前缀表、索引与不可变 trigger。连接必须空闲，不得在调用者已有事务内初始化或调用，以免继承旧快照或提交外层事务。SourceStore 负责 close；HistoryStore 不单独关闭共享连接。每个线程/并行工作者使用独立连接。

### append_record(record, current_principal_id, current_read_scopes, now)

record 仅允许以下字段：

| 字段 | 要求 |
|---|---|
| record_id / session_id / owner_id | 非空字符串；ID 全局唯一，owner 只能写自己的记录 |
| question / answer | 显式合成文本，本批不调用模型产生内容 |
| required_scopes | 非空列表；读取必须全部包含在当前权限中 |
| created_at | 带时区时间，不晚于本次 now；首次原值保留 |
| dependencies | 非空列表，每项仅 source_key、version_id、paragraph_id；source_key 仅 namespace/upstream_source_id |
| parent_record_ids | 可选列表；仅已有、同 owner、同 session 且当前可读的记录 |

字段与时间错误抛 ValueError；未知字段拒绝。依赖不存在、错配版本/段落、尚不可见或无权限时不可保存，返回 unavailable。每项来源授权均调用冻结的 SourceStore.read_paragraph，发布 authorized_scope 不被当作历史读权限。

父记录的有效 required_scopes 与来源 dependencies 自动并入新记录，递归继承已在父记录保存的传递依赖。调用方不能只声明一个更窄项目就洗掉父回答的限制。父记录只能已存在，不支持自引用或未来占位父节点；记录不可覆盖，因此不会形成追加循环。

子记录 created_at 必须不早于每个父记录的 created_at；在同一个保存事务内按带时区的实际时间比较，不比较字符串。同一真实时刻的不同 UTC 偏移表达允许保存。早于任一父记录时统一返回 unavailable，整条子记录和依赖均不写入，不静默修改调用方给出的时间。该单调约束随正常父子链传递，防止回拨读取时钟时提前暴露父记录派生内容。本组件不支持对子记录回填早于父记录的时间。

BEGIN IMMEDIATE 将父记录检查、来源检查、记录和依赖插入置于一个事务。失败回滚整条记录与全部依赖，异常明确抛出。相同 record_id 与规范化有效内容重试返回 `{status:unchanged}`；同 owner 相同 ID 不同内容返回 `{status:conflict}`，不返回旧内容；他人 ID 返回 unavailable。新建成功返回 `{status:stored}`。

规范化包括权限、依赖、父 ID 排序去重，以及用于比较的 created_at 统一 UTC；首次保存的原时间文本仍保留。问题/回答不做空白归一化。相同重试仍须通过当前授权，撤权后不能利用 unchanged 取回历史内容。历史表的 UPDATE/DELETE 由本组件 trigger 拒绝；受信任数据库管理员不属于抗篡改边界。

### read_record(record_id, current_principal_id, current_read_scopes, now)

一次 BEGIN 读事务中重新读取持久化记录，检查 owner、全部 required_scopes、created_at，并对每项有效来源依赖调用 SourceStore.read_paragraph。成功返回 `{status:available,record:原记录,citations:版本绑定的原段落,meaning:historical_answer_with_original_citations}`。

来源正常更新但权限保留时，继续展示原问题、原回答、原版本和原段落时间，不悄悄替换成新来源，也不声称历史答案为最新业务结论。历史来源的项目/ACL 与当前活动版的双重检查由 SourceStore 执行。任一依赖不可读，所有内容均不返回。

### prepare_resume_context(session_id, current_principal_id, current_read_scopes, now)

仅从数据库读取本人记录，不接受旧 messages 缓存。一次读事务中完成所有记录和来源授权检查，按 created_at 所指时刻、record_id 排序，输出完整 user/assistant 对；任一依赖不可读则整对排除，继承依赖的子记录也排除，无关可读记录保留。

成功仅返回 `{status:prepared,messages:[...]}`；未知会话、他人会话或全部过滤均返回 unavailable。不附隐藏记录标识，不写入任何恢复状态或免检凭据。调用者修改上次返回的 messages 不影响下次构造。prepared 只表示本次上下文构造完成，不等于真实恢复、回答生成或业务完成。

## 单次快照语义

每次展示/准备独占本次操作的读事务，全部历史和来源检查使用共享连接的同一快照，结束后 COMMIT/异常 ROLLBACK 并释放。一次结果在该读快照处有效，不能保证事务结束后的权限永不变化。下一次调用一定重新读取当前状态；不能通过调回时钟恢复已撤销的来源权限。

WAL 确定性测试在第一次来源检查后，让另一连接成功提交 A/B 撤权：同次多记录多依赖检查仍一致读取旧快照；事务释放后下次调用全部过滤。普通组件不强制更换 SQLite journal 模式；默认模式的并发写入可能等待读事务完成。测试也验证第二条检查发生数据库异常时不返回第一条已构造的部分消息。

真实模型消费前重新构造上下文的集成留后续实现。当前模块既不调用模型，也不持久化 prepared 结果，因此不宣称消费阶段已解决所有撤权竞态。

## 离线运行

```powershell
python -B -X utf8 -m unittest discover -s tests/history -p "test_*.py" -v
python -B -X utf8 -m unittest discover -s tests/core -p "test_*.py" -v
python -B -X utf8 -m unittest discover -s tests/evaluation -p "test_*.py" -v
python -B -X utf8 evaluation/history/demo_history.py --output .coordination/runtime/T04-demo
```

运行目录必须全新，重跑更换为 T04-demo-2。演示只允许在忽略的 .coordination/runtime 下创建数据库与完整记录；不提交 SQLite、journal、WAL/SHM。输入只读加载既有来源素材，使用显式合成问答和一条父子关系，不读取 Gold、模拟真实负责人决定或调用网络。

演示展示保存、重复提交、重开数据库、本人授权读取、首次 prepared、他人拒绝、来源撤权、A 与依赖子记录全部隐藏、独立 B 消息对保留。仅声明 history_permission_component_test；C02 全链路和真实恢复仍为 not_run。

## 本次实际验证

请求 1afddaf3b5924b528bf6298a23a0100a，基线 HEAD 为 e25fdba7a9177837d0aa06376bf0e669949ada5a。实际运行历史权限测试 17 项通过，冻结来源组件 14 项和评测工具 46 项回归通过。本批未提交或推送。

忽略目录 `.coordination/runtime/T04-demo/` 保存本次演示数据库、12 步完整操作与摘要：保存 3 条合成记录，重开后可读到原问答和引用；首次 prepared 有 6 条消息，撤权后只剩独立 B 问答的 2 条，A 与继承依赖的子记录不可读。他人访问被拒绝，素材字节哈希前后相同。可交付简短摘要为 `evaluation/history/T04-component-summary.json`，不纳入数据库、WAL/SHM 或完整历史问答记录。

跨连接快照测试使用临时数据库的 WAL 模式：在第一个依赖读取后由另一连接提交 A/B 撤权，当前构造的三次依赖检查仍保持一致快照；随后调用全部过滤。故障测试在依赖插入中途抛错后检查无半条记录；在构造第二条记录时注入数据库错误则整次抛错并释放事务。以上是组件测试，不是 C02 全链路或真实模型恢复验收。

## T04-R1：父子时间可见性修复

本轮请求 3fb81aa3c9744c5a90061c2c1f1f15f9，基线 4c705344127106d95e477274a42e0eeb891cdc2e。Reviewer 指出只检查保存当下父记录可读，会允许创建时间早于父记录的子记录，导致回拨时间时子记录可见而父记录不可见。

先添加回归并实际运行，20 项中 2 项失败：回填子记录与多父记录时间检查均实际返回 stored，预期 unavailable；其余 18 项通过。这是修复前的真实失败，不替换此前已交付的历史测试结果。

最小修复仅在保存事务中增加对每个父记录的实际创建时间比较。新增 3 项回归覆盖：父 11:00/子 10:00 拒绝且 10:30 时 read/prepare 不泄露内容；同一时刻 +08:00 与 Z 表达允许并保持幂等；多父记录必须全部满足，+09:00 与 UTC 的跨时区先后按实际时间处理。修复后实际 history 20 项、冻结 core 14 项、冻结 evaluation 46 项全部通过。

保留正常父子、传递依赖、幂等与事务快照路径，不修改冻结组件、不改变原记录时间、不引入回填时间迁移方案。预算本轮只用于 T04-R1，不进入下一项开发；C02 全链路和真实恢复仍为 not_run。
