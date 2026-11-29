# byte 比赛方案审阅

当前设计基线 **v0.3 已获 sumire 批准**。现已具备[可直接试用的本地页面](docs/releases/T14-local-web.md)：T01—T14 完成对应阶段验收。完整应用与 C01—C05 业务验收尚未完成。

当前可在浏览器完成：文本导入 → 问答/引用 → 待确认 → 本人输入 → 独立发布 → 原问题新答 → 新旧对照，支持刷新续用。见 [页面说明](docs/implementation/T14-local-web.md)；[终端入口](docs/implementation/T13-terminal-workbench.md)继续可用。

## 开始使用

在仓库根目录运行（真实模式，当前仅合成资料外发授权）：

```powershell
python -B -X utf8 evaluation/app/web.py --workspace my-work --adapter gateway --allow-real
```

打开终端打印的本机地址，默认 http://127.0.0.1:8765/ ，按页面分区操作；按 Ctrl+C 停止。重启同名 workspace 继续，CLI与网页共享数据和预算。网关读取项目 `.env`，不回退原生地址。省略 `--adapter gateway --allow-real` 为离线流程模拟。

从 [v0.3 审阅入口](docs/review-v0.3/00-review-guide.md) 开始，包含 12 项评审回应、搭建大纲、演示与 Gold、模拟原始资料、对照实验协议。

机器定义：[Gold](evaluation/gold-v0.3/suite.json)、[资料](fixtures/knowledge-v0.3/source_documents.json)、[可信来源登记](fixtures/knowledge-v0.3/trusted_sources.json)。[静态校验](docs/review-v0.3/static-validation.json) 仅验证定义一致性，不是运行成绩。

v0.1/v0.2 保留为历史参考，不与新版混用。见 [版本登记](docs/review-baselines.json)。[原始评审问题](docs/critical-review-questions.md) 保持原文。

当前生成源为 [tools/build_review_v03.py](tools/build_review_v03.py)，执行 `python tools/build_review_v03.py` 可重建本版审阅包；它不是评测执行器。直接改输出时应同步生成源，避免重建覆盖。旧 tools/build_review_pack.py 仅对应 v0.2，不应再作为当前入口执行。

双对话协作机制已完成 T01—T08 验收；以下首批审批单保留为历史快照，后续批次以各自独立授权记录为准：[首批审批单](docs/coordination/APPROVAL.md)、[启动/暂停/恢复说明](docs/coordination/RUNBOOK.md)、[通信与故障测试记录](docs/coordination/VERIFICATION.md)。
