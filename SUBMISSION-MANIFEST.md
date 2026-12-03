# byte 提交清单（2026-12-03）

> 一句话：不把知识库当“静态搜索引擎”，而把每一次业务问答变成受控演进的活契约——替多项目团队守住「不串味、不背锅、不漏封网、不断交接」。

## 必交材料

| 材料 | 文件 | 规格 | SHA-256 |
| :--- | :--- | :--- | :--- |
| 离线 Demo | `byte-demo.html` | 82 KB | `9b580144f02acd97e2e6f96d2647a1c316486bd8bd3bfeabcf281425c8e490a3` |
| 演示视频 | `demo/out/byte-demo.mp4` | 6216 KB | `872f854c83bc76d72c35d8421310389b21e72fcfd26768187da28a753a8da2b4` |
| 产品说明文档（PDF，推荐） | `docs/CONTEST-SUBMISSION.pdf` | 3352 KB | `4041bb3e6e54c579dff5e6fddfa79081752991465e270eee71e4dc1a1527b3c5` |
| 产品说明文档（Word，可编辑） | `docs/CONTEST-SUBMISSION.docx` | 31 KB | `2379b19f384179432278907256d285df6d107e3a22e6d553aabfb459f0ad40f6` |
| 产品说明文档（Markdown 源） | `docs/CONTEST-SUBMISSION.md` | 27 KB | `741c13dbe1102cd955a8883dcb851c655dcb56dd98037ca3ddc25070e101abde` |

## 可选材料

| 材料 | 文件 | 规格 | SHA-256 |
| :--- | :--- | :--- | :--- |
| 全栈代码（已过滤 `.env` / `node_modules` / `.git` / 运行缓存） | `submission/byte-fullstack-code.zip` | 0.97 MB | `c48f08022e724074c519d2a73b540c59077588ca6f4c6450b3965485825cdfeb` |

## 提交前 5 分钟自检

1. **Demo**：双击 `byte-demo.html`，断网可开；四幕可切换，右上角「证据」可展开；四角色视角可切换。
2. **视频**：播放 `demo/out/byte-demo.mp4`，确认 2:34、1080p、字幕与画面同步。
3. **文档**：优先打开 `docs/CONTEST-SUBMISSION.pdf`（14 页，含渲染流程图）；§2「产品逻辑说明」是必填核心。
4. **测试**：`python run_tests.py` → `TOTAL: 321 tests; all green`。
5. **敏感文件**：确认提交包内没有 `.env`、API Key、`.coordination/runtime/`。
6. **口径**：`99.0` 是作者按预设 rubric 自评并把 1 轮局部复测拼回首轮，不是独立盲评；首轮 `75.0` 与 36 次正式调用账本完整保留在 `evidence/benchmark-v1/`。

## 证据索引

- 逐题评分与口径：`evidence/benchmark-v1/scores.json`
- 原始双轨输出：`evidence/benchmark-v1/byte_results_r2.json`、`baseline_results_r2.json`、`byte_results_opt1.json`
- 调用账本：`evidence/benchmark-v1/call_log_r2.json`、`call_log_opt1.json`
- 校验：`evidence/benchmark-v1/SHA256SUMS`
- 评测报告：`docs/BENCHMARK-V1-REPORT.md`
