# T14：最小本地测试页面

日期：2026-11-29。维护人：sumire。设计基线保持 v0.3。

页面已接通现有工作台：粘贴资料 → 预览导入 → 问答与原文引用 → 建待确认 → 本人输入 → 独立预览发布 → 恢复原问题 → 新旧对照。正常操作无需写 JSON、复制 ID 或填写时间，刷新后可继续。使用标准库本地服务和原生单页，无前端构建步骤。

## 直接使用

本次服务已启动在 **[http://127.0.0.1:8765/](http://127.0.0.1:8765/)**，工作区 `T14-web-test`，真实模式使用项目 `.env` 指定网关；当前外发授权限合成资料。可在“待确认事项”选已有示例，点击“查看新旧对照”，只读不会新增模型请求；也可从第一区粘贴合成资料开始。

之后停止现有服务再启动同名工作区：

```powershell
python -B -X utf8 evaluation/app/web.py --workspace T14-web-test --adapter gateway --allow-real
```

前台运行时按 Ctrl+C 停止；端口占用可加 `--port 8766`。省略真实模式两个参数为离线流程模拟，不能据此评价业务答案。详细操作见 [页面说明](../implementation/T14-local-web.md)。

本次后台测试服务信息在 `.coordination/runtime/T14-browser/server-info.json`。需要停止它时，在同一 PowerShell 中核对命令后停止对应进程：

```powershell
$webInfo = Get-Content .coordination/runtime/T14-browser/server-info.json -Raw | ConvertFrom-Json
$webProcess = Get-CimInstance Win32_Process -Filter "ProcessId=$($webInfo.pid)"
if ($webProcess.CommandLine -like '*evaluation/app/web.py*' -and $webProcess.CommandLine -like '*T14-web-test*') { Stop-Process -Id $webProcess.ProcessId }
```

## 验收与版本

- 实现固定提交：`0cc6903e43987f58b10a27a4d4f0e9960261f3e4`。
- 日常 Reviewer PASS：`9594ecc6e07f42a0a5a8c572ec40c8f8`；本页面唯一一次 Stage PASS：`3eb187c598cb4b81a7785b7cc7ab1836`。
- Builder 6.1 Sol/medium、日常 Reviewer 6.1 Sol/high、Stage 6 Astra/high，实际 turn 已核对，仍为原四个对话。
- 最终独立验证共 221 项：冻结 212 项及三条旧演示在禁网沙箱通过；web 9 项在回环限定入口通过，含8项本机HTTP与1项实际JS回归（5个场景）。初次沙箱因 WinError10013 禁止回环而失败，原记录保留，未混称一次全在原沙箱通过。
- Chrome实际渲染及点击通过 17 步：预览取消、导入、原问、原文、事项、未就绪拒绝、本人输入、独立发布、新答、对照、重放、刷新和窄屏。390px视口的scrollWidth为390，无横向溢出。该验证是自动化headless浏览器测试，不是真人可用性测试。
- T14新增两次真实请求，原答为未设定、新答为本人合成场景内17分钟，引用补充固定版本，未冒充组织批准。gpt-6.1-sol/low，每次上限1024输出token，零重试；新增输入 1558、输出 349 token。与T13合计同池4/6次，费用以网关账单为准，无官方URL回退。

初版 `df23d1defe610a719bc0b906d2a9ae5eb70ebbd4` 因仅补充撤权时页面可能保留缓存的新回答对照而被拒绝。一次局部修复后，每次刷新先清空旧读取面板，响应也须符合最新可读列表才显示。同一实际JS回归能检出原版本问题并在修复后通过。

Chrome还以拦截授权state回包验证刷新后旧对照清空，明确不是实际修改这条真实样本的ACL；独立HTTP回归实际撤销合成补充，验证原事项仍可读、新答及补充引用不可读。两层证据没有混作一次真实ACL变更的浏览器端到端操作。服务端撤权后不承诺无需任何请求即可即时清屏。

## 范围、预算与证据

本次沿用T13预算池，未重置：起始 1795937824.7631595，90分钟/8工作轮，截至维护约 74.17 分钟，已用8/8轮。T13用了3轮；T14用了5轮，包含一次局部返工和本页面一次Stage。阶段已完成，不追加开发轮次或模型请求。

同名工作区与CLI共享资料、历史、授权、session、父依赖及六次保守模型预留；失败也占用，重启不清零。页面的“剩余4次”是当前工作区计数，不是本预算池还能自动调用4次；协调端同池只剩2次，未消耗。

当前限可信本地本人、项目A及合成资料；仅监听127.0.0.1，不是生产认证、多用户服务、完整安全审计、提醒或完整C01—C05验收。原生CUA/Node REPL因Windows沙箱初始化故障未使用；测试工具隔离在忽略runtime，以现有Chrome和[Playwright官方接口](https://playwright.dev/docs/api/class-browsertype#browser-type-launch)完成验证，未增加产品前端依赖。

实际截图、17步及HTTP结果、网关响应和用量：`.coordination/runtime/T14-browser/`。完整资料/模型trace在 `.coordination/runtime/workbench/T14-web-test/`；独立结果在 `.coordination/runtime/9594ecc6e07f42a0a5a8c572ec40c8f8/`；Stage原回复在 `.coordination/runtime/3eb187c598cb4b81a7785b7cc7ab1836/response.json`。凭据与完整测试工件不提交。代码及文档仅本地提交，未推送或外部部署；本机测试服务保留供sumire试用。
