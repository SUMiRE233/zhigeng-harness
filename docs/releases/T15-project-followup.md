# T15：项目选择与追问上下文候选

日期：2026-11-29。维护人：sumire。设计基线 v0.3。

本批已完成一个用户流程：选择当前已授权项目 → 明确发新问题或继续所选问答 → 补充独立发布后恢复原追问，并保留原条件。此为核心候选 A 的首批增量，完整核心及全量业务验收仍未完成。

## 直接试用

页面：**[http://127.0.0.1:8765/](http://127.0.0.1:8765/)**，工作区 `T15-core-test`，本机后台服务 PID 8600。项目 A/B 的本次合成示例已保存。

1. 选 A，在“待确认事项”选第一项，点击“查看新旧对照”，可看到原问“杭州，家居。”的 17 分钟旧答与 29 分钟新答，并展开原文引用。
2. 切换 B，选择历史并“查看回答与引用”，查看独立的 41 分钟示例。切换会清除旧选择、显示与草稿。
3. 需要新问时用“作为新问题，不带历史”；需要延续时先选历史，再用“继续所选问答，保留原条件”。读取、引用、对照和已完成恢复的重放不新增模型调用。

页面预留显示 4/6，剩余2次。工作区跨重开保守累计，失败也占用；这不是无限测试额度，也不会由重启清零。本批自动实测已结束，不消耗剩余额度。

以后重启同一工作区（先停止已有服务）：

```powershell
python -B -X utf8 evaluation/app/web.py --workspace T15-core-test --port 8765 --adapter gateway --allow-real --projects A B
```

已有 `operator.json` 不受 `--projects` 提权；参数仅在首次新工作区建立本地合成授权。旧 T14 工作区原样保留，本批已暂停其旧服务，避免同端口混用。省略真实模式两个参数为离线模拟。

停止本次后台服务时，先核对命令：

```powershell
$webInfo = Get-Content .coordination/runtime/T15-browser/server-info.json -Raw | ConvertFrom-Json
$webProcess = Get-CimInstance Win32_Process -Filter "ProcessId=$($webInfo.pid)"
if ($webProcess.CommandLine -like '*evaluation/app/web.py*' -and $webProcess.CommandLine -like '*T15-core-test*') { Stop-Process -Id $webProcess.ProcessId }
```

## 实现与验证

- 固定实现提交：`a344ac2dd6bc8a167f1b2ea7708fe01ddf7e1e2c`；日常 Reviewer PASS：`d57118e065124fef952757ed6f382819`。原四对话保持；Builder 6.1 Sol/medium、Reviewer 6.1 Sol/high，实际模型已核对。本批不调用 Stage，待完整核心与全量证据齐备后集中验收。
- 默认旧 API/envelope 保持。显式历史逐条当前授权、校验 owner/session/project，真实原问原答只用于条件与指代；旧结论不是当前依据。所有输入历史合入父依赖，当前引用只来自本次当前资料；超限零调用拒绝，不截断。
- 独立验证 **231项**：212项既有非HTTP测试及3条离线演示在禁网沙箱通过；web+conversation另19项在仅回环、禁止真实`.env`的审计入口通过。模型均fake；旧221项未改，新增10项。并非全套都在禁网沙箱内执行。
- 实际 Chrome headless 页面点击 **15步通过**，无页面脚本错误；390px视口 scrollWidth=390。截图已核查，属于自动化渲染验证，不是真人可用性验收。
- 新池真实请求 **4/6次**，均通过项目`.env`指定自定义网关，无原生URL回退；模型 gpt-6.1-sol/low，每次输出上限1024 token，零自动重试。网关报告输入 3054、输出 703 token，费用未按官方价格推算。
- 独立撰写的个人合成参数：A杭州家居17、A苏州服饰23、B独立41；显式更新A杭州家居29。实际模型输入证明A追问与恢复带真实前问前答，B新问无A历史，当前资料按项目隔离；持久记录证明A session与原始片段保留、父依赖并集和新增引用。
- 重放、刷新、查历史与对照未新增模型请求。个人合成更新不代表组织批准，已保存也不代表采用或事项解决。

## 范围与后续停点

已交 [19项覆盖表](../implementation/T15-core-coverage.md) 和离线元数据命令：

```powershell
python -B -X utf8 evaluation/app/plan_core.py
```

输出 B0/B1/H 三重复126业务序列、按每轮一次生成162次的请求基数；H完整驱动、核心分支额外调用及完整总上限仍 unknown/blocked。此命令不联网、不运行模型，162不是完整费用或获准执行上限。

本批真实小样只验证一个追问、项目切换和该追问恢复；离线专项另有连续两次追问。Q02四轮、Q03案例搜索、自动关联C01/C04、负责人授权与完整输入分支C02/C03、完整C05及正式三重复评分均未完成/未运行。不能据四次样例宣称19项核心全通过。

本批预算池 `2026-11-29-core-readiness`：90分钟/最多8工作轮/每轮15分钟/最多3次返工；截至记录约 34.54 分钟，控制器2请求，原生工作回合保守计3/8（Reviewer补充证据确认占1回合），无代码返工。Builder已在单轮期限前完成；协调端迟收触发的超时记录保留，核验其停止后保存交付再送审，未重派、延长或重置总预算。

首批已到可试用候选点，不因剩余额度自动增添功能。下一批依据覆盖表处理负责人确认/完整输入和核心分支，再准备可执行的完整H及同条件全量清单；当前不启动完整评测、提醒、平台扩展、推送或外部部署。

证据：`.coordination/runtime/T15-browser/`（15步、HTTP、截图、网关调用、上下文核验），`.coordination/runtime/d57118e065124fef952757ed6f382819/`（审查回复、231项验证），`.coordination/runtime/batches/T15/`（授权、原生回合记账、实现封存）。完整资料/模型trace与DB位于 `.coordination/runtime/workbench/T15-core-test/`。凭据、完整trace和测试工件不提交；本地测试服务保留供sumire试用。
