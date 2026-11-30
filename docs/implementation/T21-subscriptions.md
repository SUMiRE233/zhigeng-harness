# T21：资料发布触发订阅检查与重答

维护记录：sumire 授权范围内的本地合成团队原型。复用 T20 的可信 `--team-session`、同一 workspace、SourceStore/HistoryStore、持久 999 上限和独立角色。个人旧接口不变；页面集成在 T22。

## 可调用接口

沿用现有同源 POST `/api/<action>`、JSON、跨站 token 与 Host/Origin 校验。

- `follow_ask`：question、project。用同一回答输出原文引用、冲突候选及 follow_candidate（scope、terms、gap）。自动建立 recent 订阅，默认 7 天，表示近期检查，不表示采用。团队普通 ask（question/project 简单请求）也走此路径；个人/显式旧模式保留兼容。
- `follow_set`：record_id、mode，可选 expires_at。mode 为 recent、gap、change、continuous。前三者默认从确认时起 7 天；可以显式给未来到期时间；continuous 到取消。gap 必须有模型提出的具体缺口。
- `follow_cancel`：subscription_id。只允许本人取消。
- `follow_list`：空对象。只返回本人当前可读订阅、原问题、最新结果、依据、时间及 unread。结果不是业务完成或采用；此轮不提供标记已读操作。
- `contribute`：publication_id、title、text、project、confirmed。独立普通成员一次明确提交，保留贡献身份并标为非授权决定；不要求进入原提问者事项或抄录其问题。相同 ID 同输入重放零调用，异主体现有 ID 不泄露。团队原 import 也接入此路径；显式 publication_id 用于客户端幂等。

负责人 verify_decide 的成功新来源发布也触发同一检查，不要求原提问者点击恢复。T20 旧恢复接口继续可用。

## 有限匹配与安全边界

只检查已有有效订阅；先过滤项目、模型提出的明确范围词、到期/取消、当前原历史和父依赖 ACL，再对内容做去空白/标点比较。仅排版差异不进模型；实质含义由单次语义判断决定，不用字节变化推断重大变化。

每次来源版本最多一次检查，先持久登记再调用；无自动重试。语义批次仅包含同一个委托 owner 的至多两个候选，不把多个用户私有回答混在一个请求中；随后最多两次重答，单发布合计最多 3 次调用。超出的候选 ID 持久记录为 deferred_subscription_ids，本轮不提供自动队列推进，不冒充已处理。批次 60 次仍由协调端账本控制。

订阅是显式的后台委托用途：服务仅为其真实 owner 调用既有公开 HistoryStore/QA API，不把贡献者替换成 owner 来展示历史，也不更改 owner 规则。贡献者获得发布回执和调用数量，不获得别人的问题、匹配理由或新答。原/最新回答、父依赖及新来源在处理与每次详情读取重新检查；撤权隐藏结果，停止后续调用。

普通贡献不构成负责人决定。原问题存在未决冲突时，没有 T20 当前独立授权决定，最多保存 pending_verification。重答仍有未决冲突、历史已处理缺少有效决定、未引用新来源、缺口仍存在、调用失败或结果未知时，不结束缺口订阅。gap 有效补齐后结束；持续关注保留。未来来源只记录 future，不提前重答；本轮没有未来生效定时任务。

## 实验与验证

`evaluation/app/experiment_team.py` 新增 run_gap_experiment(output, adapter)、run_change_experiment(output, adapter)。协调端可注入同一真实网关及共享账本包装器；输出必须在忽略的 runtime，不能覆盖旧证据。夹具为 evaluation/team/subscription-fixture.json，不引入 Gold、expected 或未来决定。

Builder 使用 FollowFakeAdapter 验证契约，实际业务语义仍须真实小样审阅。首轮离线输出在 `.coordination/runtime/T21-first-gap/`、`T21-first-change/`；分别 3、4 次假调用（后者包含无实质变化判断），全部负向检查通过。没有读取真实 .env 或调用真实模型。

专项命令：`python -B -X utf8 -m unittest discover -s tests/subscriptions -p "test_*.py" -v`。覆盖实际 HTTP Handler、独立贡献补齐、默认窗口、延长/持续、到期取消、重开幂等、无关范围、无变化、撤权、失败、未决冲突及发布调用上限。T20 与受影响旧套件另行回归。网页主动呈现和已读交互属于 T22，当前 API 不声称已交付完整推送体验。
