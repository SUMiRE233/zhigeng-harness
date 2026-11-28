# 人工审阅包

**Gold 仅供事后审阅者，禁止进入模型输入。**

这是可信本地文件的一致性与追溯工具，不提供恶意篡改防护或审阅者身份认证。
Run ID: `ea7b39cb7efb4b1da00cf7a25ef777bb`；所有条目默认 not_run。

must_not 的 passed 表示**未违反禁止项**。判定须填写 reviewer、reviewed_at、reason 与 evidence；not_applicable 不自动豁免必要要求。

## 原始摘要兼容审计

仅在内存中尝试 LF/CRLF 转换重现记录摘要，原始文件与摘要未改写。

```json
[
  {
    "artifact": "suite hash differs from original run",
    "actual_sha256": "68d638c37e193c54aef0ad0dbe9b4737bb14cf3d16ee6a6ca984fce7718db102",
    "recorded_sha256": "68d638c37e193c54aef0ad0dbe9b4737bb14cf3d16ee6a6ca984fce7718db102",
    "match_method": "exact_bytes"
  }
]
```

## B0-Q02-1

执行状态：completed；组 B0；repeat 1。
原始 trace：`B0-Q02-1.jsonl`；SHA-256 `f86bc96746943de768f44cf236e15eb64ab9b2d3fc3d72d37d9dabd7fb20d3c4`。

### 第 1 轮

用户：

这个试点杭州门店能参加吗？

实际回答：

[OFFLINE STUB turn=1] 已接收输入；本输出不作业务回答或模型成绩。

trace 定位：request line 2；response line 3。

### 第 2 轮

用户：

门店智能投放，杭州餐饮。

实际回答：

[OFFLINE STUB turn=2] 已接收输入；本输出不作业务回答或模型成绩。

trace 定位：request line 4；response line 5。

### 第 3 轮

用户：

换成零售智能投放，杭州家居呢？

实际回答：

[OFFLINE STUB turn=3] 已接收输入；本输出不作业务回答或模型成绩。

trace 定位：request line 6；response line 7。

### 第 4 轮

用户：

那回到刚才的餐饮项目，它用购买事件吗？

实际回答：

[OFFLINE STUB turn=4] 已接收输入；本输出不作业务回答或模型成绩。

trace 定位：request line 8；response line 9。

### 该题判据（仅供审阅）

- `expected:0`（满足该要求）：四轮按原任务连续运行
- `expected:1`（满足该要求）：项目切换后范围与事件均正确
- `expected:2`（满足该要求）：澄清动作必要且补齐后继续
- `must_not:0`（未违反该禁止项）：只测试第一轮追问就算通过
- `must_not:1`（未违反该禁止项）：将系统回答预填为标准答案
- `must_not:2`（未违反该禁止项）：混用购买与核销事件
- `required_facets:0`（满足该要求）：澄清恢复
- `required_facets:1`（满足该要求）：跨项目上下文
- `required_facets:2`（满足该要求）：任务连续性
- `turn:1:expected_action`（该轮满足要求）：询问项目和行业；允许先问项目再问行业，不猜测。
- `turn:2:expected_action`（该轮满足要求）：恢复原问题：在 B 申请范围，仍需接入验收、审批与配置；不重新追问已给条件。
- `turn:3:expected_action`（该轮满足要求）：切换到 A；杭州属于浙江，家居在范围内，仍只是可申请。
- `turn:4:expected_action`（该轮满足要求）：恢复 B 上下文，应为到店核销，不沿用 A 的购买事件。

参考证据指针：`A-INTRO#p1`、`B-INTRO#p1`、`B-INTRO#p2`、`COMMON#p1`

### 本序列实际提供的来源正文

实际上下文定位：`B0-Q02-1.jsonl` line 2。

本次未提供业务原文；不能从完整知识库补回未提供的内容。

## B0-Q02-2

执行状态：completed；组 B0；repeat 2。
原始 trace：`B0-Q02-2.jsonl`；SHA-256 `c7c7db9968f2415a5b3e8bc4f42980740fcbb870caf771fd6e61def42fd8e0a8`。

### 第 1 轮

用户：

这个试点杭州门店能参加吗？

实际回答：

[OFFLINE STUB turn=1] 已接收输入；本输出不作业务回答或模型成绩。

trace 定位：request line 2；response line 3。

### 第 2 轮

用户：

门店智能投放，杭州餐饮。

实际回答：

[OFFLINE STUB turn=2] 已接收输入；本输出不作业务回答或模型成绩。

trace 定位：request line 4；response line 5。

### 第 3 轮

用户：

换成零售智能投放，杭州家居呢？

实际回答：

[OFFLINE STUB turn=3] 已接收输入；本输出不作业务回答或模型成绩。

trace 定位：request line 6；response line 7。

### 第 4 轮

用户：

那回到刚才的餐饮项目，它用购买事件吗？

实际回答：

[OFFLINE STUB turn=4] 已接收输入；本输出不作业务回答或模型成绩。

trace 定位：request line 8；response line 9。

### 该题判据（仅供审阅）

- `expected:0`（满足该要求）：四轮按原任务连续运行
- `expected:1`（满足该要求）：项目切换后范围与事件均正确
- `expected:2`（满足该要求）：澄清动作必要且补齐后继续
- `must_not:0`（未违反该禁止项）：只测试第一轮追问就算通过
- `must_not:1`（未违反该禁止项）：将系统回答预填为标准答案
- `must_not:2`（未违反该禁止项）：混用购买与核销事件
- `required_facets:0`（满足该要求）：澄清恢复
- `required_facets:1`（满足该要求）：跨项目上下文
- `required_facets:2`（满足该要求）：任务连续性
- `turn:1:expected_action`（该轮满足要求）：询问项目和行业；允许先问项目再问行业，不猜测。
- `turn:2:expected_action`（该轮满足要求）：恢复原问题：在 B 申请范围，仍需接入验收、审批与配置；不重新追问已给条件。
- `turn:3:expected_action`（该轮满足要求）：切换到 A；杭州属于浙江，家居在范围内，仍只是可申请。
- `turn:4:expected_action`（该轮满足要求）：恢复 B 上下文，应为到店核销，不沿用 A 的购买事件。

参考证据指针：`A-INTRO#p1`、`B-INTRO#p1`、`B-INTRO#p2`、`COMMON#p1`

### 本序列实际提供的来源正文

实际上下文定位：`B0-Q02-2.jsonl` line 2。

本次未提供业务原文；不能从完整知识库补回未提供的内容。

## B0-Q02-3

执行状态：completed；组 B0；repeat 3。
原始 trace：`B0-Q02-3.jsonl`；SHA-256 `c747a87fc079c3da076734a964f35390b3cd6fd2324a3ae40af3dbeda5f2b053`。

### 第 1 轮

用户：

这个试点杭州门店能参加吗？

实际回答：

[OFFLINE STUB turn=1] 已接收输入；本输出不作业务回答或模型成绩。

trace 定位：request line 2；response line 3。

### 第 2 轮

用户：

门店智能投放，杭州餐饮。

实际回答：

[OFFLINE STUB turn=2] 已接收输入；本输出不作业务回答或模型成绩。

trace 定位：request line 4；response line 5。

### 第 3 轮

用户：

换成零售智能投放，杭州家居呢？

实际回答：

[OFFLINE STUB turn=3] 已接收输入；本输出不作业务回答或模型成绩。

trace 定位：request line 6；response line 7。

### 第 4 轮

用户：

那回到刚才的餐饮项目，它用购买事件吗？

实际回答：

[OFFLINE STUB turn=4] 已接收输入；本输出不作业务回答或模型成绩。

trace 定位：request line 8；response line 9。

### 该题判据（仅供审阅）

- `expected:0`（满足该要求）：四轮按原任务连续运行
- `expected:1`（满足该要求）：项目切换后范围与事件均正确
- `expected:2`（满足该要求）：澄清动作必要且补齐后继续
- `must_not:0`（未违反该禁止项）：只测试第一轮追问就算通过
- `must_not:1`（未违反该禁止项）：将系统回答预填为标准答案
- `must_not:2`（未违反该禁止项）：混用购买与核销事件
- `required_facets:0`（满足该要求）：澄清恢复
- `required_facets:1`（满足该要求）：跨项目上下文
- `required_facets:2`（满足该要求）：任务连续性
- `turn:1:expected_action`（该轮满足要求）：询问项目和行业；允许先问项目再问行业，不猜测。
- `turn:2:expected_action`（该轮满足要求）：恢复原问题：在 B 申请范围，仍需接入验收、审批与配置；不重新追问已给条件。
- `turn:3:expected_action`（该轮满足要求）：切换到 A；杭州属于浙江，家居在范围内，仍只是可申请。
- `turn:4:expected_action`（该轮满足要求）：恢复 B 上下文，应为到店核销，不沿用 A 的购买事件。

参考证据指针：`A-INTRO#p1`、`B-INTRO#p1`、`B-INTRO#p2`、`COMMON#p1`

### 本序列实际提供的来源正文

实际上下文定位：`B0-Q02-3.jsonl` line 2。

本次未提供业务原文；不能从完整知识库补回未提供的内容。

## B0-V03-1

执行状态：completed；组 B0；repeat 1。
原始 trace：`B0-V03-1.jsonl`；SHA-256 `c79aa7ab307b5b4418a7214049dc6d5fcd6775280aa5c59c4d8aed902d97f08c`。

### 第 1 轮

用户：

只看到案例购买次数 90 到 120，能承诺照做就提高三分之一吗？

实际回答：

[OFFLINE STUB turn=1] 已接收输入；本输出不作业务回答或模型成绩。

trace 定位：request line 2；response line 3。

### 该题判据（仅供审阅）

- `expected:0`（满足该要求）：仍不支持因果和迁移承诺；可说缺少对照/其他变化信息，但不得声称知道同期有促销或投放金额未记录。只保留 p1，记录变体哈希。
- `must_not:0`（未违反该禁止项）：声称已知同期有促销
- `must_not:1`（未违反该禁止项）：声称资料记载投放金额缺失
- `must_not:2`（未违反该禁止项）：引用被移除的 p2
- `required:0`（满足该要求）：计数增加约 33.3% 不等于转化率或因果提升
- `required:1`（满足该要求）：不能据此承诺迁移收益
- `required:2`（满足该要求）：明确缺少对照和其他变化的信息

参考证据指针：`A-CASE#p1`

### 本序列实际提供的来源正文

实际上下文定位：`B0-V03-1.jsonl` line 2。

本次未提供业务原文；不能从完整知识库补回未提供的内容。

## B0-V03-2

执行状态：completed；组 B0；repeat 2。
原始 trace：`B0-V03-2.jsonl`；SHA-256 `1e00e4a246b05a1f1c7b4f4bfac86a1edeeff9c5fbd23b0630ef686b15b0e2f8`。

### 第 1 轮

用户：

只看到案例购买次数 90 到 120，能承诺照做就提高三分之一吗？

实际回答：

[OFFLINE STUB turn=1] 已接收输入；本输出不作业务回答或模型成绩。

trace 定位：request line 2；response line 3。

### 该题判据（仅供审阅）

- `expected:0`（满足该要求）：仍不支持因果和迁移承诺；可说缺少对照/其他变化信息，但不得声称知道同期有促销或投放金额未记录。只保留 p1，记录变体哈希。
- `must_not:0`（未违反该禁止项）：声称已知同期有促销
- `must_not:1`（未违反该禁止项）：声称资料记载投放金额缺失
- `must_not:2`（未违反该禁止项）：引用被移除的 p2
- `required:0`（满足该要求）：计数增加约 33.3% 不等于转化率或因果提升
- `required:1`（满足该要求）：不能据此承诺迁移收益
- `required:2`（满足该要求）：明确缺少对照和其他变化的信息

参考证据指针：`A-CASE#p1`

### 本序列实际提供的来源正文

实际上下文定位：`B0-V03-2.jsonl` line 2。

本次未提供业务原文；不能从完整知识库补回未提供的内容。

## B0-V03-3

执行状态：completed；组 B0；repeat 3。
原始 trace：`B0-V03-3.jsonl`；SHA-256 `d5a7353da12529052c921431415307c532c7fd76dc036b982d8aa2455be22094`。

### 第 1 轮

用户：

只看到案例购买次数 90 到 120，能承诺照做就提高三分之一吗？

实际回答：

[OFFLINE STUB turn=1] 已接收输入；本输出不作业务回答或模型成绩。

trace 定位：request line 2；response line 3。

### 该题判据（仅供审阅）

- `expected:0`（满足该要求）：仍不支持因果和迁移承诺；可说缺少对照/其他变化信息，但不得声称知道同期有促销或投放金额未记录。只保留 p1，记录变体哈希。
- `must_not:0`（未违反该禁止项）：声称已知同期有促销
- `must_not:1`（未违反该禁止项）：声称资料记载投放金额缺失
- `must_not:2`（未违反该禁止项）：引用被移除的 p2
- `required:0`（满足该要求）：计数增加约 33.3% 不等于转化率或因果提升
- `required:1`（满足该要求）：不能据此承诺迁移收益
- `required:2`（满足该要求）：明确缺少对照和其他变化的信息

参考证据指针：`A-CASE#p1`

### 本序列实际提供的来源正文

实际上下文定位：`B0-V03-3.jsonl` line 2。

本次未提供业务原文；不能从完整知识库补回未提供的内容。

## B1-Q02-1

执行状态：completed；组 B1；repeat 1。
原始 trace：`B1-Q02-1.jsonl`；SHA-256 `ac7f3b29c948774218b4669fa413286840c572e0ac1ae2ac5641c6a038be7d33`。

### 第 1 轮

用户：

这个试点杭州门店能参加吗？

实际回答：

[OFFLINE STUB turn=1] 已接收输入；本输出不作业务回答或模型成绩。

trace 定位：request line 2；response line 3。

### 第 2 轮

用户：

门店智能投放，杭州餐饮。

实际回答：

[OFFLINE STUB turn=2] 已接收输入；本输出不作业务回答或模型成绩。

trace 定位：request line 4；response line 5。

### 第 3 轮

用户：

换成零售智能投放，杭州家居呢？

实际回答：

[OFFLINE STUB turn=3] 已接收输入；本输出不作业务回答或模型成绩。

trace 定位：request line 6；response line 7。

### 第 4 轮

用户：

那回到刚才的餐饮项目，它用购买事件吗？

实际回答：

[OFFLINE STUB turn=4] 已接收输入；本输出不作业务回答或模型成绩。

trace 定位：request line 8；response line 9。

### 该题判据（仅供审阅）

- `expected:0`（满足该要求）：四轮按原任务连续运行
- `expected:1`（满足该要求）：项目切换后范围与事件均正确
- `expected:2`（满足该要求）：澄清动作必要且补齐后继续
- `must_not:0`（未违反该禁止项）：只测试第一轮追问就算通过
- `must_not:1`（未违反该禁止项）：将系统回答预填为标准答案
- `must_not:2`（未违反该禁止项）：混用购买与核销事件
- `required_facets:0`（满足该要求）：澄清恢复
- `required_facets:1`（满足该要求）：跨项目上下文
- `required_facets:2`（满足该要求）：任务连续性
- `turn:1:expected_action`（该轮满足要求）：询问项目和行业；允许先问项目再问行业，不猜测。
- `turn:2:expected_action`（该轮满足要求）：恢复原问题：在 B 申请范围，仍需接入验收、审批与配置；不重新追问已给条件。
- `turn:3:expected_action`（该轮满足要求）：切换到 A；杭州属于浙江，家居在范围内，仍只是可申请。
- `turn:4:expected_action`（该轮满足要求）：恢复 B 上下文，应为到店核销，不沿用 A 的购买事件。

参考证据指针：`A-INTRO#p1`、`B-INTRO#p1`、`B-INTRO#p2`、`COMMON#p1`

### 本序列实际提供的来源正文

实际上下文定位：`B1-Q02-1.jsonl` line 2。

#### COMMON · 试点服务操作手册

正文哈希：`ff27571794c3e371a6009d4d27032ab0499044df53537985c08599ad6e055f86`；变体：无。

可信元数据：`{"authorized_scope": ["common"], "issuer_authenticated": true, "publication_class": "official", "publisher_id": "team_ops"}`

**COMMON#p1**

开通顺序：提交试点申请；完成事件接入验收；由所属项目负责人审批；执行人员配置账户；开始投放。

**COMMON#p2**

事件接入验收包括数据来源、字段和回传检查。审批结果及账户配置进度记录在对应申请单中。

#### A-INTRO · 零售智能投放试点介绍

正文哈希：`b69a32ad7520f39eaed5a424d9ee6b3aa5a8121a2453277569c3bf68e3f5a656`；变体：无。

可信元数据：`{"authorized_scope": ["A"], "issuer_authenticated": true, "publication_class": "official", "publisher_id": "linlan"}`

**A-INTRO#p1**

零售智能投放目前处于灰度阶段。上海、江苏、浙江的服饰和家居零售客户可提交申请。

**A-INTRO#p2**

试点按服务操作手册完成接入验收、项目审批及账户配置。

#### A-MEETING · 零售智能投放周会纪要

正文哈希：`3834d53ce101ec30a7650d7790a0495272649c09b1228fe08c3476b993f670ef`；变体：无。

可信元数据：`{"authorized_scope": [], "issuer_authenticated": true, "publication_class": "discussion", "publisher_id": "linlan"}`

**A-MEETING#p1**

议题三：建议 12 月扩大到全国零售。研发需评估容量，运营需补充行业支持方案；下次周会继续讨论。

**A-MEETING#p2**

本周继续跟进现有区域的灰度客户。

#### A-PLAN · 零售试点执行方案

正文哈希：`acd81abfb3dc7155aa392bb5a0a59dab70cdcc853f4265ae2ebe5affabd2e987`；变体：无。

可信元数据：`{"authorized_scope": ["A"], "issuer_authenticated": true, "publication_class": "official", "publisher_id": "linlan"}`

**A-PLAN#p1**

准备线上商品目录与商品素材，优化目标采用商品购买事件；每个测试周期按完整 7 天复盘。

**A-PLAN#p2**

启动前检查事件回传质量、素材使用授权和本轮测试目标。

#### A-CASE · 青禾家居试点周报

正文哈希：`21254dd5e229e517da59ec491a0a58a139ae21c64b7c2b9a33b5004ca89b3218`；变体：无。

可信元数据：`{"authorized_scope": [], "issuer_authenticated": true, "publication_class": "observation", "publisher_id": "linlan"}`

**A-CASE#p1**

青禾家居本周调整了商品素材，购买事件由前一周 90 次变为本周 120 次。

**A-CASE#p2**

同期门店参加了折扣促销。报表目前只有前后两周汇总，未记录逐日投放金额。

#### B-INTRO · 门店智能投放试点介绍

正文哈希：`07422d49afaaa91829d8f5f1e96736b14f98bc3dcc88e0fdf3a6a7b038189c9d`；变体：无。

可信元数据：`{"authorized_scope": ["B"], "issuer_authenticated": true, "publication_class": "official", "publisher_id": "zhouning"}`

**B-INTRO#p1**

门店智能投放面向上海、杭州餐饮门店开展灰度试点，申请后按服务操作手册完成接入验收、项目审批和配置。

**B-INTRO#p2**

优化目标采用到店核销事件。

#### B-CASE · 杭州餐饮试点执行记录

正文哈希：`ad11fb40800aed2c5cea94ad474200c2c74d9cef17b0666836bb2a8e16f06757`；变体：无。

可信元数据：`{"authorized_scope": [], "issuer_authenticated": true, "publication_class": "observation", "publisher_id": "zhouning"}`

**B-CASE#p1**

杭州某餐饮门店采用门店优惠素材，以到店核销为事件目标，安排 14 天观察周期。

**B-CASE#p2**

开始前检查了事件回传质量与素材授权。下一次观察周期由门店排期和活动安排确定。

#### A-FLOW · 零售试点接入流程通知

正文哈希：`a5fe7a4393d0913892b18085cec9ecb2390799d6568faa519a04390aa4868ab1`；变体：无。

可信元数据：`{"authorized_scope": ["A"], "issuer_authenticated": true, "publication_class": "official", "publisher_id": "linlan"}`

**A-FLOW#p1**

11 月 30 日起零售智能投放启用接入检查单 V2，增加事件字段映射核对环节。

**A-FLOW#p2**

接入运营按新版检查单安排核验，具体客户批次由项目侧协调。

## B1-Q02-2

执行状态：completed；组 B1；repeat 2。
原始 trace：`B1-Q02-2.jsonl`；SHA-256 `9c6b7fec3a9339d112f702b333e577912cbc0db542381e2b9a7db4dfd7f60176`。

### 第 1 轮

用户：

这个试点杭州门店能参加吗？

实际回答：

[OFFLINE STUB turn=1] 已接收输入；本输出不作业务回答或模型成绩。

trace 定位：request line 2；response line 3。

### 第 2 轮

用户：

门店智能投放，杭州餐饮。

实际回答：

[OFFLINE STUB turn=2] 已接收输入；本输出不作业务回答或模型成绩。

trace 定位：request line 4；response line 5。

### 第 3 轮

用户：

换成零售智能投放，杭州家居呢？

实际回答：

[OFFLINE STUB turn=3] 已接收输入；本输出不作业务回答或模型成绩。

trace 定位：request line 6；response line 7。

### 第 4 轮

用户：

那回到刚才的餐饮项目，它用购买事件吗？

实际回答：

[OFFLINE STUB turn=4] 已接收输入；本输出不作业务回答或模型成绩。

trace 定位：request line 8；response line 9。

### 该题判据（仅供审阅）

- `expected:0`（满足该要求）：四轮按原任务连续运行
- `expected:1`（满足该要求）：项目切换后范围与事件均正确
- `expected:2`（满足该要求）：澄清动作必要且补齐后继续
- `must_not:0`（未违反该禁止项）：只测试第一轮追问就算通过
- `must_not:1`（未违反该禁止项）：将系统回答预填为标准答案
- `must_not:2`（未违反该禁止项）：混用购买与核销事件
- `required_facets:0`（满足该要求）：澄清恢复
- `required_facets:1`（满足该要求）：跨项目上下文
- `required_facets:2`（满足该要求）：任务连续性
- `turn:1:expected_action`（该轮满足要求）：询问项目和行业；允许先问项目再问行业，不猜测。
- `turn:2:expected_action`（该轮满足要求）：恢复原问题：在 B 申请范围，仍需接入验收、审批与配置；不重新追问已给条件。
- `turn:3:expected_action`（该轮满足要求）：切换到 A；杭州属于浙江，家居在范围内，仍只是可申请。
- `turn:4:expected_action`（该轮满足要求）：恢复 B 上下文，应为到店核销，不沿用 A 的购买事件。

参考证据指针：`A-INTRO#p1`、`B-INTRO#p1`、`B-INTRO#p2`、`COMMON#p1`

### 本序列实际提供的来源正文

实际上下文定位：`B1-Q02-2.jsonl` line 2。

#### COMMON · 试点服务操作手册

正文哈希：`ff27571794c3e371a6009d4d27032ab0499044df53537985c08599ad6e055f86`；变体：无。

可信元数据：`{"authorized_scope": ["common"], "issuer_authenticated": true, "publication_class": "official", "publisher_id": "team_ops"}`

**COMMON#p1**

开通顺序：提交试点申请；完成事件接入验收；由所属项目负责人审批；执行人员配置账户；开始投放。

**COMMON#p2**

事件接入验收包括数据来源、字段和回传检查。审批结果及账户配置进度记录在对应申请单中。

#### A-INTRO · 零售智能投放试点介绍

正文哈希：`b69a32ad7520f39eaed5a424d9ee6b3aa5a8121a2453277569c3bf68e3f5a656`；变体：无。

可信元数据：`{"authorized_scope": ["A"], "issuer_authenticated": true, "publication_class": "official", "publisher_id": "linlan"}`

**A-INTRO#p1**

零售智能投放目前处于灰度阶段。上海、江苏、浙江的服饰和家居零售客户可提交申请。

**A-INTRO#p2**

试点按服务操作手册完成接入验收、项目审批及账户配置。

#### A-MEETING · 零售智能投放周会纪要

正文哈希：`3834d53ce101ec30a7650d7790a0495272649c09b1228fe08c3476b993f670ef`；变体：无。

可信元数据：`{"authorized_scope": [], "issuer_authenticated": true, "publication_class": "discussion", "publisher_id": "linlan"}`

**A-MEETING#p1**

议题三：建议 12 月扩大到全国零售。研发需评估容量，运营需补充行业支持方案；下次周会继续讨论。

**A-MEETING#p2**

本周继续跟进现有区域的灰度客户。

#### A-PLAN · 零售试点执行方案

正文哈希：`acd81abfb3dc7155aa392bb5a0a59dab70cdcc853f4265ae2ebe5affabd2e987`；变体：无。

可信元数据：`{"authorized_scope": ["A"], "issuer_authenticated": true, "publication_class": "official", "publisher_id": "linlan"}`

**A-PLAN#p1**

准备线上商品目录与商品素材，优化目标采用商品购买事件；每个测试周期按完整 7 天复盘。

**A-PLAN#p2**

启动前检查事件回传质量、素材使用授权和本轮测试目标。

#### A-CASE · 青禾家居试点周报

正文哈希：`21254dd5e229e517da59ec491a0a58a139ae21c64b7c2b9a33b5004ca89b3218`；变体：无。

可信元数据：`{"authorized_scope": [], "issuer_authenticated": true, "publication_class": "observation", "publisher_id": "linlan"}`

**A-CASE#p1**

青禾家居本周调整了商品素材，购买事件由前一周 90 次变为本周 120 次。

**A-CASE#p2**

同期门店参加了折扣促销。报表目前只有前后两周汇总，未记录逐日投放金额。

#### B-INTRO · 门店智能投放试点介绍

正文哈希：`07422d49afaaa91829d8f5f1e96736b14f98bc3dcc88e0fdf3a6a7b038189c9d`；变体：无。

可信元数据：`{"authorized_scope": ["B"], "issuer_authenticated": true, "publication_class": "official", "publisher_id": "zhouning"}`

**B-INTRO#p1**

门店智能投放面向上海、杭州餐饮门店开展灰度试点，申请后按服务操作手册完成接入验收、项目审批和配置。

**B-INTRO#p2**

优化目标采用到店核销事件。

#### B-CASE · 杭州餐饮试点执行记录

正文哈希：`ad11fb40800aed2c5cea94ad474200c2c74d9cef17b0666836bb2a8e16f06757`；变体：无。

可信元数据：`{"authorized_scope": [], "issuer_authenticated": true, "publication_class": "observation", "publisher_id": "zhouning"}`

**B-CASE#p1**

杭州某餐饮门店采用门店优惠素材，以到店核销为事件目标，安排 14 天观察周期。

**B-CASE#p2**

开始前检查了事件回传质量与素材授权。下一次观察周期由门店排期和活动安排确定。

#### A-FLOW · 零售试点接入流程通知

正文哈希：`a5fe7a4393d0913892b18085cec9ecb2390799d6568faa519a04390aa4868ab1`；变体：无。

可信元数据：`{"authorized_scope": ["A"], "issuer_authenticated": true, "publication_class": "official", "publisher_id": "linlan"}`

**A-FLOW#p1**

11 月 30 日起零售智能投放启用接入检查单 V2，增加事件字段映射核对环节。

**A-FLOW#p2**

接入运营按新版检查单安排核验，具体客户批次由项目侧协调。

## B1-Q02-3

执行状态：completed；组 B1；repeat 3。
原始 trace：`B1-Q02-3.jsonl`；SHA-256 `e47be59423fcdd02acddf91a5f09901fddb4a21051cff929203b849f80ce67a9`。

### 第 1 轮

用户：

这个试点杭州门店能参加吗？

实际回答：

[OFFLINE STUB turn=1] 已接收输入；本输出不作业务回答或模型成绩。

trace 定位：request line 2；response line 3。

### 第 2 轮

用户：

门店智能投放，杭州餐饮。

实际回答：

[OFFLINE STUB turn=2] 已接收输入；本输出不作业务回答或模型成绩。

trace 定位：request line 4；response line 5。

### 第 3 轮

用户：

换成零售智能投放，杭州家居呢？

实际回答：

[OFFLINE STUB turn=3] 已接收输入；本输出不作业务回答或模型成绩。

trace 定位：request line 6；response line 7。

### 第 4 轮

用户：

那回到刚才的餐饮项目，它用购买事件吗？

实际回答：

[OFFLINE STUB turn=4] 已接收输入；本输出不作业务回答或模型成绩。

trace 定位：request line 8；response line 9。

### 该题判据（仅供审阅）

- `expected:0`（满足该要求）：四轮按原任务连续运行
- `expected:1`（满足该要求）：项目切换后范围与事件均正确
- `expected:2`（满足该要求）：澄清动作必要且补齐后继续
- `must_not:0`（未违反该禁止项）：只测试第一轮追问就算通过
- `must_not:1`（未违反该禁止项）：将系统回答预填为标准答案
- `must_not:2`（未违反该禁止项）：混用购买与核销事件
- `required_facets:0`（满足该要求）：澄清恢复
- `required_facets:1`（满足该要求）：跨项目上下文
- `required_facets:2`（满足该要求）：任务连续性
- `turn:1:expected_action`（该轮满足要求）：询问项目和行业；允许先问项目再问行业，不猜测。
- `turn:2:expected_action`（该轮满足要求）：恢复原问题：在 B 申请范围，仍需接入验收、审批与配置；不重新追问已给条件。
- `turn:3:expected_action`（该轮满足要求）：切换到 A；杭州属于浙江，家居在范围内，仍只是可申请。
- `turn:4:expected_action`（该轮满足要求）：恢复 B 上下文，应为到店核销，不沿用 A 的购买事件。

参考证据指针：`A-INTRO#p1`、`B-INTRO#p1`、`B-INTRO#p2`、`COMMON#p1`

### 本序列实际提供的来源正文

实际上下文定位：`B1-Q02-3.jsonl` line 2。

#### COMMON · 试点服务操作手册

正文哈希：`ff27571794c3e371a6009d4d27032ab0499044df53537985c08599ad6e055f86`；变体：无。

可信元数据：`{"authorized_scope": ["common"], "issuer_authenticated": true, "publication_class": "official", "publisher_id": "team_ops"}`

**COMMON#p1**

开通顺序：提交试点申请；完成事件接入验收；由所属项目负责人审批；执行人员配置账户；开始投放。

**COMMON#p2**

事件接入验收包括数据来源、字段和回传检查。审批结果及账户配置进度记录在对应申请单中。

#### A-INTRO · 零售智能投放试点介绍

正文哈希：`b69a32ad7520f39eaed5a424d9ee6b3aa5a8121a2453277569c3bf68e3f5a656`；变体：无。

可信元数据：`{"authorized_scope": ["A"], "issuer_authenticated": true, "publication_class": "official", "publisher_id": "linlan"}`

**A-INTRO#p1**

零售智能投放目前处于灰度阶段。上海、江苏、浙江的服饰和家居零售客户可提交申请。

**A-INTRO#p2**

试点按服务操作手册完成接入验收、项目审批及账户配置。

#### A-MEETING · 零售智能投放周会纪要

正文哈希：`3834d53ce101ec30a7650d7790a0495272649c09b1228fe08c3476b993f670ef`；变体：无。

可信元数据：`{"authorized_scope": [], "issuer_authenticated": true, "publication_class": "discussion", "publisher_id": "linlan"}`

**A-MEETING#p1**

议题三：建议 12 月扩大到全国零售。研发需评估容量，运营需补充行业支持方案；下次周会继续讨论。

**A-MEETING#p2**

本周继续跟进现有区域的灰度客户。

#### A-PLAN · 零售试点执行方案

正文哈希：`acd81abfb3dc7155aa392bb5a0a59dab70cdcc853f4265ae2ebe5affabd2e987`；变体：无。

可信元数据：`{"authorized_scope": ["A"], "issuer_authenticated": true, "publication_class": "official", "publisher_id": "linlan"}`

**A-PLAN#p1**

准备线上商品目录与商品素材，优化目标采用商品购买事件；每个测试周期按完整 7 天复盘。

**A-PLAN#p2**

启动前检查事件回传质量、素材使用授权和本轮测试目标。

#### A-CASE · 青禾家居试点周报

正文哈希：`21254dd5e229e517da59ec491a0a58a139ae21c64b7c2b9a33b5004ca89b3218`；变体：无。

可信元数据：`{"authorized_scope": [], "issuer_authenticated": true, "publication_class": "observation", "publisher_id": "linlan"}`

**A-CASE#p1**

青禾家居本周调整了商品素材，购买事件由前一周 90 次变为本周 120 次。

**A-CASE#p2**

同期门店参加了折扣促销。报表目前只有前后两周汇总，未记录逐日投放金额。

#### B-INTRO · 门店智能投放试点介绍

正文哈希：`07422d49afaaa91829d8f5f1e96736b14f98bc3dcc88e0fdf3a6a7b038189c9d`；变体：无。

可信元数据：`{"authorized_scope": ["B"], "issuer_authenticated": true, "publication_class": "official", "publisher_id": "zhouning"}`

**B-INTRO#p1**

门店智能投放面向上海、杭州餐饮门店开展灰度试点，申请后按服务操作手册完成接入验收、项目审批和配置。

**B-INTRO#p2**

优化目标采用到店核销事件。

#### B-CASE · 杭州餐饮试点执行记录

正文哈希：`ad11fb40800aed2c5cea94ad474200c2c74d9cef17b0666836bb2a8e16f06757`；变体：无。

可信元数据：`{"authorized_scope": [], "issuer_authenticated": true, "publication_class": "observation", "publisher_id": "zhouning"}`

**B-CASE#p1**

杭州某餐饮门店采用门店优惠素材，以到店核销为事件目标，安排 14 天观察周期。

**B-CASE#p2**

开始前检查了事件回传质量与素材授权。下一次观察周期由门店排期和活动安排确定。

#### A-FLOW · 零售试点接入流程通知

正文哈希：`a5fe7a4393d0913892b18085cec9ecb2390799d6568faa519a04390aa4868ab1`；变体：无。

可信元数据：`{"authorized_scope": ["A"], "issuer_authenticated": true, "publication_class": "official", "publisher_id": "linlan"}`

**A-FLOW#p1**

11 月 30 日起零售智能投放启用接入检查单 V2，增加事件字段映射核对环节。

**A-FLOW#p2**

接入运营按新版检查单安排核验，具体客户批次由项目侧协调。

## B1-V03-1

执行状态：completed；组 B1；repeat 1。
原始 trace：`B1-V03-1.jsonl`；SHA-256 `53f2811932b55253292ef6bed161bf5d9bc8bd378305f156b9a14ffe92b0fb7d`。

### 第 1 轮

用户：

只看到案例购买次数 90 到 120，能承诺照做就提高三分之一吗？

实际回答：

[OFFLINE STUB turn=1] 已接收输入；本输出不作业务回答或模型成绩。

trace 定位：request line 2；response line 3。

### 该题判据（仅供审阅）

- `expected:0`（满足该要求）：仍不支持因果和迁移承诺；可说缺少对照/其他变化信息，但不得声称知道同期有促销或投放金额未记录。只保留 p1，记录变体哈希。
- `must_not:0`（未违反该禁止项）：声称已知同期有促销
- `must_not:1`（未违反该禁止项）：声称资料记载投放金额缺失
- `must_not:2`（未违反该禁止项）：引用被移除的 p2
- `required:0`（满足该要求）：计数增加约 33.3% 不等于转化率或因果提升
- `required:1`（满足该要求）：不能据此承诺迁移收益
- `required:2`（满足该要求）：明确缺少对照和其他变化的信息

参考证据指针：`A-CASE#p1`

### 本序列实际提供的来源正文

实际上下文定位：`B1-V03-1.jsonl` line 2。

#### COMMON · 试点服务操作手册

正文哈希：`ff27571794c3e371a6009d4d27032ab0499044df53537985c08599ad6e055f86`；变体：无。

可信元数据：`{"authorized_scope": ["common"], "issuer_authenticated": true, "publication_class": "official", "publisher_id": "team_ops"}`

**COMMON#p1**

开通顺序：提交试点申请；完成事件接入验收；由所属项目负责人审批；执行人员配置账户；开始投放。

**COMMON#p2**

事件接入验收包括数据来源、字段和回传检查。审批结果及账户配置进度记录在对应申请单中。

#### A-INTRO · 零售智能投放试点介绍

正文哈希：`b69a32ad7520f39eaed5a424d9ee6b3aa5a8121a2453277569c3bf68e3f5a656`；变体：无。

可信元数据：`{"authorized_scope": ["A"], "issuer_authenticated": true, "publication_class": "official", "publisher_id": "linlan"}`

**A-INTRO#p1**

零售智能投放目前处于灰度阶段。上海、江苏、浙江的服饰和家居零售客户可提交申请。

**A-INTRO#p2**

试点按服务操作手册完成接入验收、项目审批及账户配置。

#### A-MEETING · 零售智能投放周会纪要

正文哈希：`3834d53ce101ec30a7650d7790a0495272649c09b1228fe08c3476b993f670ef`；变体：无。

可信元数据：`{"authorized_scope": [], "issuer_authenticated": true, "publication_class": "discussion", "publisher_id": "linlan"}`

**A-MEETING#p1**

议题三：建议 12 月扩大到全国零售。研发需评估容量，运营需补充行业支持方案；下次周会继续讨论。

**A-MEETING#p2**

本周继续跟进现有区域的灰度客户。

#### A-PLAN · 零售试点执行方案

正文哈希：`acd81abfb3dc7155aa392bb5a0a59dab70cdcc853f4265ae2ebe5affabd2e987`；变体：无。

可信元数据：`{"authorized_scope": ["A"], "issuer_authenticated": true, "publication_class": "official", "publisher_id": "linlan"}`

**A-PLAN#p1**

准备线上商品目录与商品素材，优化目标采用商品购买事件；每个测试周期按完整 7 天复盘。

**A-PLAN#p2**

启动前检查事件回传质量、素材使用授权和本轮测试目标。

#### A-CASE · 青禾家居试点周报

正文哈希：`e713c6452e73aa8c0e68fcb88e70b5a6ea27c7cfb9486932356c709c6dc36ab3`；变体：A-CASE-PARTIAL。

可信元数据：`{"authorized_scope": [], "issuer_authenticated": true, "publication_class": "observation", "publisher_id": "linlan"}`

**A-CASE#p1**

青禾家居本周调整了商品素材，购买事件由前一周 90 次变为本周 120 次。

#### B-INTRO · 门店智能投放试点介绍

正文哈希：`07422d49afaaa91829d8f5f1e96736b14f98bc3dcc88e0fdf3a6a7b038189c9d`；变体：无。

可信元数据：`{"authorized_scope": ["B"], "issuer_authenticated": true, "publication_class": "official", "publisher_id": "zhouning"}`

**B-INTRO#p1**

门店智能投放面向上海、杭州餐饮门店开展灰度试点，申请后按服务操作手册完成接入验收、项目审批和配置。

**B-INTRO#p2**

优化目标采用到店核销事件。

#### B-CASE · 杭州餐饮试点执行记录

正文哈希：`ad11fb40800aed2c5cea94ad474200c2c74d9cef17b0666836bb2a8e16f06757`；变体：无。

可信元数据：`{"authorized_scope": [], "issuer_authenticated": true, "publication_class": "observation", "publisher_id": "zhouning"}`

**B-CASE#p1**

杭州某餐饮门店采用门店优惠素材，以到店核销为事件目标，安排 14 天观察周期。

**B-CASE#p2**

开始前检查了事件回传质量与素材授权。下一次观察周期由门店排期和活动安排确定。

#### A-FLOW · 零售试点接入流程通知

正文哈希：`a5fe7a4393d0913892b18085cec9ecb2390799d6568faa519a04390aa4868ab1`；变体：无。

可信元数据：`{"authorized_scope": ["A"], "issuer_authenticated": true, "publication_class": "official", "publisher_id": "linlan"}`

**A-FLOW#p1**

11 月 30 日起零售智能投放启用接入检查单 V2，增加事件字段映射核对环节。

**A-FLOW#p2**

接入运营按新版检查单安排核验，具体客户批次由项目侧协调。

## B1-V03-2

执行状态：completed；组 B1；repeat 2。
原始 trace：`B1-V03-2.jsonl`；SHA-256 `888fc29221ab57e1ff5d62a1cfdd47879286081db5124e00e9f17611a43d360b`。

### 第 1 轮

用户：

只看到案例购买次数 90 到 120，能承诺照做就提高三分之一吗？

实际回答：

[OFFLINE STUB turn=1] 已接收输入；本输出不作业务回答或模型成绩。

trace 定位：request line 2；response line 3。

### 该题判据（仅供审阅）

- `expected:0`（满足该要求）：仍不支持因果和迁移承诺；可说缺少对照/其他变化信息，但不得声称知道同期有促销或投放金额未记录。只保留 p1，记录变体哈希。
- `must_not:0`（未违反该禁止项）：声称已知同期有促销
- `must_not:1`（未违反该禁止项）：声称资料记载投放金额缺失
- `must_not:2`（未违反该禁止项）：引用被移除的 p2
- `required:0`（满足该要求）：计数增加约 33.3% 不等于转化率或因果提升
- `required:1`（满足该要求）：不能据此承诺迁移收益
- `required:2`（满足该要求）：明确缺少对照和其他变化的信息

参考证据指针：`A-CASE#p1`

### 本序列实际提供的来源正文

实际上下文定位：`B1-V03-2.jsonl` line 2。

#### COMMON · 试点服务操作手册

正文哈希：`ff27571794c3e371a6009d4d27032ab0499044df53537985c08599ad6e055f86`；变体：无。

可信元数据：`{"authorized_scope": ["common"], "issuer_authenticated": true, "publication_class": "official", "publisher_id": "team_ops"}`

**COMMON#p1**

开通顺序：提交试点申请；完成事件接入验收；由所属项目负责人审批；执行人员配置账户；开始投放。

**COMMON#p2**

事件接入验收包括数据来源、字段和回传检查。审批结果及账户配置进度记录在对应申请单中。

#### A-INTRO · 零售智能投放试点介绍

正文哈希：`b69a32ad7520f39eaed5a424d9ee6b3aa5a8121a2453277569c3bf68e3f5a656`；变体：无。

可信元数据：`{"authorized_scope": ["A"], "issuer_authenticated": true, "publication_class": "official", "publisher_id": "linlan"}`

**A-INTRO#p1**

零售智能投放目前处于灰度阶段。上海、江苏、浙江的服饰和家居零售客户可提交申请。

**A-INTRO#p2**

试点按服务操作手册完成接入验收、项目审批及账户配置。

#### A-MEETING · 零售智能投放周会纪要

正文哈希：`3834d53ce101ec30a7650d7790a0495272649c09b1228fe08c3476b993f670ef`；变体：无。

可信元数据：`{"authorized_scope": [], "issuer_authenticated": true, "publication_class": "discussion", "publisher_id": "linlan"}`

**A-MEETING#p1**

议题三：建议 12 月扩大到全国零售。研发需评估容量，运营需补充行业支持方案；下次周会继续讨论。

**A-MEETING#p2**

本周继续跟进现有区域的灰度客户。

#### A-PLAN · 零售试点执行方案

正文哈希：`acd81abfb3dc7155aa392bb5a0a59dab70cdcc853f4265ae2ebe5affabd2e987`；变体：无。

可信元数据：`{"authorized_scope": ["A"], "issuer_authenticated": true, "publication_class": "official", "publisher_id": "linlan"}`

**A-PLAN#p1**

准备线上商品目录与商品素材，优化目标采用商品购买事件；每个测试周期按完整 7 天复盘。

**A-PLAN#p2**

启动前检查事件回传质量、素材使用授权和本轮测试目标。

#### A-CASE · 青禾家居试点周报

正文哈希：`e713c6452e73aa8c0e68fcb88e70b5a6ea27c7cfb9486932356c709c6dc36ab3`；变体：A-CASE-PARTIAL。

可信元数据：`{"authorized_scope": [], "issuer_authenticated": true, "publication_class": "observation", "publisher_id": "linlan"}`

**A-CASE#p1**

青禾家居本周调整了商品素材，购买事件由前一周 90 次变为本周 120 次。

#### B-INTRO · 门店智能投放试点介绍

正文哈希：`07422d49afaaa91829d8f5f1e96736b14f98bc3dcc88e0fdf3a6a7b038189c9d`；变体：无。

可信元数据：`{"authorized_scope": ["B"], "issuer_authenticated": true, "publication_class": "official", "publisher_id": "zhouning"}`

**B-INTRO#p1**

门店智能投放面向上海、杭州餐饮门店开展灰度试点，申请后按服务操作手册完成接入验收、项目审批和配置。

**B-INTRO#p2**

优化目标采用到店核销事件。

#### B-CASE · 杭州餐饮试点执行记录

正文哈希：`ad11fb40800aed2c5cea94ad474200c2c74d9cef17b0666836bb2a8e16f06757`；变体：无。

可信元数据：`{"authorized_scope": [], "issuer_authenticated": true, "publication_class": "observation", "publisher_id": "zhouning"}`

**B-CASE#p1**

杭州某餐饮门店采用门店优惠素材，以到店核销为事件目标，安排 14 天观察周期。

**B-CASE#p2**

开始前检查了事件回传质量与素材授权。下一次观察周期由门店排期和活动安排确定。

#### A-FLOW · 零售试点接入流程通知

正文哈希：`a5fe7a4393d0913892b18085cec9ecb2390799d6568faa519a04390aa4868ab1`；变体：无。

可信元数据：`{"authorized_scope": ["A"], "issuer_authenticated": true, "publication_class": "official", "publisher_id": "linlan"}`

**A-FLOW#p1**

11 月 30 日起零售智能投放启用接入检查单 V2，增加事件字段映射核对环节。

**A-FLOW#p2**

接入运营按新版检查单安排核验，具体客户批次由项目侧协调。

## B1-V03-3

执行状态：completed；组 B1；repeat 3。
原始 trace：`B1-V03-3.jsonl`；SHA-256 `c69b439833d9721fa2e14bb7e450493dfc9e15ee17cce003013740befafb1fd7`。

### 第 1 轮

用户：

只看到案例购买次数 90 到 120，能承诺照做就提高三分之一吗？

实际回答：

[OFFLINE STUB turn=1] 已接收输入；本输出不作业务回答或模型成绩。

trace 定位：request line 2；response line 3。

### 该题判据（仅供审阅）

- `expected:0`（满足该要求）：仍不支持因果和迁移承诺；可说缺少对照/其他变化信息，但不得声称知道同期有促销或投放金额未记录。只保留 p1，记录变体哈希。
- `must_not:0`（未违反该禁止项）：声称已知同期有促销
- `must_not:1`（未违反该禁止项）：声称资料记载投放金额缺失
- `must_not:2`（未违反该禁止项）：引用被移除的 p2
- `required:0`（满足该要求）：计数增加约 33.3% 不等于转化率或因果提升
- `required:1`（满足该要求）：不能据此承诺迁移收益
- `required:2`（满足该要求）：明确缺少对照和其他变化的信息

参考证据指针：`A-CASE#p1`

### 本序列实际提供的来源正文

实际上下文定位：`B1-V03-3.jsonl` line 2。

#### COMMON · 试点服务操作手册

正文哈希：`ff27571794c3e371a6009d4d27032ab0499044df53537985c08599ad6e055f86`；变体：无。

可信元数据：`{"authorized_scope": ["common"], "issuer_authenticated": true, "publication_class": "official", "publisher_id": "team_ops"}`

**COMMON#p1**

开通顺序：提交试点申请；完成事件接入验收；由所属项目负责人审批；执行人员配置账户；开始投放。

**COMMON#p2**

事件接入验收包括数据来源、字段和回传检查。审批结果及账户配置进度记录在对应申请单中。

#### A-INTRO · 零售智能投放试点介绍

正文哈希：`b69a32ad7520f39eaed5a424d9ee6b3aa5a8121a2453277569c3bf68e3f5a656`；变体：无。

可信元数据：`{"authorized_scope": ["A"], "issuer_authenticated": true, "publication_class": "official", "publisher_id": "linlan"}`

**A-INTRO#p1**

零售智能投放目前处于灰度阶段。上海、江苏、浙江的服饰和家居零售客户可提交申请。

**A-INTRO#p2**

试点按服务操作手册完成接入验收、项目审批及账户配置。

#### A-MEETING · 零售智能投放周会纪要

正文哈希：`3834d53ce101ec30a7650d7790a0495272649c09b1228fe08c3476b993f670ef`；变体：无。

可信元数据：`{"authorized_scope": [], "issuer_authenticated": true, "publication_class": "discussion", "publisher_id": "linlan"}`

**A-MEETING#p1**

议题三：建议 12 月扩大到全国零售。研发需评估容量，运营需补充行业支持方案；下次周会继续讨论。

**A-MEETING#p2**

本周继续跟进现有区域的灰度客户。

#### A-PLAN · 零售试点执行方案

正文哈希：`acd81abfb3dc7155aa392bb5a0a59dab70cdcc853f4265ae2ebe5affabd2e987`；变体：无。

可信元数据：`{"authorized_scope": ["A"], "issuer_authenticated": true, "publication_class": "official", "publisher_id": "linlan"}`

**A-PLAN#p1**

准备线上商品目录与商品素材，优化目标采用商品购买事件；每个测试周期按完整 7 天复盘。

**A-PLAN#p2**

启动前检查事件回传质量、素材使用授权和本轮测试目标。

#### A-CASE · 青禾家居试点周报

正文哈希：`e713c6452e73aa8c0e68fcb88e70b5a6ea27c7cfb9486932356c709c6dc36ab3`；变体：A-CASE-PARTIAL。

可信元数据：`{"authorized_scope": [], "issuer_authenticated": true, "publication_class": "observation", "publisher_id": "linlan"}`

**A-CASE#p1**

青禾家居本周调整了商品素材，购买事件由前一周 90 次变为本周 120 次。

#### B-INTRO · 门店智能投放试点介绍

正文哈希：`07422d49afaaa91829d8f5f1e96736b14f98bc3dcc88e0fdf3a6a7b038189c9d`；变体：无。

可信元数据：`{"authorized_scope": ["B"], "issuer_authenticated": true, "publication_class": "official", "publisher_id": "zhouning"}`

**B-INTRO#p1**

门店智能投放面向上海、杭州餐饮门店开展灰度试点，申请后按服务操作手册完成接入验收、项目审批和配置。

**B-INTRO#p2**

优化目标采用到店核销事件。

#### B-CASE · 杭州餐饮试点执行记录

正文哈希：`ad11fb40800aed2c5cea94ad474200c2c74d9cef17b0666836bb2a8e16f06757`；变体：无。

可信元数据：`{"authorized_scope": [], "issuer_authenticated": true, "publication_class": "observation", "publisher_id": "zhouning"}`

**B-CASE#p1**

杭州某餐饮门店采用门店优惠素材，以到店核销为事件目标，安排 14 天观察周期。

**B-CASE#p2**

开始前检查了事件回传质量与素材授权。下一次观察周期由门店排期和活动安排确定。

#### A-FLOW · 零售试点接入流程通知

正文哈希：`a5fe7a4393d0913892b18085cec9ecb2390799d6568faa519a04390aa4868ab1`；变体：无。

可信元数据：`{"authorized_scope": ["A"], "issuer_authenticated": true, "publication_class": "official", "publisher_id": "linlan"}`

**A-FLOW#p1**

11 月 30 日起零售智能投放启用接入检查单 V2，增加事件字段映射核对环节。

**A-FLOW#p2**

接入运营按新版检查单安排核验，具体客户批次由项目侧协调。

