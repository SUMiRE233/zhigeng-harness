# T09：合成补充来源发布及关联恢复

仅为 synthetic_publication_component_test。来源层加法例外依据冻结的 docs/coordination/T09-iteration.md；旧 publish_batch 不变。其余 T01—T08、版本索引、素材与 Gold 不修改。本人事件经独立发布登记校验后才能发布合成来源；input_recorded 不授予发布权，publication_linked 不表示事项解决或恢复成功。

## 来源公开加法

`SourceStore.new_request_digest(item)` 校验完整 source_item（source_key/document/read_scopes/trusted_source/ingested_at），集合规范化，发布时间、生效时间、接入时间按 UTC 比较，返回 SHA-256。接入时间也参与该请求摘要，不采用旧 publish_batch 的重试时间例外。

`publish_new_once(item,operation_id,operation_digest)` 在单个 BEGIN IMMEDIATE 内检查操作回执、拒绝已存在目标、创建来源版本/发布映射及不可变 source_operations 回执。目标键已存在，即使同文或当前不可读也 conflict；不同操作不能接管。首次失败全部回滚，返回 failed，不创建回执；调用方保留未完成阶段事实。

同操作 ID、同完整请求摘要与 operation_digest 返回原 version_id/release_id，replayed=true，不切换当前活动映射。任一摘要不同返回 conflict。后续 publish_batch 改变活动版本后，旧操作重放只返回原回执，不能回滚当前状态。公开方法是可信管理API，本身不认证发布人；协调层负责授权。旧 publish_batch 的所有行为和旧测试保留。

## 独立发布登记与指令

`LocalPublicationRegistry.set(principal,record)` 仅供可信管理员测试代码配置：active、projects、namespaces、read_scopes、grantable_read_scopes、valid_from、valid_to、revision。有效期半开，范围按精确集合。namespace 必须以 synthetic- 开头且在登记中明确列出。read_scopes 用于核对当前/历史目标版本，grantable_read_scopes 限制新来源可赋予的 ACL；trusted_source.authorized_scope 也不得超出已授予项目。正文自称管理员不会产生权限。

`SyntheticPublication(sources,intake,registry)` 使用同文件数据库，初始化独立 publication_ 表；不查询 sources/versions/confirmation/pending 私有表。所有跨组件操作仅使用 ConfirmationIntake.read_event、SourceStore 的公开方法。认证上下文沿用可信 `{principal_id,authenticated:true}`，永不替换成事件 owner，不提供跨主体管理入口。

指令精确为 command_id、event_id、source_item、created_at。source_item 必须显式完整提供，不从 statement 生成正式结论。创建时间不早于事件首次 received_at、不晚于首次 now；来源 published_at/ingested_at 不早于指令创建，执行时均不晚于执行 now，effective_from 可未来。

## 三个独立阶段

1. `prepare_command(command,auth_context,now)` 重新读取发布登记和本人事件，固定指令及主体、原事件摘要、完整来源请求摘要、正文哈希和唯一 operation_id，提交不可变意图，返回 intent_recorded。同 ID 同规范化内容幂等，不更新原时间或摘要；变更内容 conflict。判断冲突前授权原指令及原事件，竞争插入的未知原记录保守返回 unavailable。
2. `execute(command_id,auth_context,now)` 重新校验当前认证、登记与本人事件；持久化 publication/result_unconfirmed 事实后，使用固定 operation_id 和固定 source_item 调用 publish_new_once。失败或响应丢失保留意图和无敏感正文的阶段事实，仅返回 incomplete/publication_unconfirmed，不能断言零发布，不自动重试。
3. 发布返回后再取得新登记快照和本人事件权限，以公开 read_paragraph 检查原回执绑定版本的每个段落和正文哈希，再独立提交一次 publication_links，只有该提交成功才 publication_linked。关联失败时来源已经可能提交，保持结果待核实；显式 execute 重试取原操作回执后补关联，不凭同文认领、不生成新操作 ID。

不持有协调层外层事务调用 T08 或 SourceStore；before_activate 不承载生产逻辑。每阶段记录可信知识时钟、实际 UTC 墙钟及授权 revision。内存登记采用阶段开始时的快照，不承诺与数据库分布式原子授权；快照校验与提交间仍有撤权窗口，后续阶段和调用重新检查。

## 查询与撤权

`read_command(command_id,auth_context,now)` 重新检查本人事件及发布授权。已关联的结果还须通过当前 ACL 读取原绑定版本，才返回 publication_linked/intent/receipt。未知、他人、事件撤权、发布权撤销或原绑定来源不可读均 unavailable，不附版本等敏感信息。

意图尚未执行时返回 intent_recorded；已经尝试而未关联时最多返回 incomplete/publication_unconfirmed。若无法通过公开读取确认目标当前可读，则保守 unavailable；不会将不可读与不存在的同一结果当成目标为空，也不会推断尚未发布。恢复必须显式 execute，通过原操作回执确认版本。

查询、执行、显式恢复及既有指令 prepare 重试采用同一保守阶段时间门禁：now 不得早于意图首次 received_at、任一已持久化 publication_facts.clock 或关联 linked_at。所有时间解析为带时区实际时刻比较，不使用 ISO 字符串大小或只检查来源元数据。未来阶段事实即使为 failed/unconfirmed，也不能被倒退时钟跳过；早于已知阶段统一 unavailable，不输出回执、不调用发布API、不追加倒退阶段事实。等于该时刻允许，包括其等价时区表达。本接口不重建任意历史阶段视图。

写事务追加阶段事实及关联时再次检查阶段门禁，避免晚阶段已提交后再追加更早的操作时钟。原意图、固定来源时间、操作回执和失败记录不修改。正常后续恢复仍使用原 operation_id 获取原版本，再补一次关联；不能靠改写时间把它伪装为早已完成。

已发布来源不会因后续事件/发布授权撤销而自动删除；来源自身 ACL 独立管理。后续活动版本变化不回退；当前/历史权限不满足时保持未关联，拒绝敏感输出。关系、历史、事项与消费者协议不变，事项仍 pending。

## 复现与边界

```powershell
python -B -X utf8 -m unittest discover -s tests/publication -p "test_*.py" -v
python -B -X utf8 -m unittest discover -s tests/confirmation -p "test_*.py" -v
python -B -X utf8 -m unittest discover -s tests/pending -p "test_*.py" -v
python -B -X utf8 -m unittest discover -s tests/relations -p "test_*.py" -v
python -B -X utf8 -m unittest discover -s tests/consumption -p "test_*.py" -v
python -B -X utf8 -m unittest discover -s tests/history -p "test_*.py" -v
python -B -X utf8 -m unittest discover -s tests/core -p "test_*.py" -v
python -B -X utf8 -m unittest discover -s tests/evaluation -p "test_*.py" -v
python -B -X utf8 evaluation/publication/demo_publication.py --output .coordination/runtime/T09-demo
```

必须使用新运行目录，重跑更换名字。完整命令、事件、段落、数据库和 WAL/SHM/journal 只留忽略 runtime；Git 仅收源码、测试、本文和短摘要。无网络、真实模型、真实业务批准、共享、部署或恢复调用。C02/C03 完整恢复仍为 not_run。授权登记不是身份平台，合成来源不冒充主办方真实政策。

## 本次实际验证

请求 d11e3179b7214bf987f8b9b239021133，基线 HEAD 为 8c4f3dc5f0463e92d8ab3306eb76d4cb53805321。本批 publication 实际 12 项通过；旧 confirmation/pending/relations/consumption/history/core/evaluation 分别 14/12/17/15/20/14/46 项通过。每组退出码和原始日志保存在忽略的 T09-demo/test-results.json 及对应日志；没有只根据整段 shell 的最后退出码宣称旧测试通过。

测试覆盖意图提交故障、来源事务故障、来源提交后丢失响应、关联提交故障与重开恢复。原操作重试返回原版本，后续活动版本不被恢复覆盖；隐藏目标、不同操作目标碰撞与完整请求摘要变化均拒绝。意图之后和来源提交之后撤权均阻止后续阶段，保留已提交来源；当前来源 ACL 撤销后不输出原绑定版本、不补关联。协调生产模块只查自身 publication_ 表，不私查其他组件表或用测试钩子承载生产逻辑。

演示实际完成 7 步：正常 publication_linked、碰撞 conflict、来源已提交但关联故障时 incomplete/publication_unconfirmed；重开后取原回执补关联，原版本数与恢复后版本数均为 3，重复恢复不增加发布或关联，最终正常与恢复指令共 2 条关联。事项仍 pending，素材字节不变。

短摘要为 evaluation/publication/T09-component-summary.json。只对 sources.py 做公开能力及必需 schema 的加法，旧 publish_batch 方法体不变，不修改任何旧测试。数据库和完整证据不提交，仍待独立 Reviewer 验收；真实业务批准与 C02/C03 完整恢复保持 not_run。

## T09-R1：统一阶段时间可见性

请求 9475e14f10ca42eab04680bb4db600de，修复基线 8374061a74603428baaf8fd23097041f79a3944e。原协调端 time-probe-results.json 保留未改；其中 14:00 准备、15:00 关联、14:30 查询错误返回未来 publication_linked/receipt 的事实不被覆盖。

本轮先增加 5 项回归，修复前实际 publication 17 项中 5 项失败、原 12 项通过。修复后 17 项全通过；confirmation/pending/relations/consumption/history/core/evaluation 分别 14/12/17/15/20/14/46 项全通过，各组原始日志和退出码保存于忽略目录 `.coordination/runtime/T09-R1-verification/`。

新增回归涵盖未来关联的 read/execute/prepare 重试拒绝；恰好截止时刻与等价 UTC 表达；来源提交后响应丢失的倒退恢复；关联失败后重开时的倒退恢复；来源事务失败的阶段事实同样阻止倒退重试。拒绝时不重新调用发布、不改变意图或失败事实；正常后续恢复仍取原回执，版本和关联不重复。

原样重跑已核对的协调端 probe_T09_time.py，实际结果为 prepare_at_14=intent_recorded、execute_at_15=publication_linked、read_at_1430_status=unavailable、receipt_visible=false；新输出保存为 T09-R1-verification/probe-after.log。另以全新 T09-demo-R1 目录复核正常演示，恢复前后版本数仍为 3，关联数 2，事项仍 pending。仅修改 T09 协调模块、追加测试与本文，不改来源API、旧素材、旧运行证据或固定时间。仍待独立复审，不进入下一阶段。
