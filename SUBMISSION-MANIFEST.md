# 知更 提交清单（2026-12-03）

> 一句话：不把知识库当“静态搜索引擎”，而把每一次业务问答变成受控演进的活契约——替多项目团队守住「不串味、不背锅、不漏封网、不断交接」。

## 必交材料

| 材料 | 文件 | 规格 | SHA-256 |
| :--- | :--- | :--- | :--- |
| 离线 Demo | `zhigeng-demo.html` | 86 KB | `3620fe6d7fca030a62068e33d2b0b9e778870a49bc770d6e078dc197dce358b3` |
| 演示视频 | `demo/out/zhigeng-demo.mp4` | 13095 KB | `2c2c0e1f56db22d0668ea1c5ae040606d39ffc4c9d22ef6747aceb8fc53ecdf4` |
| 产品说明文档（PDF，推荐） | `docs/CONTEST-SUBMISSION.pdf` | 3372 KB | `98fa142c80e6ec8cfdd1b4e7873eda33a14afb8c5d94011c73b12a6e5a6a5020` |
| 产品说明文档（Word，可编辑） | `docs/CONTEST-SUBMISSION.docx` | 33 KB | `7e3e2a51500fdac71128b9210299412b0a2b39392876291ec422ff3f0e7c13e3` |
| 产品说明文档（Markdown 源） | `docs/CONTEST-SUBMISSION.md` | 31 KB | `8fc16f8cb3d066adbd9f95ccc8297ec4d6000018ee5ab9c0fe5a289f66129bc8` |

## 可选材料

| 材料 | 文件 | 规格 | SHA-256 |
| :--- | :--- | :--- | :--- |
| 全栈代码（已过滤 `.env` / `node_modules` / `.git` / 运行缓存） | `submission/zhigeng-fullstack-code.zip` | 0.97 MB | `94cfa67e56659556913ba3e8548a1ac0c58845626253b9c2d6b647d83162c840` |

## 提交前 5 分钟自检

1. **Demo**：双击 `zhigeng-demo.html`，断网可开；四幕可切换，右上角「证据」可展开；四角色视角可切换。
2. **视频**：播放 `demo/out/zhigeng-demo.mp4`，确认 2:50、1080p、字幕与配乐同步；音乐署名见 `demo/out/zhigeng-demo-audio-credits.txt`。
3. **文档**：优先打开 `docs/CONTEST-SUBMISSION.pdf`（16 页，含渲染流程图与 Prompt/样例附录）；§2「产品逻辑说明」是必填核心。
4. **测试**：`python run_tests.py` → `TOTAL: 321 tests; all green`。
5. **敏感文件**：确认提交包内没有 `.env`、API Key、`.coordination/runtime/`。
6. **口径**：`99.0` 是作者按预设 rubric 自评并把 1 轮局部复测拼回首轮，不是独立盲评；首轮 `75.0` 与 36 次正式调用账本完整保留在 `evidence/benchmark-v1/`。

## 证据索引

- 逐题评分与口径：`evidence/benchmark-v1/scores.json`
- 原始双轨输出：`evidence/benchmark-v1/byte_results_r2.json`、`baseline_results_r2.json`、`byte_results_opt1.json`
- 调用账本：`evidence/benchmark-v1/call_log_r2.json`、`call_log_opt1.json`
- 校验：`evidence/benchmark-v1/SHA256SUMS`
- 评测报告：`docs/BENCHMARK-V1-REPORT.md`
