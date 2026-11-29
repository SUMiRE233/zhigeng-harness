# T14 最小本地页面

## 启动与停止

```powershell
python -B -X utf8 evaluation/app/web.py --workspace my-work
# 或
.\start-byte-web.ps1 -Workspace my-work
```

终端会打印实际本地地址，默认 **http://127.0.0.1:8765/**。在本机浏览器打开，按 **Ctrl+C** 停止终端服务。端口占用时用 `--port 8766` 或启动器 `-Port 8766`。只监听 127.0.0.1，不对外部署，不自动打开浏览器。

默认离线 EvidenceStub，只验证引用与保存流程，不判断业务结论。无需安装前端依赖或构建；单页使用原生 HTML/CSS/JS，无 CDN。桌面两列、窄屏单列，文本可换行。

**同名 workspace 与 T13 终端工作台完全共用** `.coordination/runtime/workbench/<名称>/` 下的 operator.json、app.sqlite3、workbench.sqlite3、原 session、ID 关联及保守请求预留。刷新或重启不会清零；不要为重测预算另起工作区规避限制。配置是可信单机本人登记，不是生产认证、共享或组织权限系统。

## 页面操作

1. 顶部查看工作区、模式、已预留次数及真实模式剩余次数。
2. 导入：填写标题、粘贴完整纯文本，点击预览，核对后另行“确认导入本人资料”。取消预览只清除页面状态，不发送写请求。来源身份仅为本人输入，不冒充组织批准。
3. 提问：填写任意原问题，点击提问并保存；从历史下拉框查看已有回答。每个引用按钮可展开原版本、原段落、当前标题/登记身份、发布时间/生效/接入时间和原文。标题与身份标明是当前登记，不误当成历史元数据。
4. 待确认：选择原回答，明确填写缺口，建立事项；不会自动检测缺口，也不会自动认为采用了回答。
5. 本人输入：选择事项，输入 statement 并明确记录；这一步仅形成输入回执，不产生补充来源。
6. 独立发布：另外提供完整补充标题和正文，先预览，再明确点击发布；不会将 statement 静默转换为正式资料。修改正文或切换事项会使预览失效，必须重新预览。
7. 恢复：点击恢复原问题。原问题、项目、session、owner 由当前授权的原记录取得；新答继承全部父依赖，实际引用补充且持久保存/关联后才显示完成。完成尝试再点只读结果，零新增调用；未完成或未知时不会自动重试，须另行点击“显式开始新尝试”并再次确认。
8. 对照：查看旧答、新答和新增引用绑定数量，各自引用仍可展开原文。引用变化不证明语义结论改变；提示核对适用范围及未决条件，原 pending 仍为待确认，保存不等于采用/解决。

请求处理中禁用按钮和选择器，前端没有 POST 自动重试、轮询问答或额外模型总结。页面加载只读取状态，不发起问答。EOF/中断、关联失败和模型失败沿用冻结组件的不完整/unknown 状态，不假报成功或全链路回滚。

## 真实模式与本池约束

```powershell
python -B -X utf8 evaluation/app/web.py --workspace <已批准的工作区> --adapter gateway --allow-real
# 或
.\start-byte-web.ps1 -Workspace <已批准的工作区> -Adapter gateway -AllowReal
```

仅限已授权合成资料，真实实测由协调端在固定提交后执行。未给 `--allow-real` 直接拒绝；只读、取消、无资料不构造网关或读取 `.env`。实际进入模型时复用原 LazyAdapter / GatewayAdapter：项目 `.env` 指定网关、gpt-6.1-sol/low、1024 输出上限、60 秒，无官方 URL/凭据/模型回退、重定向或自动重试。

同一工作区跨重启六次保守预留；构造/请求失败及中断不退还，不把预留数当实际计费或 token 用量。**本批预算池已经实际使用 2/6，网页目标新增 2 次，最多再新增 4 次**。协调端须统一核对整个池的实测记录；工作区上限不等于跨所有不同工作区的全局预算服务。建议复用原批准工作区，禁止通过换名重置已用预算。

可在页面手动使用独立正向样本：初始资料写“本人合成参数窗口分钟数尚未确定”；原问题问该参数；本人 statement 明确设为 17 分钟；独立补充正文写清“在本人合成场景内适用，不是组织批准”。目标仅原问和恢复两次真实请求，其余按钮不新增模型调用。不得用 stub 结果冒充实际参数结论。

## 本地浏览器边界

服务只允许本端口的 `Host: 127.0.0.1:<端口>`；有 Origin 的读取须同源，所有 POST 必须同源 Origin 加每次服务启动随机的 X-Byte-Token。拒绝 cross-site Fetch Metadata，不开放 CORS。浏览器通过受同源保护的状态接口取得启动 token，不接触 `.env`、API key 或完整网关 URL。重启后旧 token 失效。

静态路径只允许 `/`、`/app.js`、`/style.css`；动态接口是固定白名单，不按客户端路径读文件。拒绝路径穿越、未知接口、未知输入字段及浏览器传入 principal/scope/owner。JSON 请求体最多 1 MiB，拒绝分块传输和非 JSON 写请求。无远程静态依赖，响应 no-store、nosniff、同源资源策略及限制性 CSP，禁止 iframe 嵌入。

资料、答案、引用及错误都用 textContent / DOM 文本节点渲染，没有 innerHTML、eval 或 HTML 拼接执行。读取/列表/引用/事项/对照每次重新加载 operator 并调用公开授权 API；拒绝后不返回缓存内容，页面清除相应旧结果并重新读取授权列表。自己的索引只查 T13 自有表，不读 core 私有表。异常仅返回固定中文提示，不回显原始异常/堆栈/凭据。

上述仅为单机测试的基本浏览器边界，不宣称生产认证、完整安全审计或多人并发服务。同步标准库 HTTPServer 一次处理一个请求，适合当前单人本地使用；模型运行时其他请求可能等待。

## 验证与证据

```powershell
python -B -X utf8 -m unittest discover -s tests/web -p "test_*.py" -v
node --check src/byte_app/static/app.js
```

测试仅连接 127.0.0.1 随机端口，模型全部 stub/fake；不读真实 `.env`、不访问外网或业务模型。专项覆盖实际 HTTP 完整闭环与重开、只读/取消/无资料零网关构造、Host/Origin/token、路径穿越、大小与字段限制、文本渲染边界、撤权不泄漏、失败与结果关联故障、完成重放零调用、跨重启六次保守预算及启动 token 更新。

本机 HTTP 请求/结果证据位于 `.coordination/runtime/T14-http-evidence/`，启动 token 未保存在该证据。完整测试日志与逐条命令/退出码位于 `.coordination/runtime/T14-offline-verification/`。旧 212 项不作任何修改。浏览器实际操作、窄屏视觉检查及真实两次模型效果仍由协调端在固定提交后完成；Builder 的 HTTP 测试不替代这些验收。

本轮实际执行：本机 HTTP 专项 7 项及冻结 212 项全部通过，共 219 项；原生 app.js 的 `node --check` 通过。对照区引用点击后沿用同一原文区域，并调用 scrollIntoView 将结果滚入视口，避免读者看不到上方展开结果。没有扩展侧栏或额外框架；当前不留常驻测试服务，协调端可按上述启动命令开启固定提交进行浏览器验收。

## T14-R1：原事项仍可读时的撤权刷新

首次审阅指出：原事项和输入仍可读，单独撤销补充来源时，state 虽移除新 record 并返回 attempt_status=unavailable，旧刷新条件却只看事项是否还在，可能保留已渲染的新回答、引用和对照说明。重复点击已有输入会返回 already_recorded 并刷新，不能依赖这个写响应为 unavailable 才清理。

修复采用最小保守边界：**每次 refresh 开始就清空所有已展示的回答、引用、旧/新对照和对照说明**，包括刷新本身失败的情况。不根据“事项仍可读”推断新回答也可读。选择保留时，使用者仍须通过“查看回答”或“查看对照”重新调用当前授权 API 读取；不使用旧 DOM 片段恢复显示。原问或恢复请求返回后，如果紧接着的 state 已不再列出该 record，也不把先前响应重新画回页面。没有新增轮询、模型调用或框架。

实际 JS 回归命令：

```powershell
node tests/web/frontend_refresh.cjs
python -B -X utf8 -m unittest discover -s tests/web -p "test_*.py" -v
```

Node 在最小内存 DOM/fetch 夹具中执行**实际生产 app.js 及实际按钮事件处理器**，不是重写刷新实现。五个场景覆盖选中原 record/新 record 后重复确认触发撤权刷新、刷新网络失败，以及原问/恢复响应之后的即时撤权。先实际绘制新回答、补充原文及对照，再验证它们被清除，原事项保留且原回答可重新授权读取。该夹具不替代真实 Chrome 浏览器验收。

新增 HTTP 场景仅撤销补充来源：确认原 record、原事项及输入仍可读；重复确认返回 already_recorded；state 只保留原 record、事项的 attempt/publication 状态不可用；新回答、新引用和对照均不可读，保守次数保持 2。后端、核心和既有测试判据未修改。

审阅提供的历史执行边界继续保留：协调端在原禁网环境的 HTTP 首跑曾因 WinError10013 未进入断言，随后在受控回环环境重跑原 7 项通过；不能将那两次执行混称为原沙箱一次全部通过。本次 Builder 仅做本机回环 HTTP 与内存 JS 验证，没有为环境更改服务代码、访问真实 `.env` 或发起真实模型请求。

本次修复实际结果：web 专项 9 项（8 项本机 HTTP、1 项实际 JS 测试含上述 5 个场景）及其余冻结 212 项全部通过，共 221 项；node --check 通过。同一 JS 回归另对固定原提交 df23d1defe610a719bc0b906d2a9ae5eb70ebbd4 的 app.js 执行，按预期以 stale read panel 断言失败，证明能检出原问题。该预期失败单独标记为 regression_detected，不混入通过统计。

完整命令、退出码和逐目录日志：`.coordination/runtime/T14-R1-verification/results.json`；原提交预期失败证据：同目录 `baseline-regression.log`；修复后实际 JS 五场景：`.coordination/runtime/T14-R1-frontend/actual-js.log`；新 HTTP 场景原始结果：`.coordination/runtime/T14-http-evidence/test_only_supplement_revoked_issue_survives_repeat_confirm_refresh.json`。本轮没有修改 web.py、核心、预算机制或网络环境，没有新增真实模型请求；真实浏览器复审仍待协调端执行。
