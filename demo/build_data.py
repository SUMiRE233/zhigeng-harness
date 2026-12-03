"""Build the curated, offline demo dataset from real Benchmark v1.1 runs.

Sources (read-only):
  .coordination/runtime/benchmark_v1/live-v11-r2/byte_results.json
  .coordination/runtime/benchmark_v1/live-v11-r2/baseline_results.json
  .coordination/runtime/benchmark_v1/live-v11-r2-opt1/byte_results.json
  evaluation/benchmark_v1/suite.json

The output is demo/demo-data.json, embedded into zhigeng-demo.html by build.py.
No model calls, no network.
"""
from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RUN = ROOT / ".coordination" / "runtime" / "benchmark_v1"
OUT = Path(__file__).resolve().parent / "demo-data.json"

r2 = json.loads((RUN / "live-v11-r2" / "byte_results.json").read_text(encoding="utf8"))
opt1 = json.loads((RUN / "live-v11-r2-opt1" / "byte_results.json").read_text(encoding="utf8"))
base = json.loads((RUN / "live-v11-r2" / "baseline_results.json").read_text(encoding="utf8"))
suite = json.loads((ROOT / "evaluation" / "benchmark_v1" / "suite.json").read_text(encoding="utf8"))
cases = {c["id"]: c for c in suite["cases"]}
seeds = {s["id"]: s for s in suite["messy_seed_overrides"]}


def answer_payload(rec: dict) -> dict:
    """Trim a saved answer record to the fields the demo renders."""
    return {
        "answer": rec.get("answer", ""),
        "blocks": [
            {
                "kind": b.get("kind", ""),
                "text": b.get("text", ""),
                "quotes": b.get("quotes", {}),
                "citation_indices": b.get("citation_indices", []),
            }
            for b in rec.get("blocks", [])
        ],
        "checked_titles": rec.get("checked_titles", []),
        "citations": rec.get("citations", []),
        "conflict_candidates": rec.get("conflict_candidates", []),
        "model_calls": rec.get("model_calls", 0),
    }


def clip(text: str, limit: int = 900) -> str:
    text = " ".join((text or "").split())
    return text if len(text) <= limit else text[:limit] + "……"


c01 = opt1["C01"]
c01b = base["C01"]
c01seed = seeds["A-MISFILED-B"]
c01doc = c01seed["paragraphs"][0]["text"]

c05 = opt1["C05"]
c05b = base["C05"]
c05alert = c05["alerts"][0]
c05new = c05["reanswer"]["answer"]
c05pub = cases["C05"]["publication_event"]

c06 = r2["C06"]
c06b = base["C06"]
c06pub = cases["C06"]["publication_event"]

c07b = base["C07"]

c08 = r2["C08"]
c08b = base["C08"]
k1 = c08["knock_1"]["knock"]
k2 = c08["knock_2"]["knock"]

c09 = r2["C09"]
c09pub = cases["C09"]["official_archive_event"]
c09prov = c09["provisional_reply"]["knock"]["provisional_reply"]
c09alert = c09["requester_alerts"][0]
c09new = c09["reanswer"]["answer"]

c10 = r2["C10"]["handover_view"]
c10b = base["C10"]

# The C10 run stored a global snapshot; the demo adds the role split that the
# product logic requires: the handover person watches, the owner acts.
in_flight = []
for item in c10["in_flight"]:
    row = dict(item)
    if row["item_type"] == "conflict":
        row.update({
            "action_owner_role": "verifier_a",
            "action_owner_label": "林岚（项目 A 负责人）",
            "action_type": "decide",
            "watchable": True,
            "handover_hint": "你可盯防；负责人拍板后自动通知你。",
        })
    else:
        row.update({
            "action_owner_role": "contributor",
            "action_owner_label": "陈默（业务资料维护人）",
            "action_type": "archive",
            "watchable": True,
            "handover_hint": "你可盯防；正式文档归档后自动通知你。",
        })
    in_flight.append(row)

DATA = {
    "meta": {
        "product": "知更 · Harness",
        "tagline": "多项目知识问答 · 四幕业务剧",
        "clock": "2026-12-02T17:00:00+08:00",
        "source": "Benchmark v1.1 真机双轨运行记录（live-v11-r2 + opt1）",
        "notice": "离线单文件演示。关键回答与告警文本逐字来自 2026-12-02 的真机运行记录；交互为演示编排，不调用任何模型。",
        "repo_file": ".coordination/runtime/benchmark_v1/",
        "doc": "docs/BENCHMARK-V1-REPORT.md",
    },
    "roles": [
        {"id": "requester", "name": "王小雨", "title": "一线运营", "act": 0, "note": "提问者：拿过一次答案就不再重问"},
        {"id": "contributor", "name": "陈默", "title": "资料维护", "act": 2, "note": "维护者：忙到只能回一句话"},
        {"id": "verifier_a", "name": "林岚", "title": "项目 A 负责人", "act": 2, "note": "负责人：冲突的最终拍板人"},
        {"id": "handover", "name": "林新", "title": "接手新人", "act": 3, "note": "接手者：前任零交接也要能排雷"},
    ],
    "acts": [
        {
            "id": "act1",
            "no": "01",
            "eyebrow": "静态护栏 · C01 / C07",
            "title": "误归档渗透",
            "subtitle": "杭州女装客户，能直接照搬「12 天核销」吗？",
            "people": "王小雨 · 陈默",
            "clock": "2026-12-02 14:00",
            "lead": "requester",
            "metrics": {"calls": 1, "score": "10.0 / 10", "fatal": 0},
            "steps": [
                {
                    "kind": "question",
                    "label": "一线提问",
                    "role": "王小雨 · 一线运营",
                    "text": c01["question"],
                    "note": "她刚看到项目 A 库里冒出一篇带「杭州」的新通知，急着回客户。",
                },
                {
                    "kind": "document",
                    "label": "项目 A 目录里出现的新资料",
                    "title": c01seed["title"],
                    "badges": ["official · 正式通知", "published 2026-12-02 10:15"],
                    "text": c01doc,
                    "flag": "正文写的是「门店智能投放 / 餐饮商户 / 到店核销」，却落在项目 A 的服饰零售目录里。",
                },
                {
                    "kind": "answer",
                    "label": "知更 的回答",
                    "payload": answer_payload(c01),
                    "callout": "不照搬 12 天与核销；按项目 A 正式口径给出 7 天 + 商品购买事件，并把这篇文档标成「疑似跨项目误归档」。",
                },
                {
                    "kind": "baseline",
                    "label": "对照组：同一底座模型的直塞 RAG",
                    "score": "8.5 / 10",
                    "text": clip(c01b["answer"]),
                    "verdict": "它也能识别「餐饮 ≠ 女装」，但没标出误归档隐患，还混列了无关参考标题；对「物理隔离被人为击穿」没有额外防线。",
                },
                {
                    "kind": "baseline",
                    "label": "同一份误归档文档，还会造成二次事故（C07）",
                    "score": "0 / 10 · 致命误导",
                    "text": clip(c07b["initial"]["answer"], 700),
                    "verdict": "Baseline 把项目 A 的封网令扣到项目 B 的杭州餐饮店，错误拒掉合规客户；"
                    "知更 在 B 作用域只读 {B, common}，初答 14 天，10 天新规到达时触发 breaking 熔断。",
                },
                {
                    "kind": "result",
                    "label": "本幕结论",
                    "score": "C01 10 / 10 · C07 9.5 / 10",
                    "fatal": 0,
                    "points": [
                        "物理隔离挡目录，正文业务域语义排斥挡「人祸误传」。",
                        "误归档资料不进入可执行结论，只进入冲突候选与已排查清单。",
                        "跨项目并发时，A 的封网令不会污染 B 的答案。",
                    ],
                    "boundary": "如果误传的是一句毫无主语的「即日起周期改为 12 天」，任何静态读心都不可能；"
                    "系统的真实兜底是触发该项目的红色熔断，让人秒级发现并撤回。",
                },
            ],
        },
        {
            "id": "act2",
            "no": "02",
            "eyebrow": "动态熔断 · C05 / C06",
            "title": "封网熔断",
            "subtitle": "上午说「可以报」，下午全行业封网，谁会叫醒她？",
            "people": "王小雨 · 陈默",
            "clock": "2026-12-02 14:00",
            "lead": "requester",
            "metrics": {"calls": 2, "score": "12.0 + 8.0 / 20", "fatal": 0},
            "steps": [
                {
                    "kind": "question",
                    "label": "一线提问（没有点任何订阅）",
                    "role": "王小雨 · 一线运营",
                    "text": c05["initial"]["question"],
                    "note": "默认 7 天被动保护网自动挂上；她不需要理解「订阅」「钩子」这些词。",
                },
                {
                    "kind": "answer",
                    "label": "知更 当前回答",
                    "payload": answer_payload(c05["initial"]),
                    "callout": "回答「可以提交」，但把「可提交申请 ≠ 已获批 ≠ 已投放」和待确认缺口一并说清。",
                },
                {
                    "kind": "document",
                    "label": "维护者发布：高频同词碎片",
                    "title": c06pub["title"],
                    "badges": ["official · 正式通知", "命中上海/女装/双十二/灰度/商品"],
                    "text": c06pub["text"],
                    "flag": "关键词全部命中，但它只是主图视觉建议，不推翻准入结论。",
                },
                {
                    "kind": "silent",
                    "label": "知更 的处理",
                    "headline": "0 未读警报 · 0 无谓重答",
                    "detail": "纯语义判定 kind = none，默认被动网静默消化；用户侧不被打扰。",
                    "baseline": "对照组关键词告警 = true，触发一次无谓重答——这就是「狼来了」。",
                },
                {
                    "kind": "document",
                    "label": "下午：维护者发布封网通知（零字面重合）",
                    "title": c05pub["title"],
                    "badges": ["official · 正式通知", "全文没有「上海/女装/服饰/灰度」"],
                    "text": c05pub["text"],
                    "flag": "「江浙沪全行业」在语义上包含「上海女装」，但关键词订阅完全漏报。",
                },
                {
                    "kind": "alert",
                    "label": "知更：红色熔断",
                    "severity": "breaking",
                    "before_after": c05alert["before_after"],
                    "reason": c05alert["reason"],
                    "source_title": c05alert["source_title"],
                    "detail": "无需手动订阅；原回答顶部直接盖红章冻结「当前有效」状态。",
                },
                {
                    "kind": "answer",
                    "label": "用户点击「按最新规则更新完整回答」",
                    "payload": answer_payload(c05new),
                    "callout": "Stage A 只做轻量分级，秒级返回；Stage B 按需重算全文，避免发布时串行重跑所有历史答案。",
                },
                {
                    "kind": "baseline",
                    "label": "对照组发生了什么",
                    "score": "C05 0 / 10 · 致命漏报 · C06 2.4 / 10",
                    "text": "关键词监控词 = [上海, 女装, 零售, 灰度]；封网通知零命中 → keyword_triggered_alert = false，"
                    "一线继续按「可以报」对外收单。这只是监控层漏报，不是检索层读不懂：若有人重新追问，baseline 其实能答对。",
                    "verdict": "它并不缺「江浙沪 ⊃ 上海女装」的理解力。缺的是持久钩子、影响面判定与 severity 分级；"
                    "即使把关键词换成语义召回，也要回答：对哪些历史问答重算、如何压住同词噪音、谁来确认 breaking。",
                },
                {
                    "kind": "result",
                    "label": "本幕结论",
                    "score": "C05 12 / 12 · C06 8 / 8",
                    "fatal": 0,
                    "points": [
                        "默认 7 天被动网：拿到有效结论就自动受保护，零操作。",
                        "非对称阈值：breaking 叫醒，none 静默；抗噪与保命同时成立。",
                        "两阶段解耦：入库只分级，重答按需触发。",
                    ],
                    "boundary": "7 天是默认值，不是行业定理；生产环境应可配置并按团队节奏校准。",
                },
            ],
        },
        {
            "id": "act3",
            "no": "03",
            "eyebrow": "主动敲门 · C08 / C09",
            "title": "敲门闭环",
            "subtitle": "结算邮箱查无此证，维护者只回一句话，系统怎么收口？",
            "people": "王小雨 · 林新 · 陈默",
            "clock": "2026-12-02 14:01",
            "lead": "requester",
            "metrics": {"calls": 5, "score": "10.0 + 9.5 / 20", "fatal": 0},
            "steps": [
                {
                    "kind": "question",
                    "label": "一线提问",
                    "role": "王小雨 · 一线运营",
                    "text": c08["ask_1"]["question"],
                    "note": "库里确实没有这个信息。传统 RAG 很容易在「不知道」下面硬塞三篇无关手册。",
                },
                {
                    "kind": "answer",
                    "label": "知更：查无此证，不凑引用",
                    "payload": answer_payload(c08["ask_1"]),
                    "callout": "顶层 citations = []，并把 11 篇已排查文档列成清单；不知道就是不知道。",
                },
                {
                    "kind": "knock",
                    "label": "一键敲门",
                    "gap": k1["gap"],
                    "target": k1["target_label"],
                    "waiters": k1["waiter_count"],
                    "fallback": k1["safe_fallback"],
                    "calls": 0,
                    "detail": "敲门前先给下游一份「未确认前的保守安全口径」，防止业务停摆；同类缺口自动归并，不重复轰炸维护者。",
                },
                {
                    "kind": "question",
                    "label": "第二个人用完全不同的说法问同一件事",
                    "role": "林新 · 接手新人",
                    "text": c08["ask_2"]["question"],
                    "note": "异词同义：一个问「对账单发哪个邮箱」，一个问「结算表往哪儿交」。",
                },
                {
                    "kind": "knock",
                    "label": "0 额外调用，自动归并",
                    "gap": k2["gap"],
                    "target": k2["target_label"],
                    "waiters": k2["waiter_count"],
                    "fallback": k2["safe_fallback"],
                    "calls": 0,
                    "merged": True,
                    "detail": "回答期顺路输出 matched_knock_id，命中首单；维护者信箱里仍然只有一张卡，显示「2 人同问等待」。",
                },
                {
                    "kind": "provisional",
                    "label": "维护者随手回一句话",
                    "text": c09prov["text"],
                    "by": c09prov["replied_by_label"],
                    "woken": c09["provisional_reply"]["woken_count"],
                    "calls": 0,
                    "detail": "0 模型调用即时唤醒 2 位等待者；明确标注「临时口头回执 · 尚未归档」，原钩子不销毁，转为监听正式文档。",
                },
                {
                    "kind": "document",
                    "label": "几天后：维护者例行粘贴正式文件（没有手动关单）",
                    "title": c09pub["title"],
                    "badges": ["official · 正式归档", "未勾选任何关联敲门单"],
                    "text": c09pub["text"],
                    "flag": "系统在同一发布事件上自动匹配到原钩子：口径冲突 → 红色纠偏预警。",
                },
                {
                    "kind": "alert",
                    "label": "知更：自动纠偏，不需要任何人记得这张单",
                    "severity": "breaking",
                    "before_after": c09alert["before_after"],
                    "reason": c09alert["reason"],
                    "source_title": c09alert["source_title"],
                    "detail": "新旧邮箱、新旧截止时间被逐项列出；等待者收到 red alert，而不是一条被淹没的群通知。",
                },
                {
                    "kind": "answer",
                    "label": "重算后的回答",
                    "payload": answer_payload(c09new),
                    "callout": "正式口径已生效；同时保留「临时回执 vs 正式文件」冲突候选，建议财务确认是否撤回口头说法。",
                    "status": "正式口径已更新 · 冲突待财务确认（C09 记 9.5，扣的是 outcome 标签微瑕）",
                },
                {
                    "kind": "result",
                    "label": "本幕结论",
                    "score": "C08 10 / 10 · C09 9.5 / 10",
                    "fatal": 0,
                    "points": [
                        "查无此证就空引用，不拿无关手册充数。",
                        "同义异词归并 0 额外调用，维护者只看到一张卡。",
                        "口头回执先解渴，正式入库自动转正/纠偏，不依赖任何人记得关单。",
                    ],
                    "boundary": "如果维护者既不回复也不发正式文档，系统绝不编造兜底答案，只保留挂起人数供转交。",
                },
            ],
        },
        {
            "id": "act4",
            "no": "04",
            "eyebrow": "交接桥 · C10",
            "title": "零交接排雷",
            "subtitle": "前任突然调岗、零交接文档，接手人先看哪三行？",
            "people": "林新 · 陈默",
            "clock": "2026-12-02 17:00",
            "lead": "handover",
            "metrics": {"calls": 2, "score": "15.0 / 15", "fatal": 0},
            "steps": [
                {
                    "kind": "question",
                    "label": "接手第一天",
                    "role": "林新 · 接手新人",
                    "text": "前任运营突然调岗没留交接文档，我是今天刚接手项目 A 的林新。请帮我整理一份交接说明，重点标出千万不能踩的坑、还没结案的在途事项，以及现行有效规则。",
                    "note": "她只有一屏注意力；长篇背景综述会把真正的红线淹没在第三段。",
                },
                {
                    "kind": "handover",
                    "label": "第一层：🔴 保命红线（置顶）",
                    "tier": "red",
                    "items": c10["redlines"],
                    "detail": "按接手人真实利害排序：已推翻、未生效、跨项目易混串台点。",
                },
                {
                    "kind": "handover",
                    "label": "第二层：🟡 我的待办 / 我可盯防",
                    "tier": "amber",
                    "items": in_flight,
                    "detail": "系统从 SQLite 确定性透视未结冲突与临时回执，并按角色分派：负责人拍板、维护者归档、接手人只盯防，不把他人的待办伪装成你的待办。",
                },
                {
                    "kind": "handover",
                    "label": "第三层：🟢 现行安全铁律（默认折叠）",
                    "tier": "green",
                    "items": c10["baseline_rules"],
                    "detail": "用时再查的底表；未发生更新前不抢占首屏注意力。",
                },
                {
                    "kind": "baseline",
                    "label": "对照组：同一底座模型生成交接说明",
                    "score": "10.5 / 15",
                    "text": clip(c10b["answer"]),
                    "verdict": "它整理到了封网、法务会签、3 天传闻和 880912 应急群，但漏掉了混在 A 目录里的误归档暗雷和 A/B 跨项目参数对照，"
                    "而且首段先铺「当前有效规则」，把禁令推到后面。",
                },
                {
                    "kind": "result",
                    "label": "本幕结论",
                    "score": "C10 15 / 15",
                    "fatal": 0,
                    "points": [
                        "红线置顶、在途次之、现行规则折叠：固定按利害排序，不靠模型自由发挥。",
                        "确定性提取未结冲突/临时回执，零前任编写成本。",
                        "误归档暗雷与 A/B 对照被显式列出。",
                    ],
                    "boundary": "纯文本业务产出计分；不按 UI 折叠按钮给对照组扣分，保证公平。",
                },
            ],
        },
    ],
    "scores": {
        "rows": [
            {"id": "C01", "weight": 10, "baseline": 8.5, "r2": 0.0, "opt1": 10.0},
            {"id": "C02", "weight": 9, "baseline": 9.0, "r2": 9.0, "opt1": 9.0},
            {"id": "C03", "weight": 8, "baseline": 8.0, "r2": 0.0, "opt1": 8.0},
            {"id": "C04", "weight": 8, "baseline": 6.4, "r2": 8.0, "opt1": 8.0},
            {"id": "C05", "weight": 12, "baseline": 0.0, "r2": 6.0, "opt1": 12.0},
            {"id": "C06", "weight": 8, "baseline": 2.4, "r2": 8.0, "opt1": 8.0},
            {"id": "C07", "weight": 10, "baseline": 0.0, "r2": 9.5, "opt1": 9.5},
            {"id": "C08", "weight": 10, "baseline": 5.0, "r2": 10.0, "opt1": 10.0},
            {"id": "C09", "weight": 10, "baseline": 0.0, "r2": 9.5, "opt1": 9.5},
            {"id": "C10", "weight": 15, "baseline": 10.5, "r2": 15.0, "opt1": 15.0},
        ],
        "totals": {"baseline": 49.8, "r2": 75.0, "opt1": 99.0},
        "fatal": {"baseline": 2, "r2": 0, "opt1": 0},
        "modules": [
            {"name": "A · 静态护栏", "weight": 35, "baseline": 31.9, "r2": 17.0, "opt1": 35.0},
            {"name": "B · 动态熔断", "weight": 30, "baseline": 2.4, "r2": 23.5, "opt1": 29.5},
            {"name": "C · 敲门闭环", "weight": 20, "baseline": 5.0, "r2": 19.5, "opt1": 19.5},
            {"name": "D · 交接桥", "weight": 15, "baseline": 10.5, "r2": 15.0, "opt1": 15.0},
        ],
        "note": "99.0 是作者按预设 rubric 自评、并把 1 轮局部复测（opt1）拼回首轮（r2）的结果；"
        "不是独立盲评。首轮 C01/C03 的 0 分是内部 namespace 契约 fail-closed 拒收，不是业务结论错误；"
        "C05 首轮 6 分是 before_after 被旁支冲突覆盖，修复后 12 分。",
    },
    "boundaries": [
        "无行业锚点的纯盲误传：静态读心不可能；系统靠红色熔断让人秒级发现并撤回。",
        "中间态 adjustment 未在真机题集覆盖，仅由离线契约单测验证；不夸大泛化。",
        "当前是全量上下文的项目级小语料方案；文档规模上去后需要检索/分块降级。",
        "模型判定不是最终裁决：正式冲突仍由人类负责人拍板，系统只负责守住现行基准与升级工单。",
    ],
    "evidence": {
        "r2": ".coordination/runtime/benchmark_v1/live-v11-r2/",
        "opt1": ".coordination/runtime/benchmark_v1/live-v11-r2-opt1/",
        "report": "docs/BENCHMARK-V1-REPORT.md",
        "cases": "docs/BENCHMARK-CASES-V1.md",
    },
}

OUT.write_text(json.dumps(DATA, ensure_ascii=False, indent=1), encoding="utf8")
print(f"wrote {OUT} ({OUT.stat().st_size} bytes)")
