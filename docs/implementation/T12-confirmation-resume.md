# T12：本人合成确认、独立发布与原问题新回答

本轮由 Builder 离线实现。不是正式组织审批，不推断使用者采用了回答，不将 pending 改成 resolved。真实网关只由协调端在固定提交后运行；目标两次、上限六次，每次最多 1024 输出 token，零自动重试。

## 直接操作完整演示

在仓库根目录执行，output 必须是不存在的忽略 runtime 子目录：

```powershell
python -B -X utf8 evaluation/app/demo_resume.py --output .coordination/runtime/T12-my-demo
```

驱动实际逐步调用 CLI：初始化 Q08 合成冲突来源；询问原问题并保存；从原 record 创建事项；查看 pending、无输入恢复零调用；登记本人显式合成输入；未发布恢复零调用；独立命令发布完整合成补充；恢复原问题得到新 record；查看新旧回答并逐条打开引用；完成尝试重放零调用；撤销补充权限后拒绝恢复及结果读取。离线 EvidenceStub 只复制当次资料指针，统一返回模拟流程说明，没有预写业务答案。

驱动只从冻结输入取 Q08 原问题、来源列表和快照时间；不把 expected、must_not 或参考答案送入模型。补充正文独立自拟，显式标注仅为合成演示及本人输入，不冒充主办方通知。

完整命令及每步实际返回：`cli-steps.json`。其他文件包括 `operator.json`、`gap.json`、`event.json`、`publication-command.json`、`app.sqlite3`、`traces/`、`adapter-calls.json`、`progress.json`、`summary.json`。完整正文、配置、数据库和 trace 均仅存忽略 runtime。每步后保存调用证据和当前计数，早期失败也不假报零调用。

协调端真实模式命令（Builder 没有执行）：

```powershell
python -B -X utf8 evaluation/app/demo_resume.py --output .coordination/runtime/T12-real-demo --adapter gateway --allow-real --env-file .env
```

整个驱动共享 T11 GatewayAdapter，固定 gpt-6.1-sol / low、1024 输出预算、60 秒 timeout、最多六次。使用指定配置，无 URL/密钥/模型回退、重定向或重试。实际回答未引用补充版本时只记录 incomplete，不替模型补写答案或补跑。小样通过不代表完整业务或效果验收。

## 单步 CLI 与显式输入

薄入口为 `evaluation/app/resume.py`。原有 `evaluation/app/run.py` 的 ask/history/open-citation 行为保持；新薄入口使用同一 QuestionAnswerApp 和同一 runtime/app.sqlite3，额外从可信 operator 文件取得主体与权限。

下列参数中的 JSON 均由可信本地操作员显式提供；完整可审阅样例由上述演示生成：

```powershell
python -B -X utf8 evaluation/app/resume.py ask --runtime <runtime> --config <operator.json> --now <ISO时间> --question <原问题> --project A --session <session>
python -B -X utf8 evaluation/app/resume.py create --runtime <runtime> --config <operator.json> --now <ISO时间> --record-id <原record> --issue-id <issue> --input <gap.json>
python -B -X utf8 evaluation/app/resume.py status --runtime <runtime> --config <operator.json> --now <ISO时间> --issue-id <issue>
python -B -X utf8 evaluation/app/resume.py confirm --runtime <runtime> --config <operator.json> --now <ISO时间> --input <event.json>
python -B -X utf8 evaluation/app/resume.py publish --runtime <runtime> --config <operator.json> --now <ISO时间> --issue-id <issue> --input <publication-command.json>
python -B -X utf8 evaluation/app/resume.py resume --runtime <runtime> --config <operator.json> --now <ISO时间> --issue-id <issue> --event-id <event> --command-id <command> --attempt-id <显式尝试ID>
python -B -X utf8 evaluation/app/resume.py result --runtime <runtime> --config <operator.json> --now <ISO时间> --attempt-id <显式尝试ID>
python -B -X utf8 evaluation/app/resume.py history --runtime <runtime> --config <operator.json> --now <ISO时间> --record-id <新旧record>
python -B -X utf8 evaluation/app/resume.py open-citation --runtime <runtime> --config <operator.json> --now <ISO时间> --record-id <新旧record> --index 0
```

单步 ask/resume 默认也是证据指针模拟。真实模式还需显式 `--adapter gateway --allow-real --env-file .env`；每个独立进程的适配器上限不等于跨进程全局预算，真实批量验证应使用共享实例的完整驱动，并由协调端统一计数。只读操作不创建 GatewayAdapter、不读 `.env`。

`operator.json` 形状是 `{"operator":"本人主体","principals":{"本人主体":{"confirmation":<T08完整授权登记>,"publication":<T09完整发布授权登记>}}}`。confirmation 包含 active/read_scopes/confirmation_scopes/valid_from/valid_to/revision；publication 包含 active/projects/namespaces/read_scopes/grantable_read_scopes/valid_from/valid_to/revision。通过既有 registry.set 校验并登记；不接收客户端 --principal 或角色声明作为授权。

这是可信单机操作员边界：能修改 operator 文件的人能修改合成授权，不能将本地 CLI 直接当作不可信用户 API。没有实现登录、共享、委托或替他人批准。

`gap.json` 仅含受控 gap 与 confirmation_scopes，不声称自动识别缺口。`event.json` 必须提供 event_id/issue_id/statement/occurred_at，statement 仅是输入回执。`publication-command.json` 必须独立提供 command_id/event_id/created_at/source_item；source_item 包含 source_key、完整 document 正文和哈希、trusted_source、read_scopes、ingested_at，依 T09 原有授权校验。输入 statement 不会自动变成正式来源。

所有时间应是带时区的真实阶段顺序：原记录与事项创建不晚于输入，发布命令不早于输入实际接收时间，来源发布时间和接入时间不早于命令；当前时间必须覆盖已记录阶段。已撤权后不能靠回填时钟恢复可读。

## 授权、依赖和失败边界

ResumeApp 仅通过冻结组件公开 API 获取原历史、事项、输入、发布回执及当前来源。不读其他组件的私有表。自己的两张小表只保存 issue→原 record 绑定，以及显式尝试及实际新 record 关联。

恢复前重新检查原 owner、原记录与事项可读、event 属于该事项且是同一主体、command 精确引用 event、发布项目匹配原问题、publication_linked 回执有效，以及当前活动来源仍是回执绑定版本。错事项、错项目、他人、未发布、撤权、过期授权或阶段前时钟均不会进入模型。

原问题、项目、session 和 owner 取自当前授权读取的原记录，恢复命令不能替换。新回答重新获取当次全量授权资料，不复用 prepared/messages，也不拿旧回答作为新结果。qa.py 仅增加可选 parent_record_ids：调用前授权且核对同 session，保存时交给 HistoryStore 合并父权限和全部依赖，默认行为不变。新旧原文与引用版本保持独立可追溯。

只有有效返回、历史保存、实际引用补充版本、结果关联保存并重新授权读取成功，才返回 completed；其 meaning 明示新回答保存不等于采用或解决。完整结果可追溯原 record、新 record、补充回执。缺补充引用时历史可能已保存，但尝试只返回 incomplete。

同 attempt_id 不会自动重试：完成后重新授权读原结果，model_calls=0、original_model_calls 保留历史调用数；失败或中断也不再请求，只有显式新 attempt_id 才能重跑。started 表示结果不确定，original_model_calls=unknown；不能将崩溃窗口说成零调用。已进入模型但关联失败返回 incomplete 和本次真实调用数，原历史及 trace 不回滚。各组件独立提交，不宣称全链路原子或分布式 exactly-once。

## 验证

```powershell
python -B -X utf8 -m unittest discover -s tests/resume -p "test_*.py" -v
```

专项包含正常保存、真实父依赖并集（当次活动版本更新）、重开后读取、无输入/未发布、错事项回执/错项目/他人、倒退时间/授权失效/撤权/活动版本变化、模型失败、缺补充引用、关联失败、重复尝试，以及完整 CLI 的离线与 fake 网关两次调用流程。Builder 不读取真实 `.env` 或发网络请求。

本轮实际执行：恢复专项 13 项与冻结 187 项全部通过，共 200 项。冻结目录使用同一 unittest discover 命令，仅替换目录为 gateway、app、publication、confirmation、pending、relations、consumption、history、core、evaluation。完整命令、退出码和逐目录日志位于 `.coordination/runtime/T12-offline-verification/results.json` 及同目录日志。独立命令行演示位于 `.coordination/runtime/T12-offline-demo/`，summary.passed=true，actual_calls=2；fake 网关完整演示也由专项实际执行，两次请求均为内存 fake opener。

开发中曾出现测试夹具错误：同接入时刻修改来源触发既有冲突门禁，另一次将 read_current 返回误当作含 source_key。已修正夹具为明确较晚接入时间、先断言发布成功，并显式使用原引用的 source_key；不改冻结组件或降低拒绝判据。最终结果以上述完整回归日志为准。

## 第一次局部修复：R1 / R2

R1：create 遇到已有应用绑定时，先以当前主体调用公开 API 重新授权原历史记录、原问答展示和原 pending 事项；任一不可读统一 unavailable，只有全部可读后才比较 record_id 并返回本人绑定 conflict。新增三个回归分别覆盖：other 持有自己合法记录和相同资料权限但不可探测他人绑定；原 A 依据撤权后，即使新提议的 common-only 记录仍可读，也不暴露原绑定冲突；本人当前有权读取已有绑定时仍可得到合法 conflict。三种创建操作均断言零新增模型调用。

R2：补充来源明确给出**本人合成推演**，不是声称查明真实通知口径：自 2026-11-30T00:00:00+08:00 起，假设 A-LIMIT-1 的服饰新增暂停继续覆盖上海、江苏、浙江；假设 A-CHANNEL 的继续受理只覆盖三地家居新增及已审批服饰的原流程补件，不覆盖服饰新客户或新增试点申请，且不替代该暂停。恢复日期未设定。该假设与原问题直接对应，同时明确原通知字面冲突、发布身份及真实适用关系仍待有权主体确认，模型可以保留未决条件。

输入回执同样标明本人假设；完整正文仍经独立发布命令、完整哈希和原有授权机制接入。没有更换成真实组织发布身份，没有修改 Gold 或原素材，也没有把模拟输出改成业务结论。专项对生成的 publication-command.json、实际适配器第二次接收的完整 document、实际展开引用的 paragraph 做内容一致性校验，并断言原第一次模型输入不含该补充。两次调用与原有 completed 判定保持原样，不强迫真实模型采纳合成结论。

修复后实际执行：恢复专项 16 项及冻结 187 项全部通过，共 203 项。逐目录命令、退出码、原始日志与独立演示日志位于 `.coordination/runtime/T12-R1-R2-offline-verification/`，汇总为 `results.json`。新独立离线演示位于 `.coordination/runtime/T12-R1-R2-offline-demo/`，实际两次 stub 调用；原初版演示和测试证据保持不变。本轮没有读取真实 `.env`、发起网络或真实模型请求。
