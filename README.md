# byte · 多项目团队知识问答 Agent Harness

**🏆 参赛核心提交入口（2026-12-02）：**
- **[参赛作品说明文档（面向业务产品评审）](docs/CONTEST-SUBMISSION.md)** —— 涵盖场景理解、四位一体 Agent Harness 架构创新、暖纸工作台产品设计与克制反目标、真机双轨实测总览。
- **[Benchmark v1.1 真机双轨对照评测报告](docs/BENCHMARK-V1-REPORT.md)** —— 同一 `gpt-6.1-sol` 底座下传统直塞 RAG（**49.8 分 / 2 次严重业务误导**）vs `byte`（首轮封存 **75.0 分** → 1轮契约优化后 **99.0 分 / 0 次严重业务误导**）全量审计账本（配套题集见 [BENCHMARK-CASES-V1.md](docs/BENCHMARK-CASES-V1.md)）。
- **[问题先行门禁与核心产品地基决议](docs/PROBLEM-FIRST-FOUNDATION.md)** —— 起步三问铁律、「知识钩子 + 主动敲门」五项地基修正及「交接桥」红线优先地基封存。

当前定位以[赛题对齐与实现审视（2026-11-30）](docs/CONTEST-ALIGNMENT.md)为核对入口：面向多项目产品与运营团队；团队冲突核验闭环与真实比较测评仍需补齐，主动提醒属于可选增强。原始赛题、项目自定验收门槛和当前实现状态分别说明。

下一阶段按sumire安排聚焦冲突核验、订阅与站内推送，正式比较复测和最终材料留到验收阶段。见[范围与预算审批单](docs/coordination/T20-T22-approval.md)；sumire已批准120分钟/12工作回合与最多60次真实功能实验，新批次独立记账。

本批最新状态：[T20—T22功能候选与停止记录](docs/releases/T20-T22-functional-candidate.md)。T20/T21后端通过日常复审；T22因撤权后冲突候选残留被REJECT，未完成阶段验收。原修复额度已用完，[局部修复补充预算](docs/coordination/T22-final-repair-approval.md)待批准；当前未启动追加开发。

最新功能调整：[T16—T18可用性更新](docs/releases/T16-T18-usability.md)，包括额度与上下文展示、逐结论引用、问答/资料/事项三视图。[人工试用反馈与处理状态](docs/T15人工试用反馈.md)持续更新。

面向使用者的功能说明见 [工作台使用说明](docs/USER-GUIDE.md)，按当前页面功能介绍，不包含指定测试场景或预期答案。

可直接粘贴导入的 [基础知识与更新资料包](docs/knowledge-starter/README.md) 提供 A/B 两项目资料合集、六篇基础资料及四篇更新。

当前设计基线 **v0.3 已获 sumire 批准**。现已具备[支持项目选择与显式追问的本地候选页面](docs/releases/T15-project-followup.md)：T01—T14 完成对应阶段验收，T15 首批候选通过日常审查与小样验证。完整应用与 C01—C05 业务验收尚未完成。

当前网页新增已授权 A/B 项目选择，以及“新问题/继续所选问答”；原追问恢复也保留条件。见 [T15使用与验证](docs/releases/T15-project-followup.md)、[19项覆盖与缺口](docs/implementation/T15-core-coverage.md)。

当前可在浏览器完成：文本导入 → 问答/引用 → 待确认 → 本人输入 → 独立发布 → 原问题新答 → 新旧对照，支持刷新续用。见 [页面说明](docs/implementation/T14-local-web.md)；[终端入口](docs/implementation/T13-terminal-workbench.md)继续可用。

## 开始使用

在仓库根目录运行（真实模式，当前仅合成资料外发授权）：

```powershell
python -B -X utf8 evaluation/app/web.py --workspace my-new-work --adapter gateway --allow-real --projects A B
```

`--projects A B` 仅首次新工作区建立对应本地合成授权，已有配置不自动提升权限；旧默认仍为A。

打开终端打印的本机地址，默认 http://127.0.0.1:8765/ ，按页面分区操作；按 Ctrl+C 停止。重启同名 workspace 继续，CLI与网页共享数据和预算。网关读取项目 `.env`，不回退原生地址。省略 `--adapter gateway --allow-real` 为离线流程模拟。

从 [v0.3 审阅入口](docs/review-v0.3/00-review-guide.md) 开始，包含 12 项评审回应、搭建大纲、演示与 Gold、模拟原始资料、对照实验协议。

机器定义：[Gold](evaluation/gold-v0.3/suite.json)、[资料](fixtures/knowledge-v0.3/source_documents.json)、[可信来源登记](fixtures/knowledge-v0.3/trusted_sources.json)。[静态校验](docs/review-v0.3/static-validation.json) 仅验证定义一致性，不是运行成绩。

v0.1/v0.2 保留为历史参考，不与新版混用。见 [版本登记](docs/review-baselines.json)。[原始评审问题](docs/critical-review-questions.md) 保持原文。

当前生成源为 [tools/build_review_v03.py](tools/build_review_v03.py)，执行 `python tools/build_review_v03.py` 可重建本版审阅包；它不是评测执行器。直接改输出时应同步生成源，避免重建覆盖。旧 tools/build_review_pack.py 仅对应 v0.2，不应再作为当前入口执行。

双对话协作机制已完成 T01—T08 验收；以下首批审批单保留为历史快照，后续批次以各自独立授权记录为准：[首批审批单](docs/coordination/APPROVAL.md)、[启动/暂停/恢复说明](docs/coordination/RUNBOOK.md)、[通信与故障测试记录](docs/coordination/VERIFICATION.md)。
