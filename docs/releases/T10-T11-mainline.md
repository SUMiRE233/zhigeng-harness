# T10—T11：单轮问答主线交付

日期：2026-11-29。维护人：sumire。设计基线保持 v0.3。

现在可从 CLI 初始化合成资料，调用项目 .env 指定网关提问，保存问答，并按不可变版本展开引用原文。历史与引用读取重新授权；来源撤权后隐藏旧回答，再次无资料提问零模型调用。

## 已验收版本

|交付|固定提交|独立验收|
|---|---|---|
|T10 单轮问答、历史与原版本引用CLI|cdf155afb5ae9cecf0f1601f8cbf24065e0aa0b8|Reviewer PASS：7f86270b35b24873acf19e2dd6b4ba3e|
|T11 自定义网关与小量实测驱动|10e7170baf17a7d2841dae5c302492a39bb181ab|Reviewer PASS：45536bff89964222a9b16729a1dd3e15|
|S01 阶段验收|10e7170baf17a7d2841dae5c302492a39bb181ab|Stage PASS：9e7e3e33a9f24edba0dcec4a40fa0309|

Stage 使用6 Astra/high，本批只调用一次；Builder为6.1 Sol/medium、日常Reviewer为6.1 Sol/high，实际turn记录已核对。T11初版4b06732819b18e8e4c71b15e76796343fc61e42e因转义密钥留痕及失败usage缺失被REJECT；一次局部返工修复，两条原样探针及新增回归支持修复，旧失败记录保留。

## 实际验证

- 固定提交无网络复测187项：gateway16、app16、publication17、confirmation14、pending12、relations17、consumption15、history20、core14、evaluation46，全部通过。执行前后固定worktree干净。
- 原离线CLI演示8步：提问、查历史、开引用、撤权及再次零调用。
- 指定网关真实小样4次：B1/Q01、Q08各一次；新应用同样两题各一次，2条问答保存，9个引用均可展开，两组撤权后历史/引用隐藏且再问零新增网络调用。
- 阶段通过后，协调端在同一代码上补充真实CLI/Q08一次：初始化、真实提问、查历史、开引用4步均通过。该项为额外功能验证，未再次调用Stage。
- 真实请求累计5/6次，requested/reported model均为gpt-6.1-sol、力度low，每次输出上限1024、零自动重试。网关报告身份不作为底层模型供应链的额外证明。
- 实际总usage：输入13037、输出2431 token。网关实际费用未知，不套用官方单价。所有请求仅发往项目.env的OPENAI_BASE_URL，无官方URL或环境变量回退。密钥不提交，真实证据未发现明文配置密钥。

Q01回答区分申请资格、验收、审批和投放，未承诺全部零售开放或12月全国上线；Q08保留两份正式通知的冲突，没有仅按发布时间认定恢复受理。Stage按原引用核对了这两个样本，未发现本阶段阻塞项。

## 如何使用与查证

- [T10接口及CLI命令](../implementation/T10-question-answer-cli.md)
- [T11真实网关模式及参数](../implementation/T11-gateway-model.md)
- [四对话职责与模型设置](../coordination/FOUR-THREADS.md)

完整本地证据不随Git分发：日常复测在 `.coordination/runtime/45536bff89964222a9b16729a1dd3e15/verification-results.json`；阶段原回复在 `.coordination/runtime/9e7e3e33a9f24edba0dcec4a40fa0309/response.json`；四次真实小样在 `.coordination/runtime/T11-live-smoke/`；真实CLI记录在 `.coordination/runtime/T11-real-cli/`。各有请求、实际响应、用量和引用位置。测试、演示和业务调用由协调端执行；两个Reviewer独立查证并如实说明执行归属。

## 本批停止点与未完成项

预算池2026-11-29-mainline，起始1795925094.584746，上限90分钟/8工作轮、单轮15分钟。已用7/8轮、约59.55分钟，包含一次T11返工及唯一一次Stage。剩余1轮不足启动一项新开发并完成独立复审，停在当前验收版本，不自动重置或消耗剩余模型请求。

本次是两个合成问题的小量功能样本。B1与应用的提示、上下文范围和输出格式不同，B1评分仍not_run；不宣称严格H收益、全量语义质量、C01—C05完整业务通过。真实CLI身份与权限参数是可信本地操作边界，不是生产认证。真实网关全部失败行为也未覆盖。

下一阶段优先接通“授权确认 → 补充来源发布 → 恢复原问题并生成可追溯新回答”，复用T07—T09，不新增无关框架。UI、提醒、真实组织身份、生产部署仍未完成。所有代码及文档仅本地提交，未推送或部署。
