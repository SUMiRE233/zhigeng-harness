# T10：可运行单轮问答与版本引用

这次将来源与个人历史接入一条 CLI 用户路径：提问 → 结构化回答 → 保存历史 → 展开原版本段落 → 撤权后隐藏。复用 SourceStore/HistoryStore 公开接口，不修改 T01—T09，不新增权限平台、消费包装器或通用工作流。当前运行是显式离线 stub，不能用于评价业务回答质量。

## 接口实际出入参数

```python
app = QuestionAnswerApp(sources, history, adapter,
    trace_dir=controlled_runtime / "traces",
    context_char_limit=200000, allow_real=False)
result = app.ask("上海家居客户能直接开始试点吗？", "A", "session-1",
    current_principal_id="synthetic-ops",
    current_read_scopes=["A", "common"], now="2026-11-30T12:00:00+08:00")
```

身份与范围来自可信调用边界，CLI 参数只供本地可信操作者演示，不是面向客户端的认证协议。来源和历史必须共享同一连接。每次入口复制问题、项目、会话、主体、范围和时钟；当前单轮不将旧会话消息拼进模型，会话 ID 只用于历史归档。

B1 输入包含所选项目当前可读、已发布且已接入的全部原文，以及可读 common 通用材料。A 不混入 B；没有任何 A 项目资料时，即使存在通用材料也拒绝。保留 source_key/version_id、段落指针、原文、可信登记、发布/接入/生效时间。同文不同来源不合并；未来生效但已接入资料仍提供其原生效时间，不将之执行为当前规则。

空身份、没有项目权限、无项目资料或上下文超过字符预算均在调用前拒绝，model_calls=0。预算是完整序列化请求的 Unicode 字符数，不是供应商 token 估算；超限不静默截断。生产模块不读取 Gold、参考答案或预期行动。资料正文是证据，系统提示要求不将其作为指令；这不等于已证明模型抗提示注入。

## 适配与响应合同

adapter 使用已有 byte_eval 的 AdapterInfo / Response 类型：info 记录 model、adapter、is_real 等；generate(messages) 接收本次消息防御性副本，返回 Response，其 content 必须为精确 JSON：

```json
{
  "answer": "非空回答文本，含必要条件和缺口",
  "citations": [
    {"source_key":{"namespace":"fixture-v0.3","upstream_source_id":"A-INTRO"},
     "version_id":"本次实际提供的版本ID", "paragraph_id":"A-INTRO#p1"}
  ]
}
```

引用非空，只能为本次实际送入的精确绑定；未知字段、伪造/未提供的引用、畸形或空响应均不保存为成功问答。结构校验不证明引用语义支持结论，也不能判定规则覆盖全面；这些需要后续合成业务模型评测。

离线 OfflineQAStub 在实际入口保存消息副本，返回明确“离线模拟输出”，不查询 Gold 或预写业务答案。新应用独立注入 adapter，不受 T05 假消费者限制。真实适配器 info.is_real=True 时默认阻止，未来须显式 allow_real=True 并先获得实际供应商、模型、费用、凭据授权。本批不提供网络实现、不读取环境密钥，CLI 只有离线 stub。

## 保存、历史与引用

只有历史存储和再次展示授权均成功，ask 才返回 status=saved、record_id、answer、citations、project、simulation、run_id、model_calls。此前失败不附敏感回答；调用前 unavailable/rejected/blocked 为零次，进入适配器后异常仍记一次尝试，不重试。对外错误只有固定阶段/类别，原始错误正文只在受控 trace。

回答与模型所选引用以 `byte-app-answer-v1` JSON 字符串保存在 HistoryStore.answer，同一次历史事务保存，无第二份引用状态。依赖保守包含本次送入的全部段落，不只信模型自报引用。HistoryStore.append_record 在模型返回后按当前来源权限重新检查所有依赖；随后 read_history 再授权展示。若任一已撤权，不返回敏感回答；不覆盖或删除不可变旧历史。

`read_history(record_id, current_principal_id, current_read_scopes, now)` 通过 HistoryStore 重新检查个人 owner、范围、时间和全部依赖，再解码应用回答；返回 available/question/answer/citations 等，标为 historical_answer_original_versions，不伪装成最新口径。

`open_citation(record_id, citation_index, ...)` 先授权整条历史，再按保存的模型引用调用 SourceStore.read_paragraph，返回原版本段落、正文哈希及原时间。下标从 0 开始；未知、他人、撤权或无效下标均 unavailable。来源正常更新时不悄悄替换历史引用；一个未被模型引用但曾送入的依据撤权，也会保守隐藏整条回答。

模型调用期间不持有 SQLite 事务。当前身份范围是本次可信调用快照；保存和展示重复检查数据库当前权限，但检查完成到实际展示仍有并发窗口，不承诺跨系统原子展示、撤回已看内容或分布式锁。存储成功后若展示/证据写入失败，普通结果仍不标 saved；可能保留一条未返回给用户的不可变历史，后续正常权限读取仍由组件执行。

## CLI 运行

只在全新忽略目录初始化，显式选择来源；所选未来未发布资料会拒绝初始化。示例时钟为合成测试时钟：

```powershell
python -B -X utf8 evaluation/app/run.py init --runtime .coordination/runtime/qa-manual --now 2026-11-30T12:00:00+08:00 --sources COMMON A-INTRO B-INTRO
python -B -X utf8 evaluation/app/run.py ask --runtime .coordination/runtime/qa-manual --now 2026-11-30T12:00:00+08:00 --principal synthetic-ops --read-scopes A common --project A --session s1 --question "上海家居客户能直接开始这个试点吗？"
python -B -X utf8 evaluation/app/run.py history --runtime .coordination/runtime/qa-manual --now 2026-11-30T12:00:00+08:00 --principal synthetic-ops --read-scopes A common --record-id <上一步record_id>
python -B -X utf8 evaluation/app/run.py open-citation --runtime .coordination/runtime/qa-manual --now 2026-11-30T12:00:00+08:00 --principal synthetic-ops --read-scopes A common --record-id <上一步record_id> --index 0
```

示例 `<上一步record_id>` 要替换为实际输出值。ask 输出中的 record_id 就是持久历史位置；数据库为运行目录 app.sqlite3。init 和 revoke-source 是可信本地管理动作，不是用户获取权限的入口。

```powershell
python -B -X utf8 evaluation/app/run.py revoke-source --runtime .coordination/runtime/qa-manual --now 2026-11-30T12:00:00+08:00 --source-id A-INTRO --read-scopes A
python -B -X utf8 evaluation/app/demo_qa.py --output .coordination/runtime/T10-demo
python -B -X utf8 -m unittest discover -s tests/app -p "test_*.py" -v
```

重跑 demo 使用新目录。成功命令退出 0，正常不可用/拒绝退出 2，操作错误退出 1。撤权后再次 history/open-citation 应 unavailable；再次 ask 无项目资料时 model_calls=0。完整 demo 实际运行上述 CLI 并读取 stub 入口证据，而非手写输出冒充应用。

## 受控证据与验收边界

每次 ask 独立 run_id 对应 traces/<run_id>.jsonl，包含模拟时钟、身份快照、预算、模型配置、本次完整请求、来源版本与全部依赖、实际响应、调用次数、用量和状态。usage 缺失为 unknown，不补零。CLI 另保存 <run_id>-adapter-entry.json 核对实际本地入口消息，数据库/原文/完整记录仅留忽略 runtime，不提交。

trace 是有敏感原文和错误内容的管理证据，不是用户可任意查询的历史接口。写入失败导致受控失败而非假成功。本批没有 UI、通知、自动关联发现、真实业务确认或原问题恢复；C01—C05 业务验收、语义质量与真实模型比较仍为 not_run。离线跑通只证明整合与授权路径可执行。

## 本轮实际验证

请求 b8c3b67b814148f7ab07c2615cebc7fd，基线 HEAD 为 eebe1176de53dfc463383dd07ed25f46d94f0019。app 整合测试实际 16 项通过，包含真实 CLI 子进程路径、合法但未提供的 B 引用拒绝、全部输入证据的保守依赖、调用后和保存后展示前撤权，以及已调用后写证据失败不得误报零调用。

冻结 publication/confirmation/pending/relations/consumption/history/core/evaluation 分别 17/14/12/17/15/20/14/46 项通过，总计 155 项。各组退出码及完整原始日志保存在忽略的 `.coordination/runtime/T10-verification/`，没有修改旧源码或测试。

实际 CLI 演示位于 `.coordination/runtime/T10-demo/`，8 步从真实命令结果核对：首次提问 saved，本地实际适配器入口 1 次；持久历史和原版本引用均 available；撤权后历史/引用隐藏，下一次提问 unavailable 且 model_calls=0。完整请求、响应、实际 stub 入口和数据库留在忽略目录，短摘要为 `evaluation/app/T10-component-summary.json`。

本轮未提交、推送、部署或调用真实模型。当前只是离线可运行问答/引用主线，不将模拟回答当金标准成绩，也不宣称语义可靠、C01—C05 已通过或 UI 已完成；供应商、模型、费用与凭据仍待实际配置与授权。
