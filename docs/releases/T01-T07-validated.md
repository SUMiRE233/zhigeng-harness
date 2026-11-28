# T01—T07 已验收组件版本

核对日期：2026-11-28。记录人：sumire。

这是 T08 开始前的本地交付快照。设计基线仍为已批准的 v0.3；下表的 PASS 只覆盖对应离线组件，不代表整个应用或业务模型通过。

|组件|已验收提交|使用说明|Reviewer 请求|
|---|---|---|---|
|T01 离线 B0/B1 执行器|41114201fabf62a3cb0424085125653088d8a932|[接口与命令](../implementation/T01-offline-runner.md)|055f0cddba214cc3822c1b6a6c3d6371|
|T02 人工审阅与汇总|7fd11a19d8ea7786399e9a837e98a2c541d4a0c6|[接口与命令](../implementation/T02-human-review.md)|33ad465918bf433eb254316ec5b2e140|
|T03 来源版本、发布与读取|7127eba81aa4a1d8beb0ecd270ae3e2f6357593a|[接口与命令](../implementation/T03-source-store.md)|b4535a03c69e4e7585503ca16283b581|
|T04 历史问答权限与上下文|3a135a2ab342e022ef67886bdd3da12f023f3cbd|[接口与命令](../implementation/T04-history-permissions.md)|82f3d451f0804712af00487e2e5729cb|
|T05 离线消费前复查|3567c1bfd66dcdec3e4f011ceb1a982b3fcf2342|[接口与命令](../implementation/T05-local-consumption.md)|b4ed5877306c415581d4c1ced6c6a732|
|T06 来源关系一跳展开|2ceb0804b1b18f543966263e2803b068a68f18e9|[接口与命令](../implementation/T06-source-relations.md)|4e1ad2c6d21a4243b9dd9b47665b20b5|
|T07 待确认事项保存与查看|99b057ca3376c7ad233d8abbca77f6ceee3f92a7|[接口与命令](../implementation/T07-pending-issues.md)|2e981fc40da24da9a2480eef646d57f4|

表格逐项核对了实际 `accepted.json` 的 Reviewer PASS 和绑定提交。完整请求、原回复、接收记录位于本地忽略目录 `.coordination/runtime/<Reviewer请求>/`；这些运行证据不随 Git 分发。代码、测试及接口文档均已纳入对应提交。T02、T04 的修复前提交保留历史，不与表中通过版本混用。

T07 最终固定提交独立验证：`tests/pending` 12 项、`tests/relations` 17 项、`tests/consumption` 15 项、`tests/history` 20 项、`tests/core` 14 项、`tests/evaluation` 46 项，共 124 项通过。执行形式：

```powershell
python -B -X utf8 -m unittest discover -s tests/pending -p "test_*.py" -v
```

对其余五个测试目录使用同样命令逐一执行。演示命令和新输出目录要求见各组件说明；数据库与完整合成问答只放忽略的运行目录。测试由协调端在固定 worktree 的无网络 MXC 环境执行，Reviewer 独立检查实现、断言和原始记录。

截至此快照，确认输入接收、确认人授权验证、补充来源发布与原问题恢复尚未形成完整闭环。T05 仅使用本地假消费者；T06 关系为可信调用边界明确声明；T07 无人回复时保持 pending。真实模型、自动关系发现及 C01/C02/C03 端到端业务验收尚未完成。
