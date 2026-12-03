from copy import deepcopy
import json
from pathlib import Path
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))

from byte_app.web import WebApp
from byte_app.workbench import now, source_item
from byte_core.sources import SourceStore, encoded
from byte_eval.runner import AdapterInfo, Response


class FoundationFakeAdapter:
    """Deterministic fake adapter supporting linked blocks, E1-E5 grading, and handover."""
    info = AdapterInfo(model="foundation-contract-stub", adapter="local-foundation-stub")

    def __init__(self):
        self.calls = []
        self.next_match_override = None

    def generate(self, messages):
        self.calls.append(json.loads(json.dumps(messages)))
        system = messages[0]["content"]
        if '"matched_knock_id"' in system and '"blocks"' not in system:
            ctx = json.loads(messages[1]["content"])
            open_list = ctx.get("open_knocks") or []
            new_gap = ctx.get("new_gap", "")
            hit = next((k["knock_id"] for k in open_list if ("对账" in new_gap and "对账" in k["gap"]) or ("邮箱" in new_gap and "邮箱" in k["gap"])), "")
            return Response(encoded({"matched_knock_id": hit}))
        if '"matches"' in system:
            context = json.loads(messages[1]["content"])
            new_text = "\n".join(p["text"] for p in context["new_source"]["document"]["paragraphs"])
            matches = []
            for cand in context["candidates"]:
                if self.next_match_override:
                    item = deepcopy(self.next_match_override(cand, new_text))
                elif "无实质变化" in new_text:
                    item = {"subscription_id": cand["subscription_id"], "kind": "none", "severity": "none", "before_after": "", "reason": "仅措辞排版调整", "citation_indices": []}
                elif "边缘背景补充" in new_text:
                    item = {"subscription_id": cand["subscription_id"], "kind": "changed", "severity": "supplement", "before_after": "新增背景说明，原结论不变", "reason": "仅背景补充", "citation_indices": [1]}
                elif cand.get("provisional_reply") and "周四18:00" in new_text:
                    item = {
                        "subscription_id": cand["subscription_id"],
                        "kind": "changed",
                        "severity": "breaking",
                        "before_after": f"推翻临时回执：{cand['provisional_reply']} → 正式通知改为周四18:00截止",
                        "reason": "正式文件修正了此前口头临时截止时间",
                        "citation_indices": [1],
                    }
                elif cand.get("provisional_reply"):
                    item = {
                        "subscription_id": cand["subscription_id"],
                        "kind": "confirmed_official",
                        "severity": "supplement",
                        "before_after": "正式文件已确认归档此前临时口头回执",
                        "reason": "正式文件与临时回执口径一致",
                        "citation_indices": [1],
                    }
                elif cand["focus"].get("gap") and "邮箱" in cand["focus"]["gap"] and "@" not in new_text:
                    item = {"subscription_id": cand["subscription_id"], "kind": "none", "severity": "none", "before_after": "", "reason": "新资料未涉及接收邮箱缺口", "citation_indices": []}
                elif "暂停" in new_text or "停收" in new_text:
                    item = {
                        "subscription_id": cand["subscription_id"],
                        "kind": "changed",
                        "severity": "breaking",
                        "before_after": "原结论：可提交灰度申请 → 新规：即日起暂停新客准入",
                        "reason": "新入库规则直接推翻原准入前提",
                        "citation_indices": [1],
                    }
                elif cand["focus"].get("gap"):
                    item = {
                        "subscription_id": cand["subscription_id"],
                        "kind": "filled",
                        "severity": "supplement",
                        "before_after": f"缺口已补齐：{new_text[:40]}",
                        "reason": "新资料提供了缺失事实",
                        "citation_indices": [1],
                    }
                else:
                    item = {
                        "subscription_id": cand["subscription_id"],
                        "kind": "changed",
                        "severity": "adjustment",
                        "before_after": f"条件更新：{new_text[:40]}",
                        "reason": "适用条件发生调整",
                        "citation_indices": [1],
                    }
                matches.append(item)
            return Response(encoded({"matches": matches}))

        context = json.loads(messages[1]["content"])
        docs = context["documents"]
        refs = [{"source_key": d["source_key"], "version_id": d["version_id"], "paragraph_id": p["id"]} for d in docs for p in d["document"]["paragraphs"]]
        question = messages[-1]["content"]
        all_text = "\n".join(p["text"] for d in docs for p in d["document"]["paragraphs"])

        if "follow_candidate" in system:
            has_gap = ("邮箱" in question and "sh-pilot@example.com" not in all_text) or ("截止" in question and "周五" not in all_text and "周四" not in all_text)
            gap = "尚缺上海服饰补充材料接收邮箱与截止口径" if has_gap else ""
            mail_indices = [
                idx + 1 for idx, r in enumerate(refs)
                if any(d["source_key"] == r["source_key"] and "sh-pilot@example.com" in "\n".join(p["text"] for p in d["document"]["paragraphs"]) for d in docs)
            ]
            cite_targets = mail_indices or [len(refs)]
            para_texts = [p["text"] for d in docs for p in d["document"]["paragraphs"]]
            quotes = {str(i): para_texts[i - 1][:24] for i in cite_targets if 1 <= i <= len(para_texts)}
            blocks = [
                {"kind": "conclusion", "text": f"针对「{question}」的当前核实结论。", "citation_indices": cite_targets, "quotes": quotes},
            ]
            if gap:
                blocks.append({"kind": "gap", "text": f"待确认缺口：{gap}；确认前请勿对外承诺具体邮箱。", "citation_indices": [], "quotes": {}})
            follow = {
                "scope": "retail-applications",
                "terms": ["上海", "女装"] if "女装" in question else ["上海", "服饰"],
                "gap": gap,
                "safe_fallback": "在正式确认前，仅告知客户按标准申请单留资待通知。" if gap else "",
            }
            if gap and context.get("open_knocks"):
                for ok in context["open_knocks"]:
                    if ("邮箱" in gap and "邮箱" in ok["gap"]) or ("对账" in gap and "对账" in ok["gap"]):
                        follow["matched_knock_id"] = ok["knock_id"]
                        break
            if "follow_target" in context:
                follow["original_gap"] = {
                    "target_gap": context["follow_target"]["gap"],
                    "status": "remaining" if gap else "filled",
                    "citation_indices": cite_targets if not gap else [],
                }
            return Response(encoded({"blocks": blocks, "citations": refs, "conflict_candidates": [], "follow_candidate": follow}))

        if "conflict_candidates" in system:
            decided = any(d["document"]["kind"] == "verification_decision" for d in docs)
            conflicts = (
                [{"summary": "历史暂停与受理矛盾已由核验决议裁决", "scope": "retail-applications", "citation_indices": [1, 2], "status": "resolved_historical", "resolution_citation_indices": [len(refs)]}]
                if decided and len(refs) >= 3
                else [{"summary": "暂停通知与受理通知在同范围冲突", "scope": "retail-applications", "citation_indices": [1, 2], "status": "unresolved", "resolution_citation_indices": []}]
                if len(refs) >= 2
                else []
            )
            blocks = [{"kind": "conclusion", "text": "核验模式分块回答结论", "citation_indices": list(range(1, len(refs) + 1))}]
            return Response(encoded({"blocks": blocks, "citations": refs, "conflict_candidates": conflicts}))

        return Response(encoded({"answer": "基础回答", "citations": [refs[0]]}))


class FoundationTests(unittest.TestCase):
    def setUp(self):
        root = ROOT / ".coordination/runtime"
        root.mkdir(parents=True, exist_ok=True)
        self.temp = tempfile.TemporaryDirectory(dir=root)
        self.path = Path(self.temp.name)
        self.adapter = FoundationFakeAdapter()
        self.demo = WebApp(self.path, factory=lambda: self.adapter, allow_role_switch=True)
        self.demo.handle("seed_demo", {})

    def tearDown(self):
        self.demo.index.db.close()
        self.temp.cleanup()

    def as_role(self, role):
        switched = self.demo.handle("switch_role", {"role": role})
        self.assertEqual(switched["team_session"], role)
        return switched

    def test_role_switch_blocked_when_fixed_session(self):
        fixed = WebApp(self.path, factory=lambda: self.adapter, team_session="contributor", allow_role_switch=False)
        try:
            denied = fixed.handle("switch_role", {"role": "verifier_a"})
            self.assertEqual(denied["status"], "unavailable")
            self.assertEqual(fixed.team_session, "contributor")
        finally:
            fixed.index.db.close()

    def test_e1_knock_aggregation_provisional_reply_and_official_correction(self):
        # 1. Requester asks about missing gap -> linked blocks returned!
        self.as_role("requester")
        q1 = self.demo.handle("follow_ask", {"question": "上海服饰试点补充资料接收邮箱与截止时间是什么？", "project": "A"})
        self.assertEqual(q1["status"], "saved")
        self.assertTrue(len(q1["blocks"]) >= 2)
        knock1 = self.demo.handle("knock_create", {"record_id": q1["record_id"]})
        self.assertEqual(knock1["status"], "knock_sent")
        kid = knock1["knock"]["knock_id"]
        self.assertEqual(knock1["knock"]["waiter_count"], 1)

        # 2. Handover/second operator asks same gap -> deduplicated into same knock (+1 waiter, no duplicate spam!)
        self.as_role("handover")
        q2 = self.demo.handle("follow_ask", {"question": "请问上海服饰试点邮箱和截止日？", "project": "A"})
        knock2 = self.demo.handle("knock_create", {"record_id": q2["record_id"]})
        self.assertEqual(knock2["status"], "merged_existing_knock")
        self.assertEqual(knock2["knock"]["knock_id"], kid)
        self.assertEqual(knock2["knock"]["waiter_count"], 2)

        # 3. Contributor checks knock inbox -> replies 1 quick sentence (0 model calls!)
        self.as_role("contributor")
        inbox = self.demo.handle("knock_list", {"project": "A"})
        self.assertEqual(inbox["inbox_count"], 1)
        calls_before = len(self.adapter.calls)
        replied = self.demo.handle("knock_reply", {"knock_id": kid, "reply_text": "先发 sh-pilot@example.com，暂按周五截止"})
        self.assertEqual(replied["status"], "provisional_replied")
        self.assertEqual(replied["woken_count"], 2)
        self.assertEqual(len(self.adapter.calls), calls_before)

        # Both waiters receive provisional relief while hooks remain active awaiting official archive
        self.as_role("requester")
        state_prov = self.demo.handle("follow_list", {})
        self.assertTrue(state_prov["subscriptions"][0]["awaiting_official"])
        self.assertTrue(state_prov["results"][0]["provisional"])

        # 4. Official document arrives contradicting Friday -> Thursday 18:00! Triggers 🛑 BREAKING circuit breaker!
        self.as_role("contributor")
        pub = self.demo.handle("contribute", {
            "publication_id": "official-v2",
            "title": "上海服饰补充材料正式通知",
            "text": "补充材料统一发送至 sh-pilot@example.com，正式截止时间为周四18:00（逾期不受理）。",
            "project": "A",
            "confirmed": True,
        })
        self.assertEqual(pub["status"], "published")
        # 2 owners (requester + handover) -> 1 batch match call per owner, 0 blocking re-answers!
        self.assertEqual(pub["model_calls"], 2)

        self.as_role("requester")
        state_after = self.demo.handle("follow_list", {})
        latest = state_after["results"][0]
        self.assertEqual(latest["severity"], "breaking")
        self.assertTrue(latest["circuit_broken"])
        self.assertIn(q1["record_id"], state_after["circuit_broken_record_ids"])
        self.assertEqual( state_after["knocks"][0]["status"], "corrected_by_official")

        # 5. Stage B on-demand reanswer clears circuit_broken on the alert and produces linked blocks comparison!
        reanswered = self.demo.handle("follow_reanswer", {"result_id": latest["result_id"]})
        self.assertEqual(reanswered["status"], "new_answer_saved")
        self.assertTrue(reanswered["answer"]["blocks"])
        # Replay is idempotent (0 model calls)
        replay = self.demo.handle("follow_reanswer", {"result_id": latest["result_id"]})
        self.assertEqual(replay["model_calls"], 0)

    def test_e2_e3_e4_synonym_recall_common_scope_and_asymmetric_passive_net(self):
        self.as_role("requester")
        # Ask with terms ["上海", "女装"] -> default passive 'recent' 7-day safety net
        asked = self.demo.handle("follow_ask", {"question": "上海女装还能报灰度试点吗？", "project": "A"})
        self.assertEqual(asked["subscription"]["mode"], "recent")

        # E3: Minor background supplement does NOT spam passive 'recent' safety net!
        self.as_role("contributor")
        self.demo.handle("contribute", {"publication_id": "minor-bg", "title": "背景补充", "text": "边缘背景补充说明", "project": "A", "confirmed": True})
        self.as_role("requester")
        self.assertEqual(self.demo.handle("follow_list", {})["results"], [])

        # E2: Synonym breaking notice ("华东区全品类停收" - zero literal overlap with "上海"/"女装"!) STILL wakes passive safety net!
        self.as_role("contributor")
        self.demo.handle("contribute", {"publication_id": "east-china-stop", "title": "华东准入紧急通知", "text": "即日起华东区全品类停收新增试点申请。", "project": "A", "confirmed": True})
        self.as_role("requester")
        alerts = self.demo.handle("follow_list", {})["results"]
        self.assertEqual(len(alerts), 1)
        self.assertEqual(alerts[0]["severity"], "breaking")

        # E2: Common manual update propagates to Project B hooks!
        b_ask = self.demo.handle("follow_ask", {"question": "杭州餐饮门店试点开通顺序是什么？", "project": "B"})
        self.demo.handle("follow_set", {"record_id": b_ask["record_id"], "mode": "continuous"})
        self.as_role("contributor")
        common_pub = self.demo.handle("contribute", {"publication_id": "common-v2", "title": "通用手册更新", "text": "开通顺序新增法务合规复核环节。", "project": "common", "confirmed": True})
        self.assertEqual(common_pub["status"], "published")
        self.as_role("requester")
        b_results = [r for r in self.demo.handle("follow_list", {})["results"] if r["original_record_id"] == b_ask["record_id"]]
        self.assertEqual(len(b_results), 1)

    def test_e5_readable_decision_and_redline_first_handover_bridge(self):
        # Create a conflict in Project A and resolve it via verifier_a
        self.as_role("contributor")
        self.demo.handle("contribute", {"publication_id": "conflict-doc", "title": "项目A渠道恢复通知", "text": "上海服饰今日起恢复受理新增申请。", "project": "A", "confirmed": True})
        self.as_role("requester")
        v_ask = self.demo.handle("verify_ask", {"question": "上海服饰现在能申请吗？", "project": "A"})
        started = self.demo.handle("verify_start", {"record_id": v_ask["record_id"], "candidate_index": 0})
        tid = started["task_id"]

        # Also leave an open knock in Project A for handover testing
        gap_ask = self.demo.handle("follow_ask", {"question": "上海服饰试点补充资料接收邮箱是什么？", "project": "A"})
        knock = self.demo.handle("knock_create", {"record_id": gap_ask["record_id"]})
        kid = knock["knock"]["knock_id"]

        # Verifier A decides conflict -> E5 verifies readable Chinese rule text (not raw JSON!)
        self.as_role("verifier_a")
        tasks = self.demo.handle("verify_tasks", {})["tasks"]
        ev_count = len(tasks[0]["evidence"])
        decided = self.demo.handle("verify_decide", {
            "decision": {
                "decision_id": "dec-handover-1",
                "task_id": tid,
                "scope": "retail-applications",
                "conclusion": "上海服饰新增申请暂停，已获批客户维持投放。",
                "reason": "渠道通知未经产能评估，以风控暂停为准。",
                "dispositions": [
                    {"evidence_index": i + 1, "status": "current" if i == 0 else "superseded", "applicability": "上海服饰新增准入"}
                    for i in range(ev_count)
                ],
                "effective_from": "2026-11-30T00:00:00+08:00",
                "effective_to": None,
            }
        })
        self.assertEqual(decided["status"], "decision_published")
        with SourceStore(self.path / "app.sqlite3") as s:
            src = s.read_current(decided["receipt"]["source_key"], current_read_scopes=["A"], now=now())
            para_text = src["document"]["paragraphs"][0]["text"]
            self.assertIn("【项目 A 核验裁决】", para_text)
            self.assertNotIn('"type":"authorized_project_verification_decision"', para_text)

        # Handover user opens Handover Bridge on Project A:
        # Must see Layer 1 redlines (superseded + unapproved meeting + cross-project B trap),
        # Layer 2 in-flight open knock, Layer 3 baseline rules, and hit fingerprint cache on 2nd view!
        self.as_role("handover")
        hv1 = self.demo.handle("handover_view", {"project": "A"})
        self.assertEqual(hv1["status"], "available")
        categories = {r["category"] for r in hv1["redlines"]}
        self.assertIn("superseded", categories)
        self.assertIn("unapproved_or_future", categories)
        self.assertIn("cross_project_trap", categories)
        self.assertTrue(any(item["item_id"] == kid for item in hv1["in_flight"]))
        self.assertTrue(len(hv1["baseline_rules"]) >= 1)
        # Handover person is not the action owner of the conflict / provisional / knock;
        # every in-flight item must be watch-only for them, with a structured owner label.
        self.assertTrue(all(item.get("watchable") is True for item in hv1["in_flight"]))
        self.assertTrue(all(item.get("my_action") is False for item in hv1["in_flight"]))
        self.assertTrue(all(item.get("action_owner_label") for item in hv1["in_flight"]))
        self.assertTrue(all(item.get("action_type") in {"decide", "archive", "reply"} for item in hv1["in_flight"]))
        self.as_role("contributor")
        hv_contrib = self.demo.handle("handover_view", {"project": "A"})
        self.assertTrue(any(item.get("my_action") is True and item["item_type"] == "knock" for item in hv_contrib["in_flight"]))
        self.as_role("handover")

        hv2 = self.demo.handle("handover_view", {"project": "A"})
        self.assertTrue(hv2["cached"])

        # Handover user 1-click adopts predecessor's open knock -> receives official archive alert when resolved!
        adopted = self.demo.handle("handover_adopt", {"item_type": "knock", "item_id": kid})
        self.assertEqual(adopted["status"], "adopted")
        self.as_role("contributor")
        self.demo.handle("contribute", {"publication_id": "fill-for-handover", "title": "接收邮箱公告", "text": "接收邮箱正式定为 sh-pilot@example.com。", "project": "A", "confirmed": True})
        self.as_role("handover")
        handover_alerts = self.demo.handle("follow_list", {})["results"]
        self.assertTrue(len(handover_alerts) >= 1)
        self.assertEqual(handover_alerts[0]["kind"], "filled")

    def test_role_provenance_and_empty_citation_gap_with_quotes(self):
        # 1. Requester ask returns quotes on cited blocks and empty citation_indices + checked_titles on gap block
        self.as_role("requester")
        q = self.demo.handle("follow_ask", {"question": "上海服饰试点补充资料接收邮箱是什么？", "project": "A"})
        self.assertEqual(q["status"], "saved")
        self.assertTrue(len(q.get("checked_titles", [])) >= 3)
        gap_blocks = [b for b in q["blocks"] if b["kind"] == "gap"]
        cited_blocks = [b for b in q["blocks"] if b["citation_indices"]]
        self.assertTrue(gap_blocks and gap_blocks[0]["citation_indices"] == [])
        self.assertTrue(cited_blocks and isinstance(cited_blocks[0].get("quotes"), dict) and cited_blocks[0]["quotes"])
        # History replay preserves quotes and checked_titles
        replayed = self.demo.handle("answer", {"record_id": q["record_id"]})
        self.assertEqual(replayed["checked_titles"], q["checked_titles"])

        # Pure gap-only answer (citations=[]) returned by real LLM when 0 docs mention the queried fact
        orig_gen = self.adapter.generate
        try:
            self.adapter.generate = lambda messages: Response(encoded({
                "blocks": [{"kind": "gap", "text": "本次提供的资料未提及接收邮箱，暂无法确认。", "citation_indices": [], "quotes": {}}],
                "citations": [],
                "conflict_candidates": [],
                "follow_candidate": {"scope": "retail-applications", "terms": ["上海", "服饰"], "gap": "接收邮箱尚未提供", "safe_fallback": "请勿猜测邮箱"},
            }))
            pure_gap = self.demo.handle("follow_ask", {"question": "纯缺口无引用测试问题？", "project": "A"})
            self.assertEqual(pure_gap["status"], "saved")
            self.assertEqual(pure_gap["citations"], [])
            self.assertEqual(pure_gap["blocks"][0]["kind"], "gap")
            self.assertTrue(len(pure_gap["checked_titles"]) >= 3)
        finally:
            self.adapter.generate = orig_gen

        # 2. Switch hook to active 'gap' mode; requester contribute stamps 'unverified', contributor stamps 'official'
        self.demo.handle("follow_set", {"record_id": q["record_id"], "mode": "gap"})
        req_pub = self.demo.handle("contribute", {
            "publication_id": "req-clue-1",
            "title": "群聊听说的邮箱线索",
            "text": "听说补充资料提交地址是 123456@163.com。",
            "project": "A",
            "confirmed": True,
        })
        self.assertEqual(req_pub["status"], "published")

        self.as_role("contributor")
        maint_pub = self.demo.handle("contribute", {
            "publication_id": "maint-official-1",
            "title": "上海服饰试点正式通知",
            "text": "试点补充资料提交地址：123456@163.com。",
            "project": "A",
            "confirmed": True,
        })
        self.assertEqual(maint_pub["status"], "published")

        with SourceStore(self.path / "app.sqlite3") as s:
            req_src = s.read_current(req_pub["receipt"]["source_key"], current_read_scopes=["A"], now=now())
            maint_src = s.read_current(maint_pub["receipt"]["source_key"], current_read_scopes=["A"], now=now())
            self.assertEqual(req_src["trusted_source"]["publication_class"], "unverified")
            self.assertEqual(req_src["document"]["kind"], "unverified_clue")
            self.assertEqual(maint_src["trusted_source"]["publication_class"], "official")
            self.assertEqual(maint_src["document"]["kind"], "official_notice")

        # 3. Second consecutive official publication passes prior_updates into MATCH_PROMPT context
        maint_pub2 = self.demo.handle("contribute", {
            "publication_id": "maint-official-2",
            "title": "上海服饰试点二次变更通知",
            "text": "试点补充资料提交地址改为 333333@163.com。",
            "project": "A",
            "confirmed": True,
        })
        self.assertEqual(maint_pub2["status"], "published")
        last_match_ctx = json.loads(self.adapter.calls[-1][1]["content"])
        self.assertTrue(any(c.get("prior_updates") for c in last_match_ctx["candidates"]))
        self.assertTrue(all("mode" not in c for c in last_match_ctx["candidates"]))

        # 4. Demo role_badges reflects pending verification on verifier_a across roles
        self.as_role("requester")
        v_q = self.demo.handle("verify_ask", {"question": "上海服饰冲突核验测试？", "project": "A"})
        esc = self.demo.handle("verify_start", {"record_id": v_q["record_id"], "candidate_index": 0})
        self.assertEqual(esc["status"], "pending_verification")
        fl = self.demo.handle("follow_list", {})
        self.assertGreaterEqual(fl["role_badges"]["verifier_a"], 1)
        self.assertTrue(any(e["record_id"] == v_q["record_id"] for e in fl["escalated_candidates"]))

        # 5. Non-substring semantic knock merge + block re-knocking after official archive!
        orig_gen = self.adapter.generate
        try:
            def custom_gen(messages):
                if '"blocks"' in messages[0]["content"] and "follow_candidate" in messages[0]["content"]:
                    ctx = json.loads(messages[1]["content"])
                    q_txt = messages[-1]["content"]
                    gap_str = (
                        "项目A灰度试点结算对账单的每月发送日期及指定接收人、部门或专用邮箱尚缺明确依据。"
                        if "几号发给谁" in q_txt
                        else "项目A灰度试点结算对账单的每月发送日期及接收对象尚无资料依据。"
                    )
                    matched = ctx["open_knocks"][0]["knock_id"] if ctx.get("open_knocks") else ""
                    return Response(encoded({
                        "blocks": [{"kind": "gap", "text": gap_str, "citation_indices": [], "quotes": {}}],
                        "citations": [],
                        "conflict_candidates": [],
                        "follow_candidate": {
                            "scope": "retail-applications",
                            "terms": ["结算", "对账单"],
                            "gap": gap_str,
                            "safe_fallback": "待财务确认",
                            "matched_knock_id": matched,
                        },
                    }))
                return orig_gen(messages)

            self.adapter.generate = custom_gen
            self.as_role("requester")
            qa_1 = self.demo.handle("follow_ask", {"question": "项目A结算对账单每月几号发给谁？", "project": "A"})
            kn_1 = self.demo.handle("knock_create", {"record_id": qa_1["record_id"]})
            self.assertEqual(kn_1["status"], "knock_sent")

            self.as_role("handover")
            qa_2 = self.demo.handle("follow_ask", {"question": "请问项目A试点结算对账单发到哪里？", "project": "A"})
            self.assertEqual(qa_2["follow_candidate"]["matched_knock_id"], kn_1["knock"]["knock_id"])
            kn_2 = self.demo.handle("knock_create", {"record_id": qa_2["record_id"]})
            self.assertEqual(kn_2["status"], "merged_existing_knock")
            self.assertEqual(kn_2["knock"]["knock_id"], kn_1["knock"]["knock_id"])
            self.assertEqual(kn_2["knock"]["waiter_count"], 2)
        finally:
            self.adapter.generate = orig_gen

        self.as_role("contributor")
        self.demo.handle("knock_reply", {"knock_id": kn_1["knock"]["knock_id"], "reply_text": "每月5号前发 finance-a@example.com"})
        self.demo.handle("contribute", {
            "publication_id": "finance-archive-1",
            "title": "财务对账规范",
            "text": "每月5日前发至 finance-a@example.com。",
            "project": "A",
            "confirmed": True,
        })
        self.as_role("requester")
        re_knock = self.demo.handle("knock_create", {"record_id": qa_1["record_id"]})
        self.assertEqual(re_knock["status"], "already_resolved")


if __name__ == "__main__":
    unittest.main()
