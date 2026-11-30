# T16 额度、输入字符估算与错误反馈

本轮仅第一组 F08/F09/F10；T17 引用、T18 流程、压缩、记忆、附件和完整 H 均未实施。没有重置旧工作区、六次上限或真实额度，没有读取真实 `.env`、访问外网、调用真实模型或留下常驻服务。

## 页面与额度

沿用原网页启动命令。页头显示**真实请求总上限6 / 已预留 / 剩余**，说明同一工作区网页、终端及重开共享。真实模式剩余0时仅禁用新问题、追问、新尝试；历史、引用、对照、估算仍能操作，选中的已完成恢复允许重读。服务端同样拦截新增请求；不能通过直接请求 API 绕过。完成恢复重放沿用原结果，零新增预留和传输。

旧 calls 表和 Index.reserve 的逻辑、原有记录及上限不变；离线 stub 的模拟入口不会冒充真实外发或计费，真实六次额度单独显示。预留失败/中断不退还，也不通过新建工作区规避授权额度。

## 共享授权组装的估算

提问旁新增“估算本次新问题 / 估算继续所选问答”。这两个操作只调用同源 `/api/estimate`，字段组合与 ask 一致：旧 question，或 question+project，或再加 continue_record_id；不能传任意 messages、权限或 owner。

QA.assemble 从原 ask 的组装逻辑抽取，估算和实际 ask 共用。内容包含全部当前授权项目/common资料、明确历史问答原文、系统提示和本次问题；历史每次重新校验 owner/session/project/时钟及旧依据当前权限。它不进入适配器、不预留、不写历史或请求 trace。估算只返回序列化 messages 的字符数、200000应用字符阈值及安全状态，不把原文返回作估算缓存。

口径是 `len(encoded(messages))`，**不是模型 token 数或供应商窗口**。问题/记录/项目变化、刷新或资料操作后标为“待更新”；不会自动压缩、摘要、截断。实际提交重新组装并授权，不复用旧估算结果；资料或授权在两次操作间变化时，估算应失效，以提交重核为准。旧 QA 默认调用不新增诊断字段；网页请求可选择安全原因反馈。

## 三种计数不能混淆

- adapter_entries / 原 model_calls：进入适配器的次数，可能在预算检查或配置阶段被拒绝，不能当外发次数。
- reservation_created：本次是否成功写入保守预留；配置失败也可能已经预留，不能当零消耗或自动退还。
- outbound：not_attempted（未进入传输）、attempted（进入传输过程）、not_applicable（离线模拟）、unknown。Gateway.outbound_count 在调用 transport.open 前记录；**attempted 不保证任何字节已到达供应商**，也不证明计费，provider_received 仍可为 unknown。

错误反馈仅安全固定码和可行动中文：额度耗尽可继续读取旧结果；上下文超限可明确发新问题/减少本人输入；无资料先导入；权限/旧链不可读重新选择；输入无效检查问题；配置失败交本地操作员核对；401/403提示网关授权拒绝，429提示限流/服务端额度，传输失败及截断提示先核对历史/尝试状态再决定。不显示原始异常、密钥、URL或堆栈，不自动重试，输入保持。预留、入口和外发状态分开显示，未知不填零。

## 验证与执行边界

```powershell
python -B -X utf8 -m unittest discover -s tests/usability -p "test_*.py" -v
node tests/usability/frontend_resources.cjs
```

新增7项：共享组装精确一致、估算无历史/trace/适配器副作用、字符超限、项目/撤权重核、实际 HTTP Handler 字节请求处理、六次耗尽后的只读与完成重放、安全错误及假 transport 超时的外发未知、生产 JS 控件/待更新/输入保留。HTTP 使用内存 FakeConnection 调用真实 Handler，不创建 socket，模型全部 fake/stub；JS执行实际 app.js，仍不等同真实浏览器验收。

本轮对可离线的旧测试执行时显式禁止 socket。原231项中11项真实回环测试未运行：tests/web 的 WebTests 8项、tests/conversation 的 ProjectHttpTests 3项；不因环境改变业务代码或偷偷开放回环。协调端受控环境待执行：

```powershell
python -B -X utf8 -m unittest discover -s tests/web -p "test_web.py" -v
python -B -X utf8 -m unittest discover -s tests/conversation -p "test_conversation.py" -v
```

后者包含重复的离线 QA 检查，可正常重跑。最终旧测试通过数、未运行 ID 和新增测试结果以 `.coordination/runtime/T16-offline-verification/results.json` 为准；实际 JS 证据位于 `.coordination/runtime/T16-frontend/actual-js.log`。旧测试及 Gold/fixtures 未改，原测试服务保持暂停，T17/T18未开始。

本轮实际结果：新增7项通过，冻结测试中可离线220项通过，合计227项；上述11项真实回环测试未运行，不冒称旧231项全部通过。执行时对 socket.socket 显式禁止；node --check、原网页五场景 JS 和原项目/追问两场景 JS 均通过。完整汇总在 delivery-summary.json。开发首次新增测试发现通用 operation_failed 覆盖了安全网关原因，导致2项断言失败；已修正安全原因优先级并重跑通过，事实保存在 development-failures.json。没有为环境调整 HTTP 绑定或突破回环限制。

## T16-R1：延迟估算不回填旧输入

估算开始时捕获输入版本及问题/项目/所选记录快照。输入、选择或刷新使估算失效时递增版本；响应返回后先核对版本及当前值，再决定是否展示字符数。有变化则丢弃旧估算，保留当前输入与“待更新”，要求本人明确重新估算，不自动重试。即使编辑 Q1→Q2→Q1，版本已变化，也不会把原请求当作仍然有效。后端、额度和生成逻辑未改。

`node tests/usability/frontend_estimate_race.cjs` 直接执行生产 app.js 和真实事件处理器，在 fetch 尚未返回时编辑问题、编辑后改回原文、改变历史选择及改变项目；四种场景均验证旧1234字符不回填、输入保留、无生成/发布请求、预留仍为0。内存DOM/fetch不等于浏览器视觉验收，不访问网络。

本次只运行相关资源专项8项、原刷新JS五场景、原项目JS两场景与JS语法检查，均通过；按任务要求复用协调端前轮238项证据，不重新运行或声称本轮全量通过。同一延迟回归对固定原提交8247f1e9e5cd431401fa043ee183c39c5a10f16a执行，按预期在“应保留待更新却显示1234”处失败。原提交预期失败及修复后命令、退出码和日志在 `.coordination/runtime/T16-R1-verification/results.json`；延迟回归结果另存 `.coordination/runtime/T16-R1-frontend/delayed-estimate.log`。真实模型0新增，T17/T18未开始。
