# byte 比赛方案审阅

当前设计基线 **v0.3 已获 sumire 批准**。T01—T12 已完成对应阶段验收；[T12 主线交付](docs/releases/T12-confirmation-resume.md)记录确认、发布、原问题新回答及真实网关验证。完整应用与 C01—C05 业务验收尚未完成。

当前已接通本人合成资料的 CLI 闭环：原回答 → 待确认 → 显式输入 → 独立授权发布 → 原问题新回答 → 原版本引用与撤权检查。操作见 [T12](docs/implementation/T12-confirmation-resume.md)，前一阶段见 [T10—T11交付](docs/releases/T10-T11-mainline.md)。

从 [v0.3 审阅入口](docs/review-v0.3/00-review-guide.md) 开始，包含 12 项评审回应、搭建大纲、演示与 Gold、模拟原始资料、对照实验协议。

机器定义：[Gold](evaluation/gold-v0.3/suite.json)、[资料](fixtures/knowledge-v0.3/source_documents.json)、[可信来源登记](fixtures/knowledge-v0.3/trusted_sources.json)。[静态校验](docs/review-v0.3/static-validation.json) 仅验证定义一致性，不是运行成绩。

v0.1/v0.2 保留为历史参考，不与新版混用。见 [版本登记](docs/review-baselines.json)。[原始评审问题](docs/critical-review-questions.md) 保持原文。

当前生成源为 [tools/build_review_v03.py](tools/build_review_v03.py)，执行 `python tools/build_review_v03.py` 可重建本版审阅包；它不是评测执行器。直接改输出时应同步生成源，避免重建覆盖。旧 tools/build_review_pack.py 仅对应 v0.2，不应再作为当前入口执行。

双对话协作机制已完成 T01—T08 验收；以下首批审批单保留为历史快照，后续批次以各自独立授权记录为准：[首批审批单](docs/coordination/APPROVAL.md)、[启动/暂停/恢复说明](docs/coordination/RUNBOOK.md)、[通信与故障测试记录](docs/coordination/VERIFICATION.md)。
