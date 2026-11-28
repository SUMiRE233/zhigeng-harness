# T06：显式关系登记与授权一跳展开

范围仅为 `relation_component_test`。RelationStore 复用冻结 SourceStore 的连接和公开 read_paragraph，只新增 relation_ 前缀表、索引与不可变触发器，不修改来源表或 T01—T05。关系是可信管理边界的显式合成断言，不读取 Gold，不从正文、发布时间、同文哈希或自称批准推断关系。

## 接口与输入

`RelationStore(source_store)` 要求共享连接空闲。由 SourceStore 负责 close；所有操作拒绝调用者已存在的事务，不借用旧授权快照。

`register_relation(record, current_read_scopes=..., now=...)` 接受以下精确字段，未知/缺失字段拒绝：

| 字段 | 语义 |
|---|---|
| relation_id | 不可变断言 ID，非空字符串 |
| from_ref / to_ref | 方向明确的旧依据与目标，均为精确来源/版本/段落引用 |
| evidence_refs | 非空引用列表，可含独立第三份来源；排序去重 |
| relation_type | 仅 supplements / replaces / conflicts |
| state | 仅 established / pending |
| scope | 精确包含 project、industries、regions、actions |
| valid_from / valid_to | 带时区业务区间；valid_to 可 null，否则严格大于起点 |
| recorded_at | 带时区登记时刻，不晚于 now、不早于全部引用的发布时间和接入时间 |
| required_scopes | 非空集合，必须包含 scope.project；读取时全部满足 |
| rationale | 非空显式理由；属于敏感关系内容 |

引用精确为 `{source_key:{namespace,upstream_source_id},version_id,paragraph_id}`。不允许未知引用字段，不靠正文哈希合并不同来源。scope.project 为非空精确标识，其他三项须为非空字符串集合或显式 null；null 只表示该维度不限，不能用缺失或空集合代替。

登记方身份/发布权属于上层受控管理边界。本方法的 read_scopes 只检验引用读取权限，不提供发布权认证。established 不表示程序批准业务结论；replaces 虽必须提供依据引用，组件不验证替代语义真假，正式业务确认不在本批范围。

## 原子登记与不可变约束

一个 BEGIN IMMEDIATE 事务检查关系自身全部 required_scopes、from/to 和所有 evidence_refs。任一引用不存在、版本/段落错配、尚不可见或无权限，返回统一 `{status:unavailable}`，不写入。recorded_at 不得回填到引用可获得时间之前；即使登记发生在较晚 now，也不能用早日期使未来知识提前可见。

同 ID 同规范化内容为 unchanged，同 ID 不同内容为 conflict；均不回显旧内容。在判断这两种结果前，也必须授权原关系及其所有敏感依赖，不能通过提供更宽松的新声明探测原关系。同 ID 初次保存为 stored。输入结构、非法时间或回填时间错误抛 ValueError；数据库错误明确抛出且回滚，不返回部分成功。

比较时集合排序去重，valid_from/valid_to/recorded_at 转换为相同 UTC 时刻进行哈希；保存首次原始时间表达。关系的 UPDATE/DELETE 被触发器禁止。本批没有修订、状态晋升、撤销或 supersede 接口；新 ID 是独立断言，不会替代或提升原记录，多个断言分别保留。演示的 pending 使用目标不同的独立合成场景，不冒充真实确认或用新 ID 更新原状态。

## 一跳展开

```python
result = relations.expand_one_hop(
    seed_ref,
    query_scope={"project":"A", "industry":"服饰", "region":"上海", "action":"申请"},
    target_time="2026-11-29T12:00:00+08:00",
    current_read_scopes=["A", "B"],
    now="2026-11-28T12:00:00+08:00",
)
```

query_scope 四个字段必须完整、非空，按精确标识匹配，不推理同义词、城市省份或行业层级。先用 now 授权种子，再只查询 from_ref 的来源身份、版本和段落全部相同的断言；不反向查找、不递归。A→B、B→C 时，A 仅展开第一条。来源正文更新不会将既有关系悄悄指向当前新版本。

种子不可读返回 `{status:unavailable}`。种子可读但没有可返回断言，一律 `{status:available,relations:[],checks:[]}`，不提供隐藏记录数或诊断。范围匹配后，关系自身权限、登记时间、两端和每份独立依据均须可读；缺任一项时整条关系及其存在信号都不输出。检查只调用公开来源读取方法，不复制来源 ACL SQL。

established 放在 relations，pending 仅放在 checks 并标 needs_confirmation=true。两者同样保护 ID、状态、范围、理由和时间。每项包含 relation 原记录、from/to 的原始绑定段落及完整 evidence；按 relation_id 稳定排序，每个断言仅一次。replaces/conflicts 保留原依据和理由，不删旧事实、不选赢家、不假装消解冲突。

## now 与 target_time

now 是本次可获得知识及当前授权检查的时钟，始终传入 SourceStore.read_paragraph。recorded_at 也必须不晚于 now。target_time 只用来标记显式业务区间，不能代替授权时钟，不能让未来来源提前出现，也不能用回顾过去恢复当前已撤销权限。

区间为 `[valid_from,valid_to)`：target_time 早于起点标 future，区间内为 within_interval，等于或晚于结束为 expired；无结束时间则起点后一直在区间内。时间等价的不同 UTC 偏移按实际时刻判断。这些标签只描述登记区间，不代表业务答案正确或规则已经执行。已知未来生效关系可以提前返回 future；已过期关系也可返回 expired 供追溯。

## 单次快照与边界

全部展开检查在同一 BEGIN 读事务内完成；一次调用内仅缓存精确引用的授权读取结果，下一次调用重新检查。结束释放事务，异常回滚并抛出，不能返回已构造的部分列表。WAL 测试在种子检查后用另一连接撤销第三依据：本次维持一致旧快照，下次采用新权限并隐藏关系。不承诺返回之后权限永久有效。

可信调用方负责 read_scopes、时间和显式依赖完整性；本组件不认证登记者，也不防恶意数据库管理员修改 schema。无自动关联发现、知识检索、关系修订生命周期、模型调用或业务裁决。C01 全链路与真实业务判断仍为 not_run。

## 离线复现

```powershell
python -B -X utf8 -m unittest discover -s tests/relations -p "test_*.py" -v
python -B -X utf8 -m unittest discover -s tests/consumption -p "test_*.py" -v
python -B -X utf8 -m unittest discover -s tests/history -p "test_*.py" -v
python -B -X utf8 -m unittest discover -s tests/core -p "test_*.py" -v
python -B -X utf8 -m unittest discover -s tests/evaluation -p "test_*.py" -v
python -B -X utf8 evaluation/relations/demo_relations.py --output .coordination/runtime/T06-demo
```

演示要求全新目录，重跑更换 T06-demo-2。数据库、完整段落与操作仅写入已忽略 runtime；不提交 SQLite、WAL/SHM、journal 或完整运行证据。演示保存、重开和重试显式关系，只给旧依据即可展开独立公告；展示 future、pending、范围外空结果、第三依据撤权隐藏。摘要计数与标签由实际结果计算，输入素材哈希前后核对。无需网络、密钥、第三方依赖或人工业务补充。

## 本次实际验证

请求 95c8a4131a2b4ad99653427d9916c581，基线 HEAD 为 4743013896324e6686ccf0a9dc2dad4330b02609。本批关系测试实际 17 项通过；冻结的 consumption 15 项、history 20 项、core 14 项、evaluation 46 项回归均通过。未自行提交、推送或派发。

测试分别覆盖原关系授权不可被新声明绕过、独立第三依据撤权、精确一跳/非递归、同文不同源、pending 范围限制、半开区间与等价时区、recorded_at 回填拒绝、来源更新后保留原版本及跨连接一致快照。数据库读取故障在第一条完整关系已构造后、读取第二条新依据时触发，整次仍抛错且释放事务，不返回部分成功。

实际演示在 `.coordination/runtime/T06-demo/` 完成 9 步记录：保存 2 个独立合成断言；相同状态重试 unchanged，改同 ID 内容为 conflict；重开后旧依据展开 1 条 established 与 1 条 pending，前者时间标签 future。范围外及第三依据撤权后均为空 relations/checks，无隐藏 ID 或计数。素材字节哈希前后相同。

可交付短摘要为 `evaluation/relations/T06-component-summary.json`。数据库和完整记录保持在忽略目录。结果只是 relation_component_test，仍待独立 Reviewer 验收；C01 全链路、自动关联发现及真实业务判断未运行。
