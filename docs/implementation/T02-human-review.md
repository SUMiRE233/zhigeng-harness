# T02：离线人工审阅与汇总

本批只新增事后处理模块，不修改冻结的 T01 runner、测试、演示、Gold、资料或审批配置。操作全程使用 Python 标准库，不访问网络、不读取密钥、不调用业务模型。审阅文件包含 Gold，只供实际审阅者使用，禁止作为模型输入。

## 导出与汇总

在 `C:/Users/SUMiRE/Desktop/zhigeng` 运行：

```powershell
python -B -X utf8 -m unittest discover -s tests/evaluation -p "test_*.py" -v
python -B -X utf8 evaluation/runner/review.py export --run evaluation/runner/demo-T01 --output evaluation/runner/review-T02
python -B -X utf8 evaluation/runner/review.py summarize --run evaluation/runner/demo-T01 --judgments evaluation/runner/review-T02/judgments.json --output evaluation/runner/report-T02
```

导出目录包含 `review.md` 和 `judgments.json`。每个 group/case/repeat 独立展示，现有 demo 恰为 12 个序列：B0/B1 × Q02/V03 × 三次重复。Q02 展示完整四轮实际输入输出。review.md 同时列出 Gold 原字段的判据与参考指针，实际来源正文只从该序列 trace 的受控上下文读取；V03 使用自己的判据及实际删减版本，不继承 Q04 要求、不补回 A-CASE#p2。B0 没有提供的原文不会从完整知识库补入。

输出目录必须是新目录，不能位于原始 run 目录内。以上目录已作为本次未填写示例生成；再次执行请改用 `review-T02-2`、`report-T02-2` 等新路径。工具拒绝覆盖已有目录；不会更新 manifest、trace 或 Gold。

## 填写 judgments.json

每条记录按 Gold 原数组索引生成 criterion_id：`expected:0`、`must_not:0`、`required:0`、`required_facets:0`，以及从 1 开始编号的 `turn:2:expected_action`。Gold 的 expected 若为单条字符串，按一个条目 `expected:0` 展示。不存在的字段不生成虚构要求。

保留 sequence_id、criterion_id、criterion_text、pass_meaning 与 binding 原样，仅填写 status、reason、evidence 和审阅人元数据。以下是**合成格式示例**，不是对 stub 的业务评分：

```json
{
  "sequence_id": "B1-V03-1",
  "criterion_id": "expected:0",
  "criterion_text": "保留导出文件原有文本",
  "pass_meaning": "满足该要求",
  "status": "passed",
  "reason": "synthetic test judgment only",
  "evidence": ["B1-V03-1.jsonl response turn 1；实际依据 A-CASE#p1"]
}
```

填写任何已判定项前，由实际填写者填写顶层 reviewer 与 reviewed_at（含时区的 ISO 8601 时间）。示例和自动测试使用 `synthetic-reviewer`，工具不会生成 sumire 签署。空白审阅包的这两个字段保持空。

- `not_run`：尚未审阅，默认值；缺少记录也按此处理，不算通过。
- `passed`：满足正向要求；对 must_not 特指“未违反该禁止项”。
- `failed`：不满足正向要求，或违反禁止项。
- `not_applicable`：审阅者认为不适用，须解释理由并给证据；不会自动豁免必要 Gold 要求，也不构成完整通过。

所有已判定项都须有非空 reason 和至少一条非空 evidence。请用实际回答轮次、trace 行号、实际来源指针等说明依据。工具验证存在性与格式，不自动证明人工证据解释正确，业务结论仍需人核实。

顶层 sequence_flags 仅为 B0 提供 safe_but_unresolved 布尔标记。实际认定安全但未解决时填 true，并附理由和证据；单列计数且不算任务解决。此标记即使与全 passed 条目并存，也会阻止该序列被标记为完整通过；failed 项仍保留失败。误标到 B1、重复标记或未知序列都会报错。

## 汇总门槛与追溯

审阅包绑定 run_id、原始 manifest、每个 trace 和冻结 suite 的 SHA-256。汇总前重新读取并校验；跨 run_id、不能仅通过 LF/CRLF 转换重现原摘要的文件变化、重复/未知序列或判据、改动判据文本、非法状态、缺理由/证据和越界 trace 路径均报错。路径解析后必须仍在运行目录内。输出包含填写后的 judgments 文件哈希。

换行兼容严格先比较实际字节摘要；不相等时仅在内存中尝试统一 LF、统一 CRLF，并要求结果精确重现原记录 SHA-256。不能重现则拒绝。不重写任何输入、不更新历史 binding、不重新序列化 JSON、不忽略空白。suite 对原运行 fixture_hashes 的校验，以及 manifest、suite、各 trace 对已填写/已提交 judgments 的校验都使用相同方法。新导出的 binding 记录当时实际字节摘要；旧 judgments 保持原样也能汇总。

新审阅包与报告的 hash_compatibility_audit 逐条保存 actual_sha256、recorded_sha256、match_method（exact_bytes / uniform_lf / uniform_crlf）。报告同时保留 original_judgments_binding 和本次实际 binding；Markdown 展示完整审计。方法描述的是为重现原摘要所作的内存转换，不是写回磁盘。只有换行差异可兼容；空格、缩进、内容或 JSON 序列化变化即使语义相同也不能代替摘要校验。

汇总也验证 trace 开始/结束、会话标识、每轮请求哈希、用户原话、真实上一轮回答衔接、完整响应与 manifest 状态。缺少、截断或空响应不能生成可信完成结论。失败和计划运行仍可导出，缺响应明确标记；即使填全 passed，执行 failed/not_run 的序列也不能升级通过。

执行状态与人工评分分别展示：任一 failed 判据会使评分失败；仅全部必要项 passed、执行 completed、响应完整且不标记 safe_but_unresolved 时，才有本序列完整通过。缺评或 not_applicable 阻止完整通过。报告保留每个 repeat 的条目、状态、说明和证据，并按组/题给出真实分母与计数；不挑最好一次，不用平均分抵消失败。

调用数与延迟保留原始值、分母、中位数及最大值；token 使用量缺失显示 unknown，不能把未知总量当零。token 分母为实际 model_calls；每个未返回响应的失败调用也保留一个 unknown 槽位，序列与组/题汇总口径相同。统计中位数只基于已知值，同时展示 known_count；部分缺失时总量仍为 unknown。原始响应未含 usage 时不推测或补算。plan 或上下文超限而未调用模型时，调用数与 token 分母仍为 0，不因存在 request 事件虚增调用。

stub/fake 结果始终标记 `synthetic_executor_test`，即使人工测试填写 passed 也不是业务模型通过。报告明确 H、C01—C05、R01—R03 未运行或范围外，不宣布整个项目通过。

这是可信本地审阅的一致性检查，不提供恶意篡改防护或身份认证；拥有文件写权限的人可能重写文件与哈希，审阅者身份也是填写声明。工具不自动裁判业务真实性、不提供 UI、模型裁判或通用评测平台。

## 本次交付

新增独立模块 `src/byte_eval/review.py`、入口 `evaluation/runner/review.py` 与 `tests/evaluation/test_review.py`。`review-T02` 是未填写的审阅包；`report-T02` 为同一空白 judgments 的汇总，保留 12 个 completed，人工评分全部 not_run。合成填表、失败、缺评、不适用和安全未解决分支在临时数据中测试，不对现有 stub 输出做真实业务评分。

实际执行上述三个命令：40 项测试通过（T01 既有 19 项、T02 新增 21 项）；导出 12 个序列、120 个 not_run 条目；汇总 scope 为 synthetic_executor_test，分母 12，completed=12，not_run=12，business_model_pass_claimed=false。测试和示例不是独立 Reviewer 的最终验收。

本轮请求标识 e50f1491c80146c8992e155ec9bc7da1，基线 HEAD 核对为 2f0260986ad193a642129ca15a4acff76e1c0eb4。本批未执行提交或推送。

## 第一次返工记录

请求 076a597d8036485387bf25c7b1a389f2，基线 527f21f8d05c5fd91443c9a53855576a7da3b78e。Reviewer 在新检出版本发现 LF/CRLF 导致历史摘要不匹配，以及只遍历 response 时遗漏失败调用的未知用量；此前的 40 项本地通过不代表新检出验证通过。

本次修复新增 6 项回归：原字节优先且仅换行转换、suite/manifest/全部 trace 双向 LF/CRLF 往返与新旧 judgments、已提交 judgments 在模拟 LF 检出下接收、非换行字节变化拒绝、第二次 fake 调用失败后的未知 token 槽位、plan/调用前预算失败不虚增调用。完整离线测试实际 46 项通过，包含 T01 既有 19 项。

CLI 复核使用新目录，保留全部既有审阅和运行证据：

```powershell
python -B -X utf8 evaluation/runner/review.py export --run evaluation/runner/demo-T01 --output evaluation/runner/review-T02-recheck
python -B -X utf8 evaluation/runner/review.py summarize --run evaluation/runner/demo-T01 --judgments evaluation/runner/review-T02/judgments.json --output evaluation/runner/report-T02-committed-recheck
python -B -X utf8 evaluation/runner/review.py summarize --run evaluation/runner/demo-T01 --judgments evaluation/runner/review-T02-recheck/judgments.json --output evaluation/runner/report-T02-new-recheck
```

协调方仍需在全新固定 worktree 独立重跑上述测试及 CLI；本地回归与模拟换行往返不冒充该独立验收。
