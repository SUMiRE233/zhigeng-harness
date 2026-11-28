# T05：本地消费前重新授权

范围仅为 `local_consumption_component_test`。独立新增消费包装层和显式本地假消费者，复用冻结的 HistoryStore.prepare_resume_context；不复制授权 SQL，不更改来源、历史、Gold、T01—T04 测试或既有证据。

## 接口与可信调用边界

```python
consumer = LocalFakeConsumer()
service = LocalConsumption(history_store, consumer)
result = service.consume(
    session_id,
    current_principal_id="synthetic-owner",
    current_read_scopes=["A", "B"],
    now="2026-12-03T12:00:00+08:00",
)
```

身份、权限、带时区时钟仍由可信调用边界逐次提供。入口先复制参数，不保存上次调用的权限。接口不接收 messages、prepared、旧 receipt 或缓存；每次显式调用产生新的 attempt_id，并调用一次公开 prepare 方法，从持久化历史重新检查本次权限。session_id 和 owner 都不从自然语言自称推断。

LocalConsumption 仅接受本批 LocalFakeConsumer 实例，未实现动态插件、网络适配器、密钥或真实模型配置。它不是针对不可信 Python 代码的安全沙箱；本地消费者及其子类是受信任开发代码。生产接入需要另行评审，不能通过将真实调用伪装为 fake 绕过授权。

### 消费者实际入口与回执

LocalFakeConsumer.consume(attempt_id, messages) 在入口将实际收到参数独立深拷贝到内存记录，然后才执行本地行为。默认返回 `{status:accepted,attempt_id:本次ID}`。可显式选择 raise、invalid_status、wrong_attempt 模式用于测试，或 mutate_messages=True 测试传入对象被消费者修改的情况。没有自动重试。

包装层只交付本次非空、完整且按 user/assistant 配对的 prepared 消息，顺序保持原样，交付使用独立深拷贝。消费者修改收到对象不会改变后续构造或已保存证据。只有回执状态为 accepted、attempt_id 精确匹配且结构有效，才返回 `{status:local_consumed,attempt_id:本次ID,consumer_attempted:true}`。普通结果不附完整消息或消费者额外输出。

consumer.calls 与 service.attempts 返回本地记录的独立副本。前者包含敏感合成消息，属于受控测试证据，不能作为普通用户历史查询接口；后者仅含本地 attempt ID 和固定状态，不保存会话、问题、答案或异常正文。无持久任务队列、授权租约或通用审计平台。

## 失败语义与调用计数

| 路径 | 结果 | 消费者调用 |
|---|---|---|
| 本次 prepare 为 unavailable | `{status:unavailable,consumer_attempted:false}` | 0 |
| prepare 抛异常、非法/空消息或仍持有数据库事务 | `{status:failed,stage:prepare,consumer_attempted:false,outcome:not_attempted}` | 0 |
| 有效本地 accepted 回执 | `{status:local_consumed,attempt_id,consumer_attempted:true}` | 1 |
| 入口抛异常、无效回执、错配 ID | `{status:failed,stage:consumer,consumer_attempted:true,outcome:unconfirmed}` | 最多 1，已尝试 |

错误仅使用固定阶段与类别，不回显异常正文、会话标识或被过滤记录。准备失败绝不使用此前成功消息兜底。消费者可能已经收到内容后才抛异常，未确认不能描述为零调用或未交付。一次 consume 最多调用一次，不自动重试；连续两次显式调用可能各交付一次，每次都须重新检查，不承诺跨调用幂等或 exactly-once。

local_consumed 仅确认本地假消费者接受，不表示真实模型调用成功、历史已恢复、业务完成或产生了新答案。消费包装层不写历史、来源或恢复状态。

## 撤权与并发窗口

权限判断依据本次 prepare 内的 SQLite 读事务快照。prepare 返回后已释放事务，包装层立即同步交付假消费者；不持有数据库事务执行消费者代码。

**检查结束与消费者入口之间仍有撤权窗口。** 确定性测试包装 prepare，在其返回后由另一连接提交撤权：本次可以交付该先前快照允许的消息；下一次调用重新 prepare，必须过滤已经撤权的 A 及依赖子记录。该测试记录边界事实，不是实时撤权保证。本模块不能撤回已经交付的内容，也不声称交付时原子授权。

旧预览不构成通行证：先预览、再撤销 A，随后 consume 将重新构造，仅交付独立 B 问答；若全部不可读则不调用消费者。即使旧预览或以前返回的记录副本被修改，也不能污染本次授权结果。

## 离线复现与证据

```powershell
python -B -X utf8 -m unittest discover -s tests/consumption -p "test_*.py" -v
python -B -X utf8 -m unittest discover -s tests/history -p "test_*.py" -v
python -B -X utf8 -m unittest discover -s tests/core -p "test_*.py" -v
python -B -X utf8 -m unittest discover -s tests/evaluation -p "test_*.py" -v
python -B -X utf8 evaluation/consumption/demo_consumption.py --output .coordination/runtime/T05-demo
```

演示要求全新目录，重跑更换 T05-demo-2。数据库和完整合成历史、预览、消费者实际入口参数及本地结果只写入忽略的 runtime 目录。evidence.json 的 actual_consumer_entries 来自假消费者入口保存的参数，不是包装层计划数据。证据写入失败直接使演示失败，不吞掉错误或把已发生调用改记为未调用；已发生的内存调用事实不因此改变。摘要从实际调用和返回值计算，不用预设常量冒充计数。

演示包含正常消费、预览后撤权仅 B 交付、消费者入口后异常未确认和全部撤权零新增调用。输入只读加载显式来源，问题回答均为合成文本；无需 API 密钥、网络或第三方依赖。Git 只纳入源码、测试、本文及可选短摘要，不提交数据库、WAL/SHM、journal 或完整消息证据。

C02 端到端、真实模型调用与真实恢复仍为 not_run，不因本地交付确认而升级项目验收。

## 本次实际验证

请求 1f40bd768a434222a63a91c4f3c632ac，基线 HEAD 为 8c9db449243bf456a594c60e3a2399a1d01602f4。本批消费测试实际 15 项通过；冻结的 history 20 项、core 14 项、evaluation 46 项回归通过。未自行提交、推送或派发。

实际执行上述 T05-demo 演示后，又以全新 `.coordination/runtime/T05-demo-final` 复核最终证据副本处理。最终演示记录 8 步操作、3 次实际消费者入口：两次 accepted 假消费者调用分别收到 6 条与 2 条消息；另一次假消费者在入口记录 2 条 B 消息后抛异常，包装层返回 failed/consumer/unconfirmed，consumer_attempted=true。全部撤权后零新增调用，返回 unavailable。素材哈希前后不变。

新增证据写入失败测试在第一次实际交付后令 evidence.json 写入抛 OSError：演示明确抛错、没有成功摘要，内存证据仍显示已发生 1 次调用和 6 条入口消息，没有改记零调用。撤权窗口测试则明确观察先前快照交付，再验证下一次重新过滤；不据此声称实时撤权保证。

完整证据和数据库仅在忽略 runtime 目录；可交付短摘要为 `evaluation/consumption/T05-component-summary.json`，不含完整历史消息。所有结果仅为组件测试，仍待独立 Reviewer 验收。
