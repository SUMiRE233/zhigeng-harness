# T13 本人知识终端工作台

## 开始使用

仓库根目录执行：

```powershell
.\start-byte.ps1
# 或
python -B -X utf8 evaluation/app/workbench.py --workspace my-work
```

默认是离线 EvidenceStub：只复制实际资料引用，回答统一说明“不判断业务结论”，不能用来评价业务回答质量。首次自动建立项目 A 的本人工作区；无需提供 JSON、ID、时间、配置或数据库。退出后以同一个 workspace 名称重开即可继续，不会重新创建会话或清空请求预留。

工作区路径为 `.coordination/runtime/workbench/<名称>/`，名称只允许文字、数字、下划线及短横线。当前范围是可信单机本人的合成文本资料；不是生产认证、共享知识库、组织审批或真实客户授权系统。拥有本地 operator 文件写权限的操作员能修改自己的合成登记；不要把该入口直接当不可信用户 API。

## 菜单操作

1. **导入文本**：输入标题和 UTF-8 文件路径，预览完整正文，输入“导入”后才发布到本地受控资料库。每次生成独立来源 key，正文相同也不会合并来源身份。正文 SHA256 按实际发布文本精确计算，身份仅为 personal_input，不冒充组织决定。
2. **任意提问**：输入自己的问题。会话、record ID 和带时区时间自动产生。无资料或授权不足时不调用适配器；有效返回才能保存历史。
3. **历史/引用**：按序号选原回答，再按引用序号打开原文。显示当前来源标题、当前登记身份、引用的原版本/段落、发布时间/生效时间/接入时间和原文。标题与身份明确标为当前登记，不能误当成历史版本元数据。
4. **建待确认**：选择原回答，手动填写明确缺口；系统不声称自动识别 gap。
5. **事项/本人输入**：选择事项并显式输入 statement，形成本人输入回执；这一步不会发布来源。已有输入可当前授权读取；当前薄流程不覆盖编辑既有回执，需要另一轮时新建事项。
6. **预览独立发布**：选择已有输入的事项，另外提供完整补充标题和 UTF-8 文件路径，预览全部正文，再明确输入“发布”。由 ResumeApp.publish 复用原授权及发布回执；statement 不会静默变成正式来源。空输入、取消、无效文件均不会创建补充来源。已记录的发布指令不自动重试。
7. **恢复原问题**：选择事项；原问题/项目/session/owner 从当前授权的原记录取得。开始前持久保存显式 attempt ID，随后通过 ResumeApp 使用当前全量资料重新问答并继承旧依赖。只有有效保存、实际引用补充版本并关联成功才显示 completed。完成尝试重复操作只读原结果，零新调用；失败或未知尝试不会自动重跑，必须另外输入“新尝试”才允许明确重跑。
8. **新旧对照**：展示原回答、新回答、各自原文引用以及 record 关联；程序只比较新增引用绑定，不根据文本差异宣称语义结论改变。始终提示核对适用范围和未决条件，已保存不等于采用/业务解决，pending 不改为 resolved。
0. **退出**：ID、关联、保守调用预算已保存。同名工作区再次启动可以继续。

空输入取消当前输入步骤；不存在文件、非 UTF-8/空文件、EOF 和授权不可用给出正常提示。EOF/退出不自动完成发布或发出模型请求。

## 当前授权与持久化

每轮菜单重新加载可信本人 operator 登记，通过 T12 application 和公开 API 读取历史、事项、输入、发布及恢复结果。列举、打开引用、恢复和比较均重新检查权限；拒绝后只显示不可用，不显示缓存问题、缺口、标题或原文。

独立 `workbench.sqlite3` 仅保存会话 ID、record/issue/event/command/attempt 关联 ID、必要状态及调用预留；不保存问题、答案、缺口、正文、密钥或 URL。完整资料和历史仍由冻结的 `app.sqlite3` 及公开 API 管理；发布正文与模型证据只存 runtime/traces，不作为未授权展示缓存。

模型失败保留失败/不完整；中断窗口保存 unknown，不谎称零调用。即使新回答已经由冻结组件保存而工作台索引关联失败，已有 attempt ID 也会保留；重开后重新授权读取同一尝试，可补回索引关联，不会再请求模型。组件分别提交，不宣称全链路原子回滚或分布式 exactly-once。

## 真实模式：协调端执行

```powershell
python -B -X utf8 evaluation/app/workbench.py --workspace real-synthetic --adapter gateway --allow-real
# 等价启动器
.\start-byte.ps1 -Workspace real-synthetic -Adapter gateway -AllowReal
```

仅限已授权的合成资料外发，真实实测由协调端在固定提交后执行。没有 `--allow-real` 则拒绝，零网关构造/配置读取。仅浏览、取消、无资料、授权不可用也不会创建 GatewayAdapter 或读取 `.env`；第一次实际进入模型适配器时才创建。固定使用项目 `.env` 指定网关，gpt-6.1-sol/low，1024 输出上限、60 秒 timeout，无官方 URL/密钥/模型回退，无重定向、自动重试或额外总结调用。

每个进程共享同一延迟适配器；**同一工作区跨进程累计最多六个真实模式保守请求预留**。SQLite BEGIN IMMEDIATE 在构造网关及请求之前原子预留，构造失败、请求失败、中断均不退还，不通过重启清零。这里显示的是保守预留次数，不冒充网关实际计费或 token 用量。上限前拒绝不会再进入网络。密钥/URL 不进索引或终端错误输出；传输留痕使用冻结 T11 的脱敏记录。

## 可复现的真实 stdin 驱动

```powershell
python -B -X utf8 evaluation/app/demo_workbench.py --workspace T13-my-offline-demo
```

驱动不读 Gold、不用原固定冲突场景，独立自拟本人合成正向样本：初始文本明确“窗口分钟数”未确定；本人后来明确输入并独立发布“17分钟”，仅适用于本人的合成演示，绝不冒充组织批准。它通过同一个 workbench.py 的真实 stdin 开启三个独立进程：导入/原问/引用/建事项→退出；重开后输入/发布/恢复/对照/重放→退出；再次重开对照→退出。不手写任何 record/issue ID、JSON 或时间。

每步命令、退出码、stdin/stdout/stderr 位于该工作区 `processes.json` 和 `phase-*` 文件；`driver-summary.json` 保留状态、关联 ID、保守次数及限制。驱动 passed 只说明三进程运行、恢复完成和两次预留，不代表语义质量。`numeric_17_mention_only_not_semantic_acceptance` 只是是否出现“17”的粗提示；离线 stub 不输出业务结论，该字段应为 false，不伪造正确答案。

协调端真实驱动（Builder 不执行）：

```powershell
python -B -X utf8 evaluation/app/demo_workbench.py --workspace T13-my-real-demo --adapter gateway --allow-real
```

目标两次真实请求：原问和恢复；其余操作无额外模型调用，总上限仍为六。协调端应在真实输出中验看新答是否引用补充、给出“在本人合成场景内”的具体结论并保留组织批准边界，不能只用粗提示字段替代审阅。原 T12 冲突场景和证据保持不变。

## 验证与限制

```powershell
python -B -X utf8 -m unittest discover -s tests/workbench -p "test_*.py" -v
```

新增专项覆盖实际跨进程 stdin、无资料/无效文件/空输入/EOF、导入和发布取消、重开授权失效与来源撤权、索引无敏感片段、模型失败和关联失败保留、同尝试不自动重试，以及跨重启保守预算不清零。未实现生产登录、共享/委托、自动缺口检测、通知提醒或图形 UI。

本轮实际执行：工作台 9 项与冻结 203 项全部通过，共 212 项。逐目录使用相同 unittest discover 命令，仅替换目录为 resume、gateway、app、publication、confirmation、pending、relations、consumption、history、core、evaluation；完整命令、退出码和日志位于 `.coordination/runtime/T13-offline-verification/results.json` 及同目录日志。独立运行的三进程 stdin 演示位于 `.coordination/runtime/workbench/T13-offline-demo/`，三个退出码均为 0，恢复 completed、保守预留 2 次。启动器也已用输入 0 验证正常退出，预留 0 次。

开发首次专项发现关联故障向外抛出时，冻结 application 上下文的 writer 关闭路径不能完成，导致 Windows 临时数据库清理报文件占用。工作台现在在上下文内部处理本地操作异常，让既有上下文正常退出；未修改冻结组件或降低故障断言，关联失败保留与重开零调用回归均已通过。Builder 全程未读取真实 `.env` 或发起网络请求，真实效果和具体条件性结论仍待协调端实测审阅。
