# 知更 · 多项目团队知识问答 Agent Harness

> 不把知识库当“静态搜索引擎”，而把每一次业务问答变成**受控演进的活契约**：提问者不完美、知识库不完美、维护者更不完美，系统替团队守住「不串味、不背锅、不漏封网、不断交接」四条生命线。

---

## 提交物（2026-12-03）

| 材料 | 入口 | 说明 |
| :--- | :--- | :--- |
| **产品说明文档**（必读） | [PDF](docs/CONTEST-SUBMISSION.pdf) · [DOCX](docs/CONTEST-SUBMISSION.docx) · [Markdown 源](docs/CONTEST-SUBMISSION.md) | 场景理解、**产品逻辑说明（角色 / 状态机 / 四条流程 / 判定与兜底）**、设计思路、技术实现、评测与边界、演进与 AI 贡献 |
| **离线 Demo** | [zhigeng-demo.html](zhigeng-demo.html) | 单文件、双击即开、断网可用；四幕业务剧 + 四角色视角 + 逐步证据抽屉。关键回答逐字来自真机运行记录，交互为演示编排，不调用模型 |
| **演示视频** | [demo/out/zhigeng-demo.mp4](demo/out/zhigeng-demo.mp4) | 2:50，1920×1080，中文字幕 + 配乐，四张幕前报幕卡，全量 34 镜头；Playwright 录制 + brag 配乐，可重录 |
| **评测报告** | [docs/BENCHMARK-V1-REPORT.md](docs/BENCHMARK-V1-REPORT.md) | 10 题真机双轨、逐题证据、首轮契约缺陷复盘、诚实边界 |
| **题集** | [docs/BENCHMARK-CASES-V1.md](docs/BENCHMARK-CASES-V1.md) | `v1.1` 冻结题集；机器可读 [suite.json](evaluation/benchmark_v1/suite.json) |
| **全栈代码** | [src/](src/) · [evaluation/](evaluation/) · [tests/](tests/) | Python 3.11+ 标准库 + SQLite，零外部重型框架 |
| **提交清单** | [SUBMISSION-MANIFEST.md](SUBMISSION-MANIFEST.md) | 必交/可选材料、SHA-256、提交前自检 |

---

## 一分钟上手

```powershell
# 1) 最省事：双击 zhigeng-demo.html（离线，不依赖 Python / 网络）

# 2) 跑全部 321 项测试（一条命令）
python run_tests.py

# 3) 启动真实工作台（离线确定性模式）
python -B -X utf8 evaluation/app/web.py --workspace demo-work --projects A B
# 浏览器打开 http://127.0.0.1:8765/

# 4) 评测套件干跑（不产生真实网关调用）
python -B -X utf8 evaluation/benchmark_v1/run_benchmark.py --adapter stub --run-name dry-check
```

连接真实模型时读取项目根目录 `.env`，加 `--adapter gateway --allow-real`；`.env` 已被 git 忽略，不随提交包分发。

---

## 真机双轨结果（Benchmark v1.1）

同一底座模型 `gpt-6.1-sol`、同刻世界快照、同一套纯文本业务评分尺：

| 指标 | Baseline（直塞 RAG + 关键词） | 知更 首轮零干预 | 知更 1 轮契约修复后 |
| :--- | ---: | ---: | ---: |
| 加权总分（100） | 49.8 | 75.0 | **99.0** |
| 致命业务误导 | 2 次 | 0 次 | **0 次** |
| 真实调用 | 12 | 18 | 18 + 6（局部复测） |

> **诚实说明**：`99.0` 是作者按预设 rubric 自评，并把 1 轮局部复测（`opt1`）拼回首轮（`r2`）的结果，**不是独立盲评**。首轮 `C01/C03` 的 0 分是内部 `namespace` 契约 fail-closed 拒收，不是业务结论错误；`C05` 首轮 6 分是 `before_after` 被旁支冲突覆盖，修复后 12 分。完整逐题账本与原始切片见评测报告。

---

## 产品逻辑（一页版）

- **5 类效力**：正式归档 / 负责人裁决 / 例会讨论 / 观察战报 / 临时口头回执 / 待核实线索。
- **4 类对象**：问答记录、钩子、敲门单、冲突候选；每类都有显式状态机。
- **3 个判定**：`breaking` 红章冻结、`adjustment` 黄卡提示、`supplement` / `none` 打标或静默。
- **4 条流程**：发布分级 → 按需重算；缺口敲门 → 临时回执 → 正式转正/纠偏；冲突上呈 → 负责人裁决；交接桥红线置顶 → 在途接棒 → 现行规则折叠。
- **一句反目标**：存储、检索、通知、审批都可以用现成产品；只有「这条规则现在还算不算数、它影响了谁、谁该被叫醒」必须自己管。

详见 [产品说明文档 §2](docs/CONTEST-SUBMISSION.md)。

---

## 目录

```
zhigeng-demo.html          单文件离线演示（提交物）
demo/                   演示数据、模板、构建脚本、Playwright 录制脚本、视频
src/byte_app/           问答、订阅/钩子、敲门、交接、团队核验、Web 服务
src/byte_core/          来源版本、发布、确认、历史、关系、待办
evaluation/             评测执行器、题集、既有组件证据
tests/                  19 个功能目录 + 1 个根级测试，321 项 stdlib unittest
docs/                   产品文档、评测报告、题集、问题先行门禁；历史过程文档在 coordination/ 下
run_tests.py            一条命令跑全量测试
```

---

## 已知边界

- **无行业锚点的纯盲误传**：静态读心不可能；系统靠红色熔断让人秒级发现并撤回。
- **中间态 `adjustment`**：未在真机题集覆盖，仅由离线契约单测验证；不夸大泛化。
- **规模**：当前是全量上下文的项目级小语料（≤ 50 篇/项目）；文档规模上去后需要检索/分块降级。
- **权限**：演示用受控角色；生产应接现有账号 / 审批系统。
- **评测**：10 题、单轮、作者自评；没有真实企业用户试点，业务场景为合成。

---

## 历史材料

`docs/coordination/`、`docs/implementation/`、`docs/releases/`、`docs/review-v0.2/`、`docs/review-v0.3/` 是开发过程记录与旧版审阅包，保留用于追溯，不是本次提交入口。当前准绳以本 README、[产品说明文档](docs/CONTEST-SUBMISSION.md)、[评测报告](docs/BENCHMARK-V1-REPORT.md) 为准。
