# T17 按结论展示引用

仅实施第二组引用对应与层次；T18、压缩、记忆、自动检索/关联发现均未开始。真实模型请求0，未读取真实 `.env`，未修改六次额度、旧记录或 Gold/fixtures。

## 使用方式与兼容

新 HTML 默认勾选“按结论展示引用”。用户可取消，独立新问题即使用旧全局引用方式。请求是否带新模式只取 checkbox 的实际 `checked === true`，**不根据元素存在与否启用**；旧缓存页面没有控件、旧 DOM 夹具虽读到新 ID 但 checked 未定义时，仍发旧字段合同。旧 ask/estimate/HTTP 默认不改变。

继续已按结论绑定的所选记录时，服务器继承原模式及原历史条件；恢复原问题同样继承其 mode、conversation_record_ids、session 和父依赖。取消勾选不会把已选记录的历史绑定猜成另一种模式；需要旧模式独立回答时明确发新问题。

## 结构与校验

新模式显式请求字段为 `answer_mode: "linked"`，ask/estimate 均采用严格字段白名单。估算与实际组装都用相同的 linked prompt，仍计入完整字符阈值；不因新输出模式跳过 T16 估算、授权或预留限制。模式变化也使未完成估算失效。

模型新输出合同：

```json
{
  "blocks": [
    {"kind": "conclusion", "text": "关键结论原文", "citation_indices": [1, 2]},
    {"kind": "condition", "text": "适用条件原文", "citation_indices": [1]}
  ],
  "citations": [
    {"source_key": {"namespace": "...", "upstream_source_id": "..."}, "version_id": "...", "paragraph_id": "..."},
    {"source_key": {"namespace": "...", "upstream_source_id": "..."}, "version_id": "...", "paragraph_id": "..."}
  ]
}
```

正文只在 blocks 输出一次，不要求再输出重复 answer，以控制1024输出预算的重复负担。kind 限 conclusion/condition/gap；每块非空 text 和非空、从1开始的整数序号，bool/越界/空序号/未知字段均失败。引用必须精确属于当次当前授权依据；一块可多引用、多个块可引用同一项。全局重复引用位置原样保留，绝不静默去重导致序号漂移。

保存时兼容性 answer 由块原文按两个换行连接，同时保存明确 mode 和 blocks；这是派生全局正文，不是让模型重复生成。read_history 兼容旧 envelope，新记录严格复核结构和正文一致；损坏时 unavailable，不修复、不猜映射。旧 answer/引用和请求不迁移，旧记录如实显示“仅保留全局引用，未推断结论与引用对应”。

结构验证证明绑定有效且引用受权，不证明结论与原文在语义上充分相符。新的模型提示只 fake/stub 验证，实际输出长度、措辞与证据支持程度仍需后续明确授权的人工观察；本批不消费真实额度。

## 页面联动与文本安全

分块显示关键结论、适用条件、待确认边界，正文仅绘制一次。每块就近显示 [n] 引用按钮，精确请求 citations[n-1]，不按段落顺序或文字相似度推断。点击后高亮所选块，原文区说明正在核对哪条结论和编号，显示当前来源标题/个人身份、原版本/段落/时间和原文，并滚入视口。

关闭原文、切换记录/事项/模式、刷新或撤权时清理选中关系和旧原文。引用请求采用局部版本检查；若关闭/切换发生于读取期间，迟到的旧原文不会重画回来。拒绝后仅可显示安全的不可读提示。所有块、标题、引用和不可信文本仍用 textContent，不解释原始 HTML；正文中的加粗标记等可原样显示，不引入 Markdown 平台。

## 验证与边界

```powershell
python -B -X utf8 -m unittest discover -s tests/usability -p "test_*.py" -v
node tests/usability/frontend_linked.cjs
node --check src/byte_app/static/app.js
```

本轮新增5项后端/内存HTTP测试和1项生产JS测试；usability 总14项全部通过。后端覆盖多结论多来源、重复引用位置、越界/bool/损坏结构/非授权引用拒绝、旧记录不改写、估算与新prompt字符数一致、新问→追问→本人补充恢复保留模式/条件/父依赖。内存HTTP用真实 Handler，不创建 socket。

实际 app.js 的六个场景覆盖：新DOM存在不自动启用、勾选后 ask/estimate 同模式、编号与多引用/重复引用定位、HTML文字安全和关闭、迟到引用在切换后丢弃、撤权清理。旧刷新JS五场景及项目JS两场景也通过，T16估算延迟回归保持。

显式禁止 socket 的完整可离线运行共234项通过（旧可离线220项 + 当前usability14项）；旧231中的11项真实回环测试仍留协调端受控复验，不将未跑项写通过。证据在 `.coordination/runtime/T17-offline-verification/`；最终相关重跑日志与实际JS在同目录 final-* 及 `.coordination/runtime/T17-frontend/linked-citations.log`。旧测试文件未改。

首次新JS测试错误地要求“不可读提示也必须为空”，已改为验证所有旧回答、原文和选中绑定均清除，允许固定安全提示；没有放宽任何授权或原文泄漏断言。协调端可在固定提交后实际浏览器验看版式与操作，本批没有常驻服务或真实网关实测。
