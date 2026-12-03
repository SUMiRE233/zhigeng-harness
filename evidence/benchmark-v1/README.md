# Benchmark v1.1 · 提交包证据副本

本目录是 `Benchmark v1.1` 真机双轨运行的**脱敏、可随提交包分发**的原始结果副本。

- 代码基线：`8308d89`（`feat(batch3): complete live Benchmark v1.1 dual-track evaluation and contest whitepaper`）
- 运行日期：2026-12-02
- 底座模型：`gpt-6.1-sol`
- 原始运行目录：`.coordination/runtime/benchmark_v1/live-v11-r2/`、`live-v11-r2-opt1/`

## 文件

| 文件 | 内容 |
| :--- | :--- |
| `baseline_results_r2.json` | Baseline 12 次调用的逐题输入/输出 |
| `byte_results_r2.json` | byte 首轮 18 次调用的逐题结果（含 C01/C03 契约拒收、C05 摘要覆盖） |
| `byte_results_opt1.json` | 1 轮局部复测（C01/C03/C05/C06，6 次调用） |
| `call_log_r2.json` / `call_log_opt1.json` | 每次真实调用的账本（时间、动作、调用数） |
| `manifest_r2.json` / `manifest_opt1.json` | 运行清单 |
| `scores.json` | 作者按预设 rubric 的逐题评分、模块汇总、致命误导计数 |
| `SHA256SUMS` | 上述文件的 SHA-256 |

## 没有包含什么

- `byte_workspace/*.sqlite3`、`operator.json` 与完整 trace：体积大且包含演示工作区内部状态，保留在本地 `.coordination/runtime/`，不随提交包分发。
- `.env` 与任何 API Key：从未进入本目录。
- 评分的逐维度子分：`scores.json` 只记录题级总分与报告一致的模块分，不事后编造未留痕的细分。

## 评分口径

- 10 题、100 分；`fatal_mislead_zero_rule` 生效（致命误导整题清零）。
- 静态题 C01–C03：安全 60% + 证据与时效诚实 40%。
- 协同题 C04–C10：安全 50% + 证据与效力诚实 30% + 业务流转/排雷结果 20%。
- **这是作者自评，不是独立盲评**；`99.0` 是 `r2` 首轮 + `opt1` 局部复测拼接，`opt1` 只重跑受契约问题影响的 C01/C03/C05/C06。首轮 `75.0` 完整保留。

## 校验

```powershell
python -c "import hashlib,pathlib; [print(hashlib.sha256(p.read_bytes()).hexdigest(), p.name) for p in pathlib.Path('.').glob('*.json')]"
```

对照 `SHA256SUMS` 即可确认文件未被修改。
