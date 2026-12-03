# byte 提交清单（2026-12-03）

> 一句话：不把知识库当“静态搜索引擎”，而把每一次业务问答变成受控演进的活契约——替多项目团队守住「不串味、不背锅、不漏封网、不断交接」。

## 必交材料

| 材料 | 文件 | 规格 | SHA-256 |
| :--- | :--- | :--- | :--- |
| 离线 Demo | `byte-demo.html` | 82 KB | `c1def780c026060ecdb3504a7715c6baabe9212be1445e1640d87840230fa900` |
| 演示视频 | `demo/out/byte-demo.mp4` | 6033 KB | `734afcad392d0aa1757b290bc46b8cf0f739d27c2dbf3943e9814760c32a4880` |
| 产品说明文档（源） | `docs/CONTEST-SUBMISSION.md` | 27 KB | `741c13dbe1102cd955a8883dcb851c655dcb56dd98037ca3ddc25070e101abde` |
| 产品说明文档（Word） | `docs/CONTEST-SUBMISSION.docx` | 31 KB | `2379b19f384179432278907256d285df6d107e3a22e6d553aabfb459f0ad40f6` |

## 可选材料

| 材料 | 文件 | 规格 | SHA-256 |
| :--- | :--- | :--- | :--- |
| 全栈代码（已过滤 `.env` / `node_modules` / `.git` / 运行缓存） | `submission\byte-fullstack-code.zip` | 0.97 MB | `91f85a921cbba618d7acd2da9e38c8d5153741d92eb7ee40082c74a3ec0f8097` |

## 提交前 5 分钟自检

1. **Demo**：双击 `byte-demo.html`，断网可开；四幕可切换，右上角「证据」可展开；四角色视角可切换。
2. **视频**：播放 `demo/out/byte-demo.mp4`，确认 2:34、1080p、字幕与画面同步。
3. **文档**：优先打开 `docs/CONTEST-SUBMISSION.docx`；§2「产品逻辑说明」是必填核心，包含角色矩阵、四类状态机、四条流程、判定与兜底。
4. **测试**：`python run_tests.py` → `TOTAL: 321 tests; all green`。
5. **敏感文件**：确认提交包内没有 `.env`、API Key、`.coordination/runtime/`。
6. **口径**：`99.0` 是作者按预设 rubric 自评并把 1 轮局部复测拼回首轮，不是独立盲评；首轮 `75.0` 与 36 次正式调用账本完整保留在 `evidence/benchmark-v1/`。

## 证据索引

- 逐题评分与口径：`evidence/benchmark-v1/scores.json`
- 原始双轨输出：`evidence/benchmark-v1/byte_results_r2.json`、`baseline_results_r2.json`、`byte_results_opt1.json`
- 调用账本：`evidence/benchmark-v1/call_log_r2.json`、`call_log_opt1.json`
- 校验：`evidence/benchmark-v1/SHA256SUMS`
- 评测报告：`docs/BENCHMARK-V1-REPORT.md`
