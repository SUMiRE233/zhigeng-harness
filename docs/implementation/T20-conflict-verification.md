# T20：显式冲突核验与原问题重答

本轮提供实际 WebApp/HTTP API 后端，默认个人工作台行为不变；完整页面由 T22 接入。全部资料、角色和决策均为合成演示设定，不代表真实组织批准。

## 启动与身份边界

沿用本地网页入口和同一个 workspace，分别通过服务器启动参数 `--team-session requester`、`contributor`、`verifier_a` 或 `verifier_b` 选择固定身份。身份只能由本地可信启动配置选择，HTTP 请求不能提交或替换 principal/role。各角色可用不同端口。可选本地可信 `operator.json.team_authorizations` 登记 active、projects、decision_scopes 和有效时间；默认核验范围为 `retail-applications`，A/B 核验人员互相隔离。本轮是本地合成角色配置，不是生产登录系统。

原个人 HistoryStore owner 检查不变。提问者显式创建事项后，共享的是独立核验任务中的问题、候选冲突和引用投影。每次读取都检查原提问者和当前核验者的项目授权、所有父依赖及原始段落当前权限；核验人员不能读取原私有历史。

## HTTP 操作

沿用原 POST 的 Host、Origin、跨站 token 校验和 JSON 封装，各 action 的数据为：

- `verify_ask`：`question`、`project`。真实请求与估算共用 verification 模式组装；模型必须返回原文引用和显式 conflict_candidates，不猜测旧记录的绑定。
- `verify_start`：`record_id`、零起始 `candidate_index`。仅原回答 owner 可创建核验事项。
- `verify_tasks`：空对象。返回当前可授权读取的事项与原文投影。
- `verify_decide`：`decision` 对象，含 decision_id、task_id、scope、conclusion、reason、dispositions、effective_from、effective_to。每条 disposition 包含 evidence_index（从 1 开始）、status（current/limited/superseded）和 applicability；必须逐条覆盖原证据。空泛的“已确认”不能发布。
- `verify_resume`：`task_id`、`attempt_id`。仅原提问者恢复原问题、项目、原条件和父依赖；同 attempt 重放不再生成。

决策由具有独立范围授权的核验者一次提交，先保留意图再通过来源公开 API 幂等发布，并保留发布回执。决策源包含核验者、范围、日期、逐项依据处置及原引用，不改写旧来源或原回答。来源发布和后续关联不是跨组件原子事务；中途失败明确保留 publication_incomplete，当前不提供自动修复或重试。

未来生效、已过期、撤权、没有回复或资料不全均不触发有效重答。重答前再次检查原历史、全部依赖、核验者授权和决策当前版本。成功必须保存新回答、引用新决策且没有当前仍未决的冲突；否则保留 incomplete/conflict_unresolved，不冒充业务解决。原回答保留，生成失败或未知状态不会自动重复外发。T21 的订阅提醒不属于本轮。

## 离线验证与协调端实验

`python -B -X utf8 -m unittest discover -s tests/team -p "test_*.py" -q`：6 项通过，包含实际 HTTP Handler 的无网络驱动、独立授权、私有历史隔离、撤权、未来生效、幂等与失败重放。

`python -B -X utf8 evaluation/app/experiment_team.py --output .coordination/runtime/T20-fake-demo`：合成闭环完成，两次假适配器调用，五项负向检查通过。summary.json、steps.json、adapter-calls.json 保留完整证据；这只验证契约和流程，不证明真实模型理解或业务验收通过。

协调端可向 `run_experiment(output, adapter)` 注入带共享批次账本的真实适配器；必须由协调端执行全阶段 60 次上限及单发布最多 3 次的控制。此驱动不会自行读取真实 .env，不自动重试；如未产生冲突候选会诚实停止，语义结果仍需人工审阅。原 workspace 999 次持久上限不变。Builder 本轮真实模型调用为 0。

## 首轮修复：R1 / R2 / R3

已有决定 ID 或事项发生碰撞时，先检查全部命中记录的原事项、recorded_at 和来源当前可读性，再判断幂等或冲突；无权命中统一 unavailable，不通过 conflict 暴露其他项目已有记录。

verification 候选增加显式 status：unresolved 为当前未决；resolved_historical 为有效决定已经处置的历史矛盾，必须用 resolution_citation_indices 引用具体决定。保留 summary、原引用和全部候选，不按“存在决定”清空冲突。恢复成功还要求历史已处理候选引用的是本事项当前有效决定；任何未决候选仍阻止完成。旧记录没有 status 时保守视为 unresolved，读取兼容，不修改历史。已处理历史候选不能再次发起核验。

实验 seed 返回 evidence_roles，其中每项通过 source_key、version_id、paragraph_id 完整绑定合成来源的 pause/continue 角色；这些角色映射只用于构造合成核验者决定，不进入问答资料或提示。decision(task_id, evidence, evidence_roles) 按实际候选引用身份生成处置，不再按数组位置分配。未知身份直接拒绝。原暂停与受理通知正文不改，原失败证据保留。

新增回归覆盖跨项目决定碰撞、撤权及未来记录碰撞；已处理历史与真正未决、旧契约缺省状态、混合候选、错误决定绑定；完整引用身份变化拒绝；正序和倒序引用均经实际 WebApp 完成离线实验。修复后的真实模型复验由协调端执行，离线合同测试不能代替语义验收。
