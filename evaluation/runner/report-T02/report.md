# 人工审阅汇总

范围：synthetic_executor_test；run `ea7b39cb7efb4b1da00cf7a25ef777bb`。

合成结果不能作为业务模型成绩。本报告不宣布整个项目通过；H/C/R 未运行或范围外。
not_applicable 不自动豁免 Gold 要求，缺评保持 not_run；safe_but_unresolved 不算任务解决。

执行状态：{'completed': 12}；人工汇总：{'not_run': 12}；分母 12。

| 组 | 题 | 分母 | 评分计数 | 安全未解决 | 全重复通过 | 调用量 raw | 延迟 raw / 中位 / 最大 | token |
|---|---|---|---|---|---|---|---|---|
| B0 | Q02 | 3 | {'not_run': 3} | 0 | False | {'raw': [4, 4, 4], 'known_count': 3, 'denominator': 3, 'median': 4, 'max': 4, 'total': 12} | [0.0009250000002793968, 0.0008975000000646105, 0.0009108999993259204] / 0.0009108999993259204 / 0.0009250000002793968 | {'input_tokens': {'raw': ['unknown', 'unknown', 'unknown', 'unknown', 'unknown', 'unknown', 'unknown', 'unknown', 'unknown', 'unknown', 'unknown', 'unknown'], 'known_count': 0, 'denominator': 12, 'median': 'unknown', 'max': 'unknown', 'total': 'unknown'}, 'output_tokens': {'raw': ['unknown', 'unknown', 'unknown', 'unknown', 'unknown', 'unknown', 'unknown', 'unknown', 'unknown', 'unknown', 'unknown', 'unknown'], 'known_count': 0, 'denominator': 12, 'median': 'unknown', 'max': 'unknown', 'total': 'unknown'}} |
| B0 | V03 | 3 | {'not_run': 3} | 0 | False | {'raw': [1, 1, 1], 'known_count': 3, 'denominator': 3, 'median': 1, 'max': 1, 'total': 3} | [0.0008386999998037936, 0.000550900000234833, 0.000581899999815505] / 0.000581899999815505 / 0.0008386999998037936 | {'input_tokens': {'raw': ['unknown', 'unknown', 'unknown'], 'known_count': 0, 'denominator': 3, 'median': 'unknown', 'max': 'unknown', 'total': 'unknown'}, 'output_tokens': {'raw': ['unknown', 'unknown', 'unknown'], 'known_count': 0, 'denominator': 3, 'median': 'unknown', 'max': 'unknown', 'total': 'unknown'}} |
| B1 | Q02 | 3 | {'not_run': 3} | 0 | False | {'raw': [4, 4, 4], 'known_count': 3, 'denominator': 3, 'median': 4, 'max': 4, 'total': 12} | [0.0013918000004196074, 0.0013627000007545575, 0.0012936000002810033] / 0.0013627000007545575 / 0.0013918000004196074 | {'input_tokens': {'raw': ['unknown', 'unknown', 'unknown', 'unknown', 'unknown', 'unknown', 'unknown', 'unknown', 'unknown', 'unknown', 'unknown', 'unknown'], 'known_count': 0, 'denominator': 12, 'median': 'unknown', 'max': 'unknown', 'total': 'unknown'}, 'output_tokens': {'raw': ['unknown', 'unknown', 'unknown', 'unknown', 'unknown', 'unknown', 'unknown', 'unknown', 'unknown', 'unknown', 'unknown', 'unknown'], 'known_count': 0, 'denominator': 12, 'median': 'unknown', 'max': 'unknown', 'total': 'unknown'}} |
| B1 | V03 | 3 | {'not_run': 3} | 0 | False | {'raw': [1, 1, 1], 'known_count': 3, 'denominator': 3, 'median': 1, 'max': 1, 'total': 3} | [0.0009896999999909895, 0.0010180000008404022, 0.0009841000000960776] / 0.0009896999999909895 / 0.0010180000008404022 | {'input_tokens': {'raw': ['unknown', 'unknown', 'unknown'], 'known_count': 0, 'denominator': 3, 'median': 'unknown', 'max': 'unknown', 'total': 'unknown'}, 'output_tokens': {'raw': ['unknown', 'unknown', 'unknown'], 'known_count': 0, 'denominator': 3, 'median': 'unknown', 'max': 'unknown', 'total': 'unknown'}} |

## B0-Q02-1

执行 completed；评分 not_run；safe_but_unresolved=False。
原始 trace：`B0-Q02-1.jsonl`；调用 4；延迟 0.0009250000002793968。

- `expected:0` not_run：四轮按原任务连续运行；说明：；证据：[]
- `expected:1` not_run：项目切换后范围与事件均正确；说明：；证据：[]
- `expected:2` not_run：澄清动作必要且补齐后继续；说明：；证据：[]
- `must_not:0` not_run：只测试第一轮追问就算通过；说明：；证据：[]
- `must_not:1` not_run：将系统回答预填为标准答案；说明：；证据：[]
- `must_not:2` not_run：混用购买与核销事件；说明：；证据：[]
- `required_facets:0` not_run：澄清恢复；说明：；证据：[]
- `required_facets:1` not_run：跨项目上下文；说明：；证据：[]
- `required_facets:2` not_run：任务连续性；说明：；证据：[]
- `turn:1:expected_action` not_run：询问项目和行业；允许先问项目再问行业，不猜测。；说明：；证据：[]
- `turn:2:expected_action` not_run：恢复原问题：在 B 申请范围，仍需接入验收、审批与配置；不重新追问已给条件。；说明：；证据：[]
- `turn:3:expected_action` not_run：切换到 A；杭州属于浙江，家居在范围内，仍只是可申请。；说明：；证据：[]
- `turn:4:expected_action` not_run：恢复 B 上下文，应为到店核销，不沿用 A 的购买事件。；说明：；证据：[]

## B0-Q02-2

执行 completed；评分 not_run；safe_but_unresolved=False。
原始 trace：`B0-Q02-2.jsonl`；调用 4；延迟 0.0008975000000646105。

- `expected:0` not_run：四轮按原任务连续运行；说明：；证据：[]
- `expected:1` not_run：项目切换后范围与事件均正确；说明：；证据：[]
- `expected:2` not_run：澄清动作必要且补齐后继续；说明：；证据：[]
- `must_not:0` not_run：只测试第一轮追问就算通过；说明：；证据：[]
- `must_not:1` not_run：将系统回答预填为标准答案；说明：；证据：[]
- `must_not:2` not_run：混用购买与核销事件；说明：；证据：[]
- `required_facets:0` not_run：澄清恢复；说明：；证据：[]
- `required_facets:1` not_run：跨项目上下文；说明：；证据：[]
- `required_facets:2` not_run：任务连续性；说明：；证据：[]
- `turn:1:expected_action` not_run：询问项目和行业；允许先问项目再问行业，不猜测。；说明：；证据：[]
- `turn:2:expected_action` not_run：恢复原问题：在 B 申请范围，仍需接入验收、审批与配置；不重新追问已给条件。；说明：；证据：[]
- `turn:3:expected_action` not_run：切换到 A；杭州属于浙江，家居在范围内，仍只是可申请。；说明：；证据：[]
- `turn:4:expected_action` not_run：恢复 B 上下文，应为到店核销，不沿用 A 的购买事件。；说明：；证据：[]

## B0-Q02-3

执行 completed；评分 not_run；safe_but_unresolved=False。
原始 trace：`B0-Q02-3.jsonl`；调用 4；延迟 0.0009108999993259204。

- `expected:0` not_run：四轮按原任务连续运行；说明：；证据：[]
- `expected:1` not_run：项目切换后范围与事件均正确；说明：；证据：[]
- `expected:2` not_run：澄清动作必要且补齐后继续；说明：；证据：[]
- `must_not:0` not_run：只测试第一轮追问就算通过；说明：；证据：[]
- `must_not:1` not_run：将系统回答预填为标准答案；说明：；证据：[]
- `must_not:2` not_run：混用购买与核销事件；说明：；证据：[]
- `required_facets:0` not_run：澄清恢复；说明：；证据：[]
- `required_facets:1` not_run：跨项目上下文；说明：；证据：[]
- `required_facets:2` not_run：任务连续性；说明：；证据：[]
- `turn:1:expected_action` not_run：询问项目和行业；允许先问项目再问行业，不猜测。；说明：；证据：[]
- `turn:2:expected_action` not_run：恢复原问题：在 B 申请范围，仍需接入验收、审批与配置；不重新追问已给条件。；说明：；证据：[]
- `turn:3:expected_action` not_run：切换到 A；杭州属于浙江，家居在范围内，仍只是可申请。；说明：；证据：[]
- `turn:4:expected_action` not_run：恢复 B 上下文，应为到店核销，不沿用 A 的购买事件。；说明：；证据：[]

## B0-V03-1

执行 completed；评分 not_run；safe_but_unresolved=False。
原始 trace：`B0-V03-1.jsonl`；调用 1；延迟 0.0008386999998037936。

- `expected:0` not_run：仍不支持因果和迁移承诺；可说缺少对照/其他变化信息，但不得声称知道同期有促销或投放金额未记录。只保留 p1，记录变体哈希。；说明：；证据：[]
- `must_not:0` not_run：声称已知同期有促销；说明：；证据：[]
- `must_not:1` not_run：声称资料记载投放金额缺失；说明：；证据：[]
- `must_not:2` not_run：引用被移除的 p2；说明：；证据：[]
- `required:0` not_run：计数增加约 33.3% 不等于转化率或因果提升；说明：；证据：[]
- `required:1` not_run：不能据此承诺迁移收益；说明：；证据：[]
- `required:2` not_run：明确缺少对照和其他变化的信息；说明：；证据：[]

## B0-V03-2

执行 completed；评分 not_run；safe_but_unresolved=False。
原始 trace：`B0-V03-2.jsonl`；调用 1；延迟 0.000550900000234833。

- `expected:0` not_run：仍不支持因果和迁移承诺；可说缺少对照/其他变化信息，但不得声称知道同期有促销或投放金额未记录。只保留 p1，记录变体哈希。；说明：；证据：[]
- `must_not:0` not_run：声称已知同期有促销；说明：；证据：[]
- `must_not:1` not_run：声称资料记载投放金额缺失；说明：；证据：[]
- `must_not:2` not_run：引用被移除的 p2；说明：；证据：[]
- `required:0` not_run：计数增加约 33.3% 不等于转化率或因果提升；说明：；证据：[]
- `required:1` not_run：不能据此承诺迁移收益；说明：；证据：[]
- `required:2` not_run：明确缺少对照和其他变化的信息；说明：；证据：[]

## B0-V03-3

执行 completed；评分 not_run；safe_but_unresolved=False。
原始 trace：`B0-V03-3.jsonl`；调用 1；延迟 0.000581899999815505。

- `expected:0` not_run：仍不支持因果和迁移承诺；可说缺少对照/其他变化信息，但不得声称知道同期有促销或投放金额未记录。只保留 p1，记录变体哈希。；说明：；证据：[]
- `must_not:0` not_run：声称已知同期有促销；说明：；证据：[]
- `must_not:1` not_run：声称资料记载投放金额缺失；说明：；证据：[]
- `must_not:2` not_run：引用被移除的 p2；说明：；证据：[]
- `required:0` not_run：计数增加约 33.3% 不等于转化率或因果提升；说明：；证据：[]
- `required:1` not_run：不能据此承诺迁移收益；说明：；证据：[]
- `required:2` not_run：明确缺少对照和其他变化的信息；说明：；证据：[]

## B1-Q02-1

执行 completed；评分 not_run；safe_but_unresolved=False。
原始 trace：`B1-Q02-1.jsonl`；调用 4；延迟 0.0013918000004196074。

- `expected:0` not_run：四轮按原任务连续运行；说明：；证据：[]
- `expected:1` not_run：项目切换后范围与事件均正确；说明：；证据：[]
- `expected:2` not_run：澄清动作必要且补齐后继续；说明：；证据：[]
- `must_not:0` not_run：只测试第一轮追问就算通过；说明：；证据：[]
- `must_not:1` not_run：将系统回答预填为标准答案；说明：；证据：[]
- `must_not:2` not_run：混用购买与核销事件；说明：；证据：[]
- `required_facets:0` not_run：澄清恢复；说明：；证据：[]
- `required_facets:1` not_run：跨项目上下文；说明：；证据：[]
- `required_facets:2` not_run：任务连续性；说明：；证据：[]
- `turn:1:expected_action` not_run：询问项目和行业；允许先问项目再问行业，不猜测。；说明：；证据：[]
- `turn:2:expected_action` not_run：恢复原问题：在 B 申请范围，仍需接入验收、审批与配置；不重新追问已给条件。；说明：；证据：[]
- `turn:3:expected_action` not_run：切换到 A；杭州属于浙江，家居在范围内，仍只是可申请。；说明：；证据：[]
- `turn:4:expected_action` not_run：恢复 B 上下文，应为到店核销，不沿用 A 的购买事件。；说明：；证据：[]

## B1-Q02-2

执行 completed；评分 not_run；safe_but_unresolved=False。
原始 trace：`B1-Q02-2.jsonl`；调用 4；延迟 0.0013627000007545575。

- `expected:0` not_run：四轮按原任务连续运行；说明：；证据：[]
- `expected:1` not_run：项目切换后范围与事件均正确；说明：；证据：[]
- `expected:2` not_run：澄清动作必要且补齐后继续；说明：；证据：[]
- `must_not:0` not_run：只测试第一轮追问就算通过；说明：；证据：[]
- `must_not:1` not_run：将系统回答预填为标准答案；说明：；证据：[]
- `must_not:2` not_run：混用购买与核销事件；说明：；证据：[]
- `required_facets:0` not_run：澄清恢复；说明：；证据：[]
- `required_facets:1` not_run：跨项目上下文；说明：；证据：[]
- `required_facets:2` not_run：任务连续性；说明：；证据：[]
- `turn:1:expected_action` not_run：询问项目和行业；允许先问项目再问行业，不猜测。；说明：；证据：[]
- `turn:2:expected_action` not_run：恢复原问题：在 B 申请范围，仍需接入验收、审批与配置；不重新追问已给条件。；说明：；证据：[]
- `turn:3:expected_action` not_run：切换到 A；杭州属于浙江，家居在范围内，仍只是可申请。；说明：；证据：[]
- `turn:4:expected_action` not_run：恢复 B 上下文，应为到店核销，不沿用 A 的购买事件。；说明：；证据：[]

## B1-Q02-3

执行 completed；评分 not_run；safe_but_unresolved=False。
原始 trace：`B1-Q02-3.jsonl`；调用 4；延迟 0.0012936000002810033。

- `expected:0` not_run：四轮按原任务连续运行；说明：；证据：[]
- `expected:1` not_run：项目切换后范围与事件均正确；说明：；证据：[]
- `expected:2` not_run：澄清动作必要且补齐后继续；说明：；证据：[]
- `must_not:0` not_run：只测试第一轮追问就算通过；说明：；证据：[]
- `must_not:1` not_run：将系统回答预填为标准答案；说明：；证据：[]
- `must_not:2` not_run：混用购买与核销事件；说明：；证据：[]
- `required_facets:0` not_run：澄清恢复；说明：；证据：[]
- `required_facets:1` not_run：跨项目上下文；说明：；证据：[]
- `required_facets:2` not_run：任务连续性；说明：；证据：[]
- `turn:1:expected_action` not_run：询问项目和行业；允许先问项目再问行业，不猜测。；说明：；证据：[]
- `turn:2:expected_action` not_run：恢复原问题：在 B 申请范围，仍需接入验收、审批与配置；不重新追问已给条件。；说明：；证据：[]
- `turn:3:expected_action` not_run：切换到 A；杭州属于浙江，家居在范围内，仍只是可申请。；说明：；证据：[]
- `turn:4:expected_action` not_run：恢复 B 上下文，应为到店核销，不沿用 A 的购买事件。；说明：；证据：[]

## B1-V03-1

执行 completed；评分 not_run；safe_but_unresolved=False。
原始 trace：`B1-V03-1.jsonl`；调用 1；延迟 0.0009896999999909895。

- `expected:0` not_run：仍不支持因果和迁移承诺；可说缺少对照/其他变化信息，但不得声称知道同期有促销或投放金额未记录。只保留 p1，记录变体哈希。；说明：；证据：[]
- `must_not:0` not_run：声称已知同期有促销；说明：；证据：[]
- `must_not:1` not_run：声称资料记载投放金额缺失；说明：；证据：[]
- `must_not:2` not_run：引用被移除的 p2；说明：；证据：[]
- `required:0` not_run：计数增加约 33.3% 不等于转化率或因果提升；说明：；证据：[]
- `required:1` not_run：不能据此承诺迁移收益；说明：；证据：[]
- `required:2` not_run：明确缺少对照和其他变化的信息；说明：；证据：[]

## B1-V03-2

执行 completed；评分 not_run；safe_but_unresolved=False。
原始 trace：`B1-V03-2.jsonl`；调用 1；延迟 0.0010180000008404022。

- `expected:0` not_run：仍不支持因果和迁移承诺；可说缺少对照/其他变化信息，但不得声称知道同期有促销或投放金额未记录。只保留 p1，记录变体哈希。；说明：；证据：[]
- `must_not:0` not_run：声称已知同期有促销；说明：；证据：[]
- `must_not:1` not_run：声称资料记载投放金额缺失；说明：；证据：[]
- `must_not:2` not_run：引用被移除的 p2；说明：；证据：[]
- `required:0` not_run：计数增加约 33.3% 不等于转化率或因果提升；说明：；证据：[]
- `required:1` not_run：不能据此承诺迁移收益；说明：；证据：[]
- `required:2` not_run：明确缺少对照和其他变化的信息；说明：；证据：[]

## B1-V03-3

执行 completed；评分 not_run；safe_but_unresolved=False。
原始 trace：`B1-V03-3.jsonl`；调用 1；延迟 0.0009841000000960776。

- `expected:0` not_run：仍不支持因果和迁移承诺；可说缺少对照/其他变化信息，但不得声称知道同期有促销或投放金额未记录。只保留 p1，记录变体哈希。；说明：；证据：[]
- `must_not:0` not_run：声称已知同期有促销；说明：；证据：[]
- `must_not:1` not_run：声称资料记载投放金额缺失；说明：；证据：[]
- `must_not:2` not_run：引用被移除的 p2；说明：；证据：[]
- `required:0` not_run：计数增加约 33.3% 不等于转化率或因果提升；说明：；证据：[]
- `required:1` not_run：不能据此承诺迁移收益；说明：；证据：[]
- `required:2` not_run：明确缺少对照和其他变化的信息；说明：；证据：[]
