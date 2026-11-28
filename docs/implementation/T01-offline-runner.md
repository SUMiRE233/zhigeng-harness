# T01：B0/B1 离线评测执行器

签署：sumire 为本批范围批准人；实现交付待独立 Reviewer 审查。冻结的 v0.3 文档保留审批前快照，本文件不修改其状态。

本执行器只实现输入组装、任务序列运行与证据落盘。CLI 默认 plan，不调用模型；stub 模式使用确定性的本地占位回答，无需 API 密钥和第三方依赖。**这里的测试结果是执行器测试，不是业务模型成绩，也不是 v0.3 Gold 通过。**

## 操作

在仓库根目录执行：

```powershell
python -B -m unittest discover -s tests/evaluation -p "test_*.py" -v
python -B evaluation/runner/run.py --mode stub --cases Q02 V03 --output evaluation/runner/demo-T01
```

演示默认包含 B0/B1、每题三次独立重复，共 12 个序列、30 次本地 stub 调用。输出目录必须不存在；重跑请更换目录，例如 demo-T01-2，执行器不会覆盖已有证据。去掉 `--cases Q02 V03` 则执行全部 14 个序列定义，B0/B1 各三次，共 84 个序列、108 次 stub 调用。

```powershell
python -B evaluation/runner/run.py --cases Q02 --output evaluation/runner/plan-T01
```

上例采用默认 plan：记录首轮输入与未执行用户轮次，不伪造后续 assistant 回答；所有序列和评分仍为 not_run。完整任务的后续输入只有实际得到上一轮输出才能构造。

## 模型输入边界

B0 保留共同的模拟时钟、当前服务端身份、可信会话条件和公开地理条件，不含业务文档或来源登记。B1 按当前快照、发布时间、接入时间和角色过滤，提供全部获授权原文及其对应可信来源登记。未来才生效但已接入的公告可见，保留生效时间，由回答判断目标时间；尚未发布或尚未接入的资料不可见。

V03 仅在该次序列将 A-CASE 替换为冻结的删减副本，校验内容哈希、段落删除和身份；完整来源不同时进入上下文。Q04 等其他序列仍使用原始完整文档。A-CHANNEL/A-UPLOAD 正文虽同，身份与可信元数据按来源 ID 分别处理。

输入使用白名单：资料字段、可信登记字段、用户原话、可信 selected_project。不会将整张 Gold 卡、expected、required、must_not、expected_action、证据答案映射、工作流预期或将来的确认答复放进请求。Q02 中公开的“杭州属于浙江”以明确地理映射输入，不复制 setup 评分文字。所有组使用同一系统提示词。

每个组、任务和重复都有独立 session_id 与消息数组。后续轮次加入该组本次真实 adapter 输出。传给 adapter 的请求为防御性副本，避免 adapter 意外修改跨轮历史。固定配置记录模型标识、adapter、采样参数、输出 token 预算、提示词版本和哈希。上下文预算为 Unicode 字符上限，超限记失败并保留完整请求，不静默裁剪 B1；这不是提供商 token 估算。

## 证据与状态

每个输出目录包含 manifest.json 和每序列一个 JSONL trace。manifest 记录输入文件哈希、运行/结束时间、模拟时钟所在上下文哈希、会话 ID、分组、重复、逐轮状态、调用数、耗时、usage 和错误；完整时钟、角色、来源哈希与原文在原始请求 trace 内。trace 每步写入并 flush，包含实际请求、原始响应内容和元数据、失败及结束事件；manifest 在每个序列结束后更新，运行结束校验冻结输入哈希未变。

执行状态使用 not_run / completed / failed；评分状态独立使用 not_run / passed / failed / not_applicable。完成调用不会自动判 passed。默认没有评分器，stub 全部完成后评分仍为 not_run。评分器是独立注入的可信组件，只在序列完成后读取 Gold 和答案；离线注入评分的结果明确标记 synthetic_executor_test，不称业务成绩。错误中途发生时保留已完成响应与失败请求，停止本序列，继续后续独立序列，不补写成功或丢掉失败样本。

## Adapter 接口与当前限制

`src/byte_eval/runner.py` 定义 AdapterInfo、Response 与 Adapter.generate(messages)。模型适配器只接收消息，不接收 Gold。可用独立 fake/stub 做测试。将来接入真实适配器必须声明 is_real=True，并显式传入 allow_real=True；默认会在创建输出或调用前拒绝。CLI 只提供 plan/stub，没有网络适配器、密钥读取或真实模型选项。本批未运行真实业务模型。

这不是针对不可信 Python 插件的安全沙箱：适配器代码属于调用者信任边界，不能通过伪报 is_real 绕过项目授权。共享 adapter 可以复用客户端，但必须以显式传入的 messages 为唯一会话上下文，不应维护隐藏会话记忆。执行器保证自身序列消息隔离，不控制外部服务的未知状态。

没有实现 H、核心/提醒工作流、应用 UI、通知、向量库、平台集成、自动业务评分或模型优化结论。业务质量、token 成本与模型稳定性须在另行获批真实运行后观察。stub 不伪造 token 使用量；usage 留空表示未知。发生进程强制终止时可能留下未结束的 trace 和上次 checkpoint，不能将其当已完成。原始 trace 只应本地受控保存，不向未授权人员分享。

## 本次离线交付证据

请求 T01 / ba2dd875f78c4a4ebc19248c8596f5f2，核对基线 HEAD 为 c9e19e2a77e27f1347952be5df2130f2cb88ab23。本批未执行提交操作。

- 上述 unittest 命令实际运行 19 项测试，全部通过；其中全量矩阵验证 84 个序列、108 次 stub 调用，业务评分全部 not_run。
- 上述 CLI 演示实际保存于 `evaluation/runner/demo-T01/`：12 个序列 completed，评分 12 个 not_run，冻结输入哈希不变。manifest 与逐序列 JSONL 包含完整原始证据。
- 故障示例保存于 `evaluation/runner/failure-demo-T01/`：在 Q02 第二轮注入本地异常，第一轮响应与第二轮失败请求保留，序列 failed，评分 not_run。相同行为可通过 `test_failure_preserved_and_next_sequence_starts_clean` 重复验证。
- 交付前 `git diff --name-only` 为空；新增文件均位于本请求允许的目录。原始素材、Gold、生成源和审批记录未修改。

这里的通过仅指执行器合同测试；独立评审及业务模型评测尚未发生。
