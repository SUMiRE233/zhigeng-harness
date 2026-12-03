# 知更 提交清单（2026-12-03）

> 一句话：不把知识库当“静态搜索引擎”，而把每一次业务问答变成受控演进的活契约——替多项目团队守住「不串味、不背锅、不漏封网、不断交接」。

## 必交材料

| 材料 | 文件 | 规格 | SHA-256 |
| :--- | :--- | :--- | :--- |
| 离线 Demo | `zhigeng-demo.html` | 86 KB | `3620fe6d7fca030a62068e33d2b0b9e778870a49bc770d6e078dc197dce358b3` |
| 演示视频 | `demo/out/zhigeng-demo.mp4` | 6491 KB | `1949ad32af6c32b4f6af1c5c307bea545799ffeb0891df04c807810049b7961d` |
| 产品说明文档（PDF，推荐） | `docs/CONTEST-SUBMISSION.pdf` | 3332 KB | `061d72e03280fe73c472a21ab99bc887d58c60dc74f9a043ac12db3ac7654c6e` |
| 产品说明文档（Word，可编辑） | `docs/CONTEST-SUBMISSION.docx` | 31 KB | `c735af3bbffad12ed02cf9eb51ff2c34392e8d01bff1eb9845c2920968adc01b` |
| 产品说明文档（Markdown 源） | `docs/CONTEST-SUBMISSION.md` | 28 KB | `640a2df8a5c5cb6bf52664dc06f2d78b75635e1c63344562cd89932406ed42c0` |

## 可选材料

| 材料 | 文件 | 规格 | SHA-256 |
| :--- | :--- | :--- | :--- |
| 全栈代码（已过滤 `.env` / `node_modules` / `.git` / 运行缓存） | `submission/zhigeng-fullstack-code.zip` | 0.96 MB | `5e16daed1ed4855f367a6e04625ed891e3326be04027e8d3f612d55f2bbfa04d` |

## 提交前 5 分钟自检

1. **Demo**：双击 `zhigeng-demo.html`，断网可开；四幕可切换，右上角「证据」可展开；四角色视角可切换。
2. **视频**：播放 `demo/out/zhigeng-demo.mp4`，确认 2:10、1080p、字幕与画面同步。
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
