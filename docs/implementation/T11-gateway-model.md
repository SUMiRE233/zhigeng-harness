# T11：指定网关接入与小量合成问答驱动

本批 Builder 只运行 mock 网络测试，不读取项目真实 .env、不发出真实请求。真实运行由协调端在固定提交验收后统一计数。用户授权范围是合成资料、项目 .env 指定网关及 6—6.2 模型；没有官方地址回退、自动重试、模型切换或供应商切换。

## 同一 CLI 的显式网关模式

ask 默认仍为 T10 本地 stub。只有同时指定 `--adapter gateway --allow-real` 才加载真实适配器和 env 文件；没有 allow-real 时返回 blocked、model_calls=0，连配置都不读取。history 和 open-citation 复用原入口，不读取密钥、不构造网关、不发请求。qa.py 与既有授权、存储、引用行为完全冻结。

```powershell
python -B -X utf8 evaluation/app/run.py init --runtime .coordination/runtime/gateway-manual --now 2026-11-30T12:00:00+08:00 --sources COMMON A-INTRO B-INTRO
python -B -X utf8 evaluation/app/run.py ask --runtime .coordination/runtime/gateway-manual --now 2026-11-30T12:00:00+08:00 --principal synthetic-ops --read-scopes A common --project A --session gateway-s1 --question "上海家居客户可以直接开始投放吗？请给出依据。" --adapter gateway --allow-real --env-file .env --model gpt-6.1-sol --reasoning-effort low --max-completion-tokens 1024 --timeout 60 --max-requests 6
```

使用真实 ask 输出的 record_id 查历史、开引用，与 T10 相同，不再添加网关或密钥参数：

```powershell
python -B -X utf8 evaluation/app/run.py history --runtime .coordination/runtime/gateway-manual --now 2026-11-30T12:00:00+08:00 --principal synthetic-ops --read-scopes A common --record-id <实际record_id>
python -B -X utf8 evaluation/app/run.py open-citation --runtime .coordination/runtime/gateway-manual --now 2026-11-30T12:00:00+08:00 --principal synthetic-ops --read-scopes A common --record-id <实际record_id> --index 0
```

`<实际record_id>` 需替换。CLI 身份/权限仍是本地可信调用参数，不是客户端认证协议。原历史、版本引用及撤权检查不因网关模式改变。

## 指定配置与传输边界

GatewayAdapter 必须从显式 env_file（默认仓库根 .env）读取非空 OPENAI_API_KEY、OPENAI_BASE_URL。绝不读取进程环境变量、用户级认证或 SDK 默认地址补齐。示例只表示格式，不包含可用密钥：

```dotenv
OPENAI_API_KEY="your-own-key"
OPENAI_BASE_URL="https://your-configured-gateway.example/custom/v1"
```

仅支持普通 KEY=value、单/双引号包裹完整值、整行 # 注释与空行。不解析 shell、export、变量插值、多行值或行尾注释；重复字段、缺字段、空值和不闭合引号清楚失败。配置错误只输出固定错误码，不回显值。

基础 URL 必须为 HTTPS，无用户密码、query、fragment 或空白；保留整个路径，只移除尾部斜杠并拼接 `/chat/completions`。上例实际请求 `/custom/v1/chat/completions`，不用 urljoin 丢弃路径。禁止自动重定向；3xx 作为 HTTP 错误，不把 Bearer 凭据转发到另一个地址。不读取环境代理，TLS 使用默认 CA 与主机名验证，不提供关闭验证或回退选项。

## 参数、限额与响应

```python
adapter = GatewayAdapter(env_file=project_env, model="gpt-6.1-sol",
    reasoning_effort="low", max_completion_tokens=1024, timeout=60,
    max_requests=6)
```

兼容冻结 AdapterInfo/Response，is_real=True，可同时注入冻结 B1 runner 与 T10 QuestionAnswerApp；两者仍须显式 allow_real=True。允许模型标识以 gpt-6、gpt-6.1 或 gpt-6.2 开头，后缀为普通模型名段；起步配置为 gpt-6.1-sol/low，不探测或更换模型。reasoning_effort 支持 low/medium/high，输出预算为 1—1024，timeout 为 (0,60] 秒，单实例请求上限为 1—6，默认 6。

每次在网络入口前增加 request_count，失败也消耗预算；达到上限后本地拒绝，不重试、不另建实例规避。上限是该适配器实例的计数，不是跨进程预算服务；协调端应集中记录所有真实运行。单独 CLI ask 通常最多一次请求；批量验证必须用下文共享实例驱动。

只接收正常 2xx、非空字符串 content、finish_reason=stop。HTTP错误、超时、空/畸形响应、其他结束原因及 length 截断均失败，不伪装成完整回答。prompt_tokens/completion_tokens 的有效非负整数映射为 input_tokens/output_tokens；缺失字段保持未知，应用/审阅层显示 unknown，不填零、不估费用。原请求 JSON 保留 model、reasoning_effort、max_completion_tokens、messages。

API key 和 Authorization 请求头不进入 AdapterInfo、调用记录或异常。原始 HTTP 错误正文不读取、不回显给 QA trace；错误只有固定分类码。2xx 响应先完整解析 JSON，再统一脱敏后保存结构化 response；不保存解析前的 response_text，畸形或无法解析的原响应保守丢弃。脱敏覆盖 JSON 转义回显、嵌套 JSON 字符串中的敏感字段，以及字符串中多层转义后可恢复的已知密钥；发现已知密钥时可保守遮蔽整个字符串。成功和失败路径共用这一份安全表示，结构化响应不保证原字节格式。请求头只用于 urllib Request，在测试内存检查，不写证据。

## 协调端小量实测

以下命令是准备给协调端的真实调用入口，Builder 本轮没有执行：

```powershell
python -B -X utf8 evaluation/app/real_smoke.py --output .coordination/runtime/T11-real-smoke --allow-real --env-file .env --model gpt-6.1-sol --reasoning-effort low --max-completion-tokens 1024 --timeout 60 --max-requests 6
```

新目录中一份共享 adapter 先运行冻结 runner 的 B1/Q01、Q08，各一次；再运行同一两条原始问题的应用路径，各一次。预期 4 次、绝对上限 6 次，不自动补跑失败。B1 使用原提示和全部授权快照，应用使用自己的项目上下文和结构合同；不将两者不同输出格式称为严格 H 收益对照。只取原问题、快照和角色输入，不拼入 expected/must_not 或参考答案。

应用成功保存后实际读取历史并展开全部引用，再撤销该合成数据库的全部 A 来源权限，核对历史与引用隐藏、再次提问零新增网络。若某条失败，继续保存真实状态和下一条样本，不填写假回答。退出 0 要求两条 B1 完成、两条应用保存且全部历史/引用/撤权检查符合预期；否则退出 1，普通失败不触发自动重试。

证据包括 B1 原始 manifest/trace、应用请求/响应 trace、打开的原引用、脱敏 gateway-calls、逐路径状态、逐次延迟/usage 与实际总计数。即使驱动全局失败，出口也保留已知 request_count，不能假报零请求。完整内容只存忽略 runtime，不提交 .env、数据库或密钥；日志视为受控管理员证据。

## 离线验证与结果限制

初次交付实际执行结果（Builder）：gateway 新增 12 项全部通过；冻结 app 16 项及其余 155 项回归全部通过，共 183 项。初次日志保留在 `.coordination/runtime/T11-offline-verification/`，不覆盖失败审阅证据。每个目录使用下方同一 unittest discover 命令，仅替换 `tests/gateway` 为对应目录：app、publication、confirmation、pending、relations、consumption、history、core、evaluation。

其中 mock smoke 实际共享同一适配器执行 4 次 fake opener 调用，两条应用问答均保存并展开引用，撤权后的历史/引用不可见且再问零新增调用；这不是四次真实请求。Builder 未读取真实 `.env`、未发起网络请求，真实网关验证由协调端执行。

```powershell
python -B -X utf8 -m unittest discover -s tests/gateway -p "test_*.py" -v
```

专项使用临时假 key、fake opener 和本地合成库，无真实配置和网络。覆盖指定来源、路径保留、无回退/重定向/重试、正常 TLS、上限计数、错误脱敏、usage、截断、CLI 显式开关及共享四次驱动。冻结 app 16 项与前序 155 项按原目录回归。

小量真实运行也只证明特定网关、配置和这几个样本可运行。尚未证明优于 B1、覆盖完整知识库、C01—C05 完整业务通过。真实批准、确认后原问题恢复、UI 和提醒仍留后续；mock 通过不能替代真实网关结果。

## T11-R1/R2 局部修复验证

usage 提取已与回答有效性分离：在检查 choices、content 和 finish_reason 前，逐字段保留有效非负整数。截断、空 choices 等失败仍保留已知用量；一项无效不会抹掉另一项有效值，无效 usage 仍使调用失败。驱动 summary 的每次调用均提供 input_tokens/output_tokens，缺失或无效字段为 unknown，保留真实零值。失败状态、请求计数、上限和零自动重试保持不变。

本轮实际执行 gateway 16 项及冻结 171 项，共 187 项全部通过。命令仍为上述 unittest discover，逐目录日志、完整命令及退出码位于 `.coordination/runtime/T11-R1-R2-offline-verification/results.json` 和同目录日志。新增回归覆盖成功、截断、非法结构、畸形原字节、多层 JSON 转义和嵌套敏感字段；对持久化 JSON 递归解码检查假密钥不能恢复，并核对失败 smoke 的已知/unknown 用量槽位。成功和失败 smoke 均实际检查生成的 JSON 证据。仅使用临时假密钥及 fake opener；没有读取真实 `.env` 或发起网络请求。
