# T03：本地来源版本与发布组件

仅实现 `source_component_test`：sqlite3 本地来源持久化、事务发布、同源幂等和当前权限读取。独立于 T01/T02，无模型调用、Gold 读取、检索、关联发现、应用平台或登录系统。C01—C05 全链路仍为 not_run，尤其不将段落权限检查称为 C02 历史回答和恢复授权完成。

## 接口

`SourceStore(database_path)` 打开本地 SQLite 文件，支持 with 或 close()。目录须已存在；数据库和 journal/WAL/SHM 都是运行产物，不纳入提交。一个实例使用一个连接；跨线程请使用独立实例。可信发布调用方和本地数据库访问者均是管理边界，不将 connection 暴露给最终用户。

### publish_batch(items, before_activate=None)

items 为显式非空来源列表，不自动从 suite 或目录导入未来文件。每项字段：

| 参数 | 意义 |
|---|---|
| source_key.namespace / upstream_source_id | 联合来源身份；夹具使用 fixture-v0.3 / 原资料 ID |
| document | id、title、project、kind、published_at、effective_from、logical_source_id、paragraphs、content_sha256 |
| document.paragraphs | 不可变的 `{id,text}` 列表，指针唯一；正文哈希为段落 text 按 LF 连接后的 UTF-8 SHA-256 |
| read_scopes | 该来源可访问范围，空列表即不可读；与发布授权分开 |
| trusted_source | 受控 issuer_authenticated、publication_class、publisher_id、authorized_scope；可选 provenance、confirmation_status |
| ingested_at | 带时区接入事件时间，不得早于发布时间；用于事件顺序和首次版本可见性 |

document 使用字段白名单，生产模块不读取参考答案、expected 或其他 Gold 字段。调用方提供可信登记；正文“已批准”不产生授权。组件保存来源，不批准正文结论，不判定未来生效规则现在已经执行。所有时间参数必须包含时区；effective_from 可为 null，其他必需时间不可缺。

成功返回 `status=published`、本批 release_id、versions。versions 每项包含 source_key、不可变 version_id、该版本创建时 release_id 与 published/unchanged 状态。一个事务写入新版本、批次发布条目并切换活动映射，读者不能看到部分状态。

全批 unchanged 不创建新有效发布或版本，返回原 versions；若它们来自同一原发布，顶层 release_id 为原 ID，否则为 null、release_ids 列出各原发布。混合批次的顶层 release_id 是本次新发布，unchanged 版本仍保留自己原创建发布 ID。

同源同当前状态比较正文、业务元数据、读权限和全部受控可信登记；不把 ingested_at 等重试时间算作业务状态。权限集合和发布范围集合排序去重，不因顺序变化产生版本。首次版本 ingested_at 保持不变，较晚 unchanged 接入仅推进该来源事件水位，阻止随后旧事件覆盖当前状态。正文不变而权限或登记变化仍创建新版本，旧版本不覆盖、不删除。

较旧接入事件，或同一事件时刻却不同状态，返回 `status=conflict, reason=stale_or_ambiguous_event`，整批不发布。调用方应核查事件来源，不得通过伪造更新时刻强推旧状态。来源身份只用 namespace/upstream_source_id，正文哈希和 logical_source_id 都不是合并键。

输入错误抛 ValueError/必要字段缺失的 KeyError，开始事务前不发布。事务阶段故障返回 `status=failed,fault_id,error_type`，不伪造 release_id；先回滚，再独立保存一条 faults 记录。故障记录不保存异常正文等潜在敏感信息；本地磁盘不可写或数据库不可用到连故障记录也无法落盘时，底层错误会显式抛出，不能宣称故障已持久化。

before_activate 仅用于测试：所有新版本插入后、活动映射切换前调用；抛异常触发回滚。不要在回调中用同一连接自行修改事务；可用预先打开的另一实例观察旧完整状态。解除注入后重试，再次相同接入应 unchanged。版本表的 UPDATE/DELETE 还由 SQLite trigger 拒绝；后台可直接查询版本/故障表作受控审计，普通读取接口不提供这些记录。

### read_current(source_key, current_read_scopes=..., now=...)

成功返回 `status=available,version_id,release_id,document,read_scopes,trusted_source,ingested_at`。仅返回当前活动来源。不存在、无权限、尚不可见均返回同一个 `{status:unavailable}`，无标题、正文、可信登记或其他敏感详情。

### list_current(current_read_scopes=..., now=...)

有当前身份范围时返回 `status=available,sources=[...]`，列表仅含逐个授权且时间可见的来源；项目无权限时列表为空。缺少身份/空权限返回 unavailable。不提供任意旧 release 快照读取入口。

### read_paragraph(source_key, version_id, paragraph_id, current_read_scopes=..., now=...)

对同一来源同时读取当前活动映射与指定历史版本，使用单次 SQL 查询的同一读快照。必须同时通过两版的当前调用权限与时间检查。成功仅返回版本、原段落、正文哈希和原始 published_at/effective_from/ingested_at；不存在或不能读取一律 unavailable。

## 权限与时间语义

current_read_scopes 是可信调用边界提供的当前身份范围，不接受从用户自然语言自称推断。组件不做登录或身份认证。每个可读来源必须同时满足：project 位于调用方范围，并且来源 read_scopes 与调用方范围有交集。读历史版本还须满足历史版的同样条件。因此项目变更、ACL 缩小或调用者 A 权限撤销时，旧版本号不能恢复权限；需要同时拥有历史与当前项目/ACL 才能读两版。

trusted_source.authorized_scope 仅表示发布授权，不授予读取权限。拒绝读取时不返回管理员故障审计，B 项目独立读取不受 A 撤权影响。传入未知或空身份默认无内容；实现不提供 scope 通配符或管理员绕过。

published_at 与首次 ingested_at 均不晚于 now 才可见；未来 effective_from 的已接入公告可以读取，并原样显示生效时间，业务适用性留给后续处理。读取历史版本同时检查当前活动来源可见性；把测试时钟倒回过去不会重新启用已经撤销的 ACL，也不把当前活动状态替换为旧快照。历史原文、段落指针和哈希保持原样。

## 离线复现

在仓库根目录运行：

```powershell
python -B -X utf8 -m unittest discover -s tests/core -p "test_*.py" -v
python -B -X utf8 -m unittest discover -s tests/evaluation -p "test_*.py" -v
python -B -X utf8 evaluation/core/demo_sources.py --output .coordination/runtime/T03-demo
```

演示要求全新目录，重跑更换为 T03-demo-2。数据库与 operations.json/summary.json 保留在已忽略的 runtime 目录，不提交数据库。也支持验收请求中的 `--output evaluation/core/demo-T03`，但此时数据库仍是本地运行产物，必须排除提交。演示只读加载冻结素材中的显式选定来源，不加载 Gold；展示同文不同源、事务故障、另一连接观察、重试、元数据变化、撤权及旧事件拒绝。

适用边界是单机 SQLite 的串行写与读取快照；不提供分布式发布、变更关系、来源认证、模型判断或网络同步。调用者须控制数据库文件权限和测试时钟，受信任的数据库管理员仍可改变 schema；不可变版本不是抗恶意数据库管理员的安全保证。

## 本次实际验证记录

请求 770daad8858e43a3b1608a8efcfded81，基线 HEAD 为 1b5ad39f1552de76391aac8db42bd1b4b50512fd。组件测试实际 14 项通过，冻结的 T01/T02 评测回归实际 46 项通过。未自行提交或推送。

上述 runtime 演示实际执行 11 个记录步骤，数据库最终包含 5 个来源、7 个不可变版本、4 次有效发布、1 条故障记录。同文不同源版本独立，故障后成功重试，再次重试 unchanged，撤权后旧版本读取返回 unavailable。只读素材字节哈希前后相同。简短合成摘要保存于 `evaluation/core/T03-component-summary.json`；数据库和完整操作记录仅保留在 `.coordination/runtime/T03-demo/`。

这些结果是来源组件验证，未执行 C05 全链路、C02 历史回答/恢复链路，也不是独立 Reviewer 的最终验收。SQLite 数据库、WAL/SHM 和 journal 不纳入本批提交。
