# T15 项目选择与显式追问候选

本批只交付核心候选 A 的这部分，不代表完整核心、业务效果或全量评测通过。默认仍为离线模拟。

```powershell
python -B -X utf8 evaluation/app/web.py --workspace t15-new --projects A B
```

`--projects` 仅首次新工作区显式建立本地本人合成登记；已有 operator.json 原样保留，不因启动参数提升权限。旧默认仍为 A。页面列出可信登记当前可读的 A/B，common 只是公共资料，不是可选业务项目。选择项目不授予权限。

页面“作为新问题”不带历史链，并为新式网页请求生成独立 session；“继续所选问答”由服务器重新授权所选记录，从它取得项目/session 与已保存链，再加该记录。浏览器不能传任意 messages、owner 或 scopes。切换项目会清空原选择、已展示结果及输入草稿，不自动继承其他项目条件。导入按已授权当前项目；事项确认范围与补充发布项目来自当前授权原记录，不靠正文猜测。

历史问题和回答按原文逐条进入模型，用于理解条件和指代；另有明确系统说明，旧结论不是当前依据，也不代表用户已采用。业务资料仍为当前项目/common 的全量当前授权资料，allowed_refs 不含仅来自历史的旧版本指针。完整输入超出原 context_char_limit 则零调用拒绝，并提示发新问题；不摘要、不截断。

QA 新增可选 conversation_record_ids，默认 None 的旧请求和 envelope 字段保持不变。显式链只存 ID，保存时合入 parent_record_ids，由 HistoryStore 合并所有旧权限及依赖。read_history 兼容新旧 envelope，并检查链 ID 属于已保存 parents；继续之前检查当前授权、owner、session、project 和时钟。旧依据撤权也会阻止继续，不能只删历史正文而保留派生事实。

原问题是追问记录时，T12 恢复使用该记录原样 question、session 以及原 conversation IDs；不把原追问答案重新当成新依据。旧单轮记录恢复不新增历史链。

HTTP 保留原 ask={question}、import={title,text,confirmed}，默认 A；新增严格组合：ask={question,project} 或 {question,project,continue_record_id}，import 可另加 project。create/publish 仍用原字段，由服务器取得原项目。旧缓存 HTML/DOM 没有新增控件时，JS 保持旧 A 单轮请求；旧刷新前清空和 textContent 边界保持。

验证：`python -B -X utf8 -m unittest discover -s tests/conversation -p "test_*.py" -v`。实际 HTTP 仅本机回环，模型均 stub/fake；旧测试不修改。完整命令、退出码和日志位于 `.coordination/runtime/T15-offline-verification/`，实际 JS 项目切换/追问事件证据在 `.coordination/runtime/T15-frontend/actual-js.log`。Builder实现阶段没有读取真实 `.env`、真实模型请求或常驻服务；协调端固定提交后完成独立合成样本4次、上限6次、1024输出预算、零重试。本批不调用 Stage 或全量评测。

本轮实际结果：新增专项最终10项全部通过，冻结221项全部通过，共231项；JS语法和原网页五场景夹具保持通过。完整初次运行见 results.json；补充网页历史撤权零调用及显式新问题场景后，最终专项命令/结果单独保存在 conversation-final-result.json、conversation-final.log，不覆盖前次日志。新增JS的两个实际事件场景验证显式继续和切换项目后新问题无链；这些只验证输入/保存与权限行为，不评价模型语义。


## 协调端固定候选补充验证（2026-11-29）

独立231项通过；实际Chrome 15步通过；指定自定义网关4次个人合成请求完成，gpt-6.1-sol/low，输出上限1024，零重试。A首问→片段追问得到17，B新问得到41，A显式补充后恢复原片段得到29；实际上下文、项目资料、session与父依赖已核验。只验证这一小样，19项完整三重复仍not_run；不替代负责人授权或自动关联。完整记录与试用见[T15候选交付](../releases/T15-project-followup.md)。维护人：sumire。
