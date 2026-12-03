# 知更 提交清单（2026-12-03）

> 一句话：不把知识库当“静态搜索引擎”，而把每一次业务问答变成受控演进的活契约——替多项目团队守住「不串味、不背锅、不漏封网、不断交接」。

## 必交材料

| 材料 | 文件 | 规格 | SHA-256 |
| :--- | :--- | :--- | :--- |
| 离线 Demo | `zhigeng-demo.html` | 85 KB | `95d33b90c06699553fa118e99e9d0655c8ea69b64b74890c0469db4bd2e13d54` |
| 演示视频 | `demo/out/zhigeng-demo.mp4` | 6033 KB | `6426eb9e80bb60bd6397f9baf180e73653e7fe98774f6fcb6d5d136c0a84be6c` |
| 产品说明文档（PDF，推荐） | `docs/CONTEST-SUBMISSION.pdf` | 3332 KB | `ff0ed8d7364d894258b183f1b125efb8c1317802781747fc264b7619690e9fa2` |
| 产品说明文档（Word，可编辑） | `docs/CONTEST-SUBMISSION.docx` | 31 KB | `6d7e57e1ffd075aa754b4f6b5736cd847331e1f3aced99683fe92c862a35ae88` |
| 产品说明文档（Markdown 源） | `docs/CONTEST-SUBMISSION.md` | 28 KB | `0c9ec6a18c01706f17f6bf0abeccb1a4ca333170987a4d62c4942abbd6d6bd68` |

## 可选材料

| 材料 | 文件 | 规格 | SHA-256 |
| :--- | :--- | :--- | :--- |
| 全栈代码（已过滤 `.env` / `node_modules` / `.git` / 运行缓存） | `submission/zhigeng-fullstack-code.zip` | 0.96 MB | `72898be9d7956c377cc8a27c39c0c620ec3e755032d471d0deeeb8299a5be3c5` |

## 提交前 5 分钟自检

1. **Demo**：双击 `zhigeng-demo.html`，断网可开；四幕可切换，右上角「证据」可展开；四角色视角可切换。
2. **视频**：播放 `demo/out/zhigeng-demo.mp4`，确认 2:12、1080p、字幕与画面同步。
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
