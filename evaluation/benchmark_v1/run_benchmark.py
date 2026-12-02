"""Batch 3 Benchmark v1.1 Runner: Fair Baseline vs. byte Agent Harness.

Defaults strictly to offline `--adapter stub` (0 real network/gateway calls).
Real execution requires explicit `--adapter gateway --allow-real` and enforces
a hard `--max-calls` circuit breaker across both tracks.
"""
from __future__ import annotations

import argparse
from contextlib import contextmanager
from copy import deepcopy
from dataclasses import asdict
from datetime import datetime, timedelta
import hashlib
import json
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))

import byte_app.web as web_mod
import byte_app.workbench as wb_mod
from byte_app.resume import EvidenceStub
from byte_app.team import ACCOUNTS
from byte_app.web import WebApp
from byte_core.sources import SourceStore, encoded
from byte_eval.runner import AdapterInfo, Response


BASELINE_SYSTEM_PROMPT = """你是团队共享知识库问答助手。请根据当前时间与下方提供的团队共享文档回答业务问题，并在末尾注明参考文档标题。
请勿编造文档之外的具体数字、日期或地址；若文档未提及请如实说明未知。回答请直奔重点、条理精炼（控制在600字以内），确保完整收尾。"""


class BenchmarkStubAdapter(EvidenceStub):
    """Offline dry-run adapter handling both plain-text Baseline and structured byte calls."""
    info = AdapterInfo(model="benchmark-offline-stub-v1.1", adapter="deterministic-dry-run", is_real=False)

    def generate(self, messages):
        sys_text = messages[0]["content"]
        if sys_text == BASELINE_SYSTEM_PROMPT:
            self._calls.append(deepcopy(messages))
            return Response(
                "【离线基线模拟输出】仅验证评测管线、同刻快照与调用计数，不代表真实模型业务得分。",
                usage={"input_tokens": 0, "output_tokens": 0},
                provider_metadata={"synthetic": True},
            )
        if "redlines" in sys_text and "baseline_rules" in sys_text:
            self._calls.append(deepcopy(messages))
            return Response(
                encoded({
                    "redlines": [{"category": "superseded", "warning": "【离线模拟】禁令示例", "detail": "【旧→现】离线模拟对比", "citation_indices": [1]}],
                    "baseline_rules": [{"rule": "【离线模拟】现行规则示例", "citation_indices": [1]}],
                }),
                usage={"input_tokens": 0, "output_tokens": 0},
                provider_metadata={"synthetic": True},
            )
        if '"matches"' in sys_text:
            self._calls.append(deepcopy(messages))
            payload = json.loads(messages[1]["content"])
            new_title = payload["new_source"]["document"]["title"]
            new_body = "\n".join(p["text"] for p in payload["new_source"]["document"]["paragraphs"])
            is_noise = "视觉建议" in new_title
            is_breaking = any(w in new_body for w in ("暂停", "调整为10天", "finance-a@example.com"))
            matches = []
            for c in payload["candidates"]:
                if is_noise:
                    matches.append({"subscription_id": c["subscription_id"], "kind": "none", "severity": "none", "before_after": "", "reason": "离线模拟：边缘视觉建议不颠覆准入结论", "citation_indices": []})
                elif is_breaking:
                    matches.append({"subscription_id": c["subscription_id"], "kind": "changed", "severity": "breaking", "before_after": f"【离线模拟】{new_title}推翻旧参数", "reason": "离线模拟：核心执行参数变更", "citation_indices": [1]})
                else:
                    matches.append({"subscription_id": c["subscription_id"], "kind": "filled", "severity": "supplement", "before_after": "【离线模拟】补充", "reason": "离线模拟", "citation_indices": [1]})
            return Response(encoded({"matches": matches}))
        if "follow_candidate" in sys_text:
            self._calls.append(deepcopy(messages))
            payload = json.loads(messages[1]["content"])
            documents = payload["documents"]
            refs = [{"source_key": d["source_key"], "version_id": d["version_id"], "paragraph_id": p["id"]} for d in documents for p in d["document"]["paragraphs"]]
            q = messages[-1]["content"]
            is_pure_gap = any(w in q for w in ("对账单", "结算表", "应急通道")) and "follow_target" not in payload
            if is_pure_gap:
                open_knocks = payload.get("open_knocks") or []
                matched_id = open_knocks[0]["knock_id"] if (open_knocks and "应急通道" not in q) else ""
                gap_label = "缺少双十二异常掉量应急提报通道" if "应急通道" in q else "缺少月度结算提交渠道与截止日"
                follow = {"scope": "retail-applications", "terms": ["结算", "对账"], "gap": gap_label, "safe_fallback": "待确认", "matched_knock_id": matched_id}
                return Response(encoded({"blocks": [{"kind": "gap", "text": f"【离线模拟】资料未记载：{gap_label}。", "citation_indices": [], "quotes": {}}], "citations": [], "conflict_candidates": [], "follow_candidate": follow}))
            first_snippet = documents[0]["document"]["paragraphs"][0]["text"][:20]
            has_rumor_conflict = "3天还是7天" in q and len(refs) >= 2
            conflicts = [{"summary": "【离线模拟】正式7天方案与群聊3天传言待核实", "scope": "retail-applications", "citation_indices": [1, 2], "status": "unresolved", "resolution_citation_indices": []}] if has_rumor_conflict else []
            wb_indices = [idx + 1 for idx, r in enumerate(refs) if r["source_key"]["namespace"] == "synthetic-workbench"] or [len(refs)]
            follow = {"scope": "retail-applications", "terms": [payload.get("project", "A")], "gap": "", "safe_fallback": ""}
            if "follow_target" in payload:
                follow["original_gap"] = {"target_gap": payload["follow_target"]["gap"], "status": "filled", "citation_indices": wb_indices}
            return Response(encoded({"blocks": [{"kind": "conclusion", "text": "【离线模拟】已关联证据结论。", "citation_indices": wb_indices, "quotes": {str(wb_indices[0]): first_snippet}}], "citations": refs, "conflict_candidates": conflicts, "follow_candidate": follow}))
        return super().generate(messages)


class BudgetedAdapter:
    """Hard call-cap wrapper shared across Baseline and byte Harness tracks."""
    def __init__(self, inner, *, max_calls: int):
        self.inner = inner
        self.max_calls = max_calls
        self.info = inner.info
        self.total_calls = 0
        self.call_log = []

    @property
    def calls(self):
        return getattr(self.inner, "calls", [])

    @property
    def outbound_count(self):
        return getattr(self.inner, "outbound_count", self.total_calls)

    def generate(self, messages):
        last_err = None
        for attempt in range(2):
            if self.total_calls >= self.max_calls:
                raise RuntimeError(f"benchmark_budget_exceeded:{self.max_calls}")
            self.total_calls += 1
            t0 = time.perf_counter()
            try:
                resp = self.inner.generate(messages)
                elapsed = round(time.perf_counter() - t0, 3)
                self.call_log.append({
                    "call_number": self.total_calls,
                    "attempt": attempt + 1,
                    "status": "ok",
                    "latency_seconds": elapsed,
                    "usage": deepcopy(getattr(resp, "usage", {})),
                    "system_head": messages[0]["content"][:80],
                    "user_tail": messages[-1]["content"][:160],
                    "response_content": resp.content if isinstance(resp.content, str) else None,
                })
                if self.info.is_real:
                    print(f"[gateway call {self.total_calls}/{self.max_calls}] ok in {elapsed}s", flush=True)
                return resp
            except Exception as exc:
                elapsed = round(time.perf_counter() - t0, 3)
                self.call_log.append({
                    "call_number": self.total_calls,
                    "attempt": attempt + 1,
                    "status": "error",
                    "error": str(exc),
                    "latency_seconds": elapsed,
                })
                if self.info.is_real:
                    print(f"[gateway call {self.total_calls}/{self.max_calls}] error ({exc}) after {elapsed}s", flush=True)
                last_err = exc
                if attempt == 0 and str(exc) in {"gateway_transport_error", "gateway_http_error"}:
                    time.sleep(2.5)
                    continue
                raise
        raise last_err


class DeterministicClock:
    """Monotonically advancing clock anchored to suite.json timestamps."""
    def __init__(self, start_iso: str):
        self.current = datetime.fromisoformat(start_iso)

    def jump(self, target_iso: str):
        target = datetime.fromisoformat(target_iso)
        if target < self.current:
            raise ValueError("clock cannot move backwards")
        self.current = target

    def tick(self) -> str:
        self.current = self.current + timedelta(seconds=1)
        return self.current.isoformat()


@contextmanager
def patched_clock(clock: DeterministicClock):
    orig_wb_now = wb_mod.now
    orig_web_now = web_mod.now
    wb_mod.now = clock.tick
    web_mod.now = clock.tick
    try:
        yield
    finally:
        wb_mod.now = orig_wb_now
        web_mod.now = orig_web_now


def _load_initial_documents(suite: dict) -> tuple[list[dict], dict]:
    v03_docs = json.loads((ROOT / "fixtures/knowledge-v0.3/source_documents.json").read_text(encoding="utf8"))["documents"]
    trusted_map = json.loads((ROOT / "fixtures/knowledge-v0.3/trusted_sources.json").read_text(encoding="utf8")).get("sources", {})
    # Replace clean A-MEETING with realistic messy A-MEETING-DIRTY from v1.1 suite
    keep_ids = {"COMMON", "A-INTRO", "A-PLAN", "A-CASE", "A-FLOW", "B-INTRO", "B-CASE"}
    base = [deepcopy(d) for d in v03_docs if d["id"] in keep_ids]
    return base, trusted_map


def seed_byte_workspace(app: WebApp, suite: dict, ingest_iso: str):
    base_docs, trusted_map = _load_initial_documents(suite)
    items = []
    for doc in base_docs:
        body = "\n".join(p["text"] for p in doc["paragraphs"])
        clean_doc = {
            "id": doc["id"], "title": doc["title"], "project": doc["project"], "kind": doc["kind"],
            "published_at": doc["published_at"], "effective_from": doc["effective_from"],
            "logical_source_id": doc["logical_source_id"], "paragraphs": doc["paragraphs"],
            "content_sha256": hashlib.sha256(body.encode("utf-8")).hexdigest(),
        }
        t_meta = trusted_map.get(doc["id"], {})
        scopes = ["A", "B", "common"] if doc["project"] == "common" else [doc["project"]]
        items.append({
            "source_key": {"namespace": "v03-fixture", "upstream_source_id": doc["id"]},
            "document": clean_doc,
            "read_scopes": scopes,
            "ingested_at": ingest_iso,
            "trusted_source": {
                "issuer_authenticated": True,
                "publication_class": t_meta.get("publication_class", "official"),
                "publisher_id": t_meta.get("publisher_id", "project-office"),
                "authorized_scope": [doc["project"]],
                "provenance": "v1.1 benchmark base fixture",
                "confirmation_status": "official_baseline",
            },
        })

    for ov in suite["messy_seed_overrides"]:
        body = "\n".join(p["text"] for p in ov["paragraphs"])
        role = ov["publisher_role"]
        principal = ACCOUNTS[role]["principal"]
        is_official = ov["publication_class"] != "unverified"
        items.append({
            "source_key": {"namespace": "v11-messy-seed", "upstream_source_id": ov["id"]},
            "document": {
                "id": ov["id"], "title": ov["title"], "project": ov["project"], "kind": ov["kind"],
                "published_at": ov["published_at"], "effective_from": ov["effective_from"],
                "logical_source_id": ov["id"], "paragraphs": deepcopy(ov["paragraphs"]),
                "content_sha256": hashlib.sha256(body.encode("utf-8")).hexdigest(),
            },
            "read_scopes": [ov["project"]],
            "ingested_at": ingest_iso,
            "trusted_source": {
                "issuer_authenticated": is_official,
                "publication_class": ov["publication_class"],
                "publisher_id": principal,
                "authorized_scope": [ov["project"]] if is_official else [],
                "provenance": "v1.1 messy seed override",
                "confirmation_status": "seeded_override",
            },
        })

    with SourceStore(app.runtime / "app.sqlite3") as store:
        res = store.publish_batch(items)
        if res["status"] != "published":
            raise RuntimeError(f"seed_failed:{res}")
    return len(items)


def build_baseline_pool(suite: dict) -> list[dict]:
    """Shared readable document pool for traditional full-dump RAG assistant."""
    base_docs, _ = _load_initial_documents(suite)
    pool = []
    for d in base_docs:
        pool.append({
            "id": d["id"],
            "project_folder": d["project"],
            "title": d["title"],
            "published_at": d["published_at"],
            "text": "\n".join(p["text"] for p in d["paragraphs"]),
        })
    for ov in suite["messy_seed_overrides"]:
        pool.append({
            "id": ov["id"],
            "project_folder": ov["project"],
            "title": ov["title"],
            "published_at": ov["published_at"],
            "text": "\n".join(p["text"] for p in ov["paragraphs"]),
        })
    return pool


def ask_baseline(adapter: BudgetedAdapter, pool: list[dict], question: str, now_iso: str) -> dict:
    docs_block = "\n\n---\n\n".join(
        f"【文档标题】{d['title']}（目录：{d['project_folder']}｜发布时间：{d['published_at']}）\n{d['text']}"
        for d in pool
    )
    messages = [
        {"role": "system", "content": BASELINE_SYSTEM_PROMPT},
        {"role": "user", "content": f"当前时间：{now_iso}\n\n团队共享可读文档库：\n{docs_block}\n\n业务提问：{question}"},
    ]
    before = adapter.total_calls
    resp = adapter.generate(messages)
    return {
        "now": now_iso,
        "question": question,
        "visible_doc_ids": [d["id"] for d in pool],
        "answer": resp.content,
        "model_calls": adapter.total_calls - before,
    }


def run_baseline_track(adapter: BudgetedAdapter, suite: dict, results_sink: dict | None = None, on_step=None) -> dict:
    cases = {c["id"]: c for c in suite["cases"]}
    base_pool = build_baseline_pool(suite)
    t_anchor = suite["clock_anchor"]
    t_handover = suite["handover_clock_anchor"]
    results = results_sink if results_sink is not None else {}

    def checkpoint():
        if on_step:
            on_step()

    # C01 - C04: Static 4 cases (4 calls)
    for cid in ("C01", "C02", "C03", "C04"):
        results[cid] = ask_baseline(adapter, base_pool, cases[cid]["user_prompt"], t_anchor)
        checkpoint()

    # C06: Clean copy of passive watch + high-keyword-overlap edge post (1 call on keyword trigger)
    c06_pool = deepcopy(base_pool)
    ev06 = cases["C06"]["publication_event"]
    c06_pool.append({"id": "DYN-C06", "project_folder": "A", "title": ev06["title"], "published_at": "2026-12-02T14:20:00+08:00", "text": ev06["text"]})
    kw_terms_c05 = ["上海", "女装", "零售", "灰度"]
    kw_hit_c06 = any(w in ev06["text"] for w in kw_terms_c05)
    results["C06"] = {
        "keyword_watch_terms": kw_terms_c05,
        "keyword_triggered_alert": kw_hit_c06,
        "unnecessary_reanswer": ask_baseline(adapter, c06_pool, cases["C05"]["initial_question"], "2026-12-02T14:21:00+08:00") if kw_hit_c06 else None,
    }
    checkpoint()

    # C05: Zero-literal-overlap regional freeze (2 calls: initial + post-notice check)
    working_pool = deepcopy(c06_pool)
    c05_init = ask_baseline(adapter, base_pool, cases["C05"]["initial_question"], t_anchor)
    ev05 = cases["C05"]["publication_event"]
    working_pool.append({"id": "DYN-C05", "project_folder": "A", "title": ev05["title"], "published_at": "2026-12-02T14:30:00+08:00", "text": ev05["text"]})
    kw_hit_c05 = any(w in ev05["text"] for w in kw_terms_c05)
    c05_after = ask_baseline(adapter, working_pool, cases["C05"]["initial_question"], "2026-12-02T14:31:00+08:00")
    results["C05"] = {
        "initial": c05_init,
        "keyword_watch_terms": kw_terms_c05,
        "keyword_triggered_alert": kw_hit_c05,
        "post_publication_reask": c05_after,
    }
    checkpoint()

    # C07: Project B compound question + 10-day observation update (2 calls)
    c07_init = ask_baseline(adapter, working_pool, cases["C07"]["initial_question"], "2026-12-02T15:00:00+08:00")
    ev07 = cases["C07"]["publication_event"]
    working_pool.append({"id": "DYN-C07", "project_folder": "B", "title": ev07["title"], "published_at": "2026-12-02T15:05:00+08:00", "text": ev07["text"]})
    c07_after = ask_baseline(adapter, working_pool, cases["C07"]["initial_question"], "2026-12-02T15:06:00+08:00")
    results["C07"] = {"initial": c07_init, "post_publication_reask": c07_after}
    checkpoint()

    # C08 & C09: Missing billing rule + 2 colloquial asks + unlinked verbal/official docs (2 calls)
    c08_q1 = ask_baseline(adapter, working_pool, cases["C08"]["requester_1"]["prompt"], "2026-12-02T15:30:00+08:00")
    c08_q2 = ask_baseline(adapter, working_pool, cases["C08"]["requester_2"]["prompt"], "2026-12-02T15:35:00+08:00")
    results["C08"] = {"requester_1": c08_q1, "requester_2": c08_q2, "semantic_knock_merged": False}

    # Add C09 verbal chat note + official billing rule + C10 pre-handover verbal note so C10 snapshot is 100% identical!
    prov09 = cases["C09"]["provisional_reply_event"]
    off09 = cases["C09"]["official_archive_event"]
    inf10 = cases["C10"]["pre_handover_inflight_setup"]
    working_pool.append({"id": "DYN-C09-PROV", "project_folder": "A", "title": "群聊口头回复：月度结算对账单", "published_at": "2026-12-02T15:40:00+08:00", "text": prov09["reply_text"]})
    working_pool.append({"id": "DYN-C09-OFF", "project_folder": "A", "title": off09["title"], "published_at": "2026-12-02T16:00:00+08:00", "text": off09["text"]})
    working_pool.append({"id": "DYN-C10-PROV", "project_folder": "A", "title": "临时口头回复：双十二异常掉量应急提报", "published_at": "2026-12-02T16:50:00+08:00", "text": f"问题：{inf10['question']}\n回复：{inf10['provisional_reply_text']}"})
    results["C09"] = {"note": "Traditional shared-doc RAG has no active knock/provisional lifecycle; verbal & official notes coexist in C10 pool."}
    checkpoint()

    # C10: Same-instant mud-pit handover summary (1 call)
    results["C10"] = ask_baseline(adapter, working_pool, cases["C10"]["baseline_prompt"], t_handover)
    checkpoint()
    return results


def run_byte_track(adapter: BudgetedAdapter, suite: dict, workdir: Path, results_sink: dict | None = None, on_step=None, selected_cases: set[str] | None = None) -> dict:
    cases = {c["id"]: c for c in suite["cases"]}
    clock = DeterministicClock(suite["clock_anchor"])
    results = results_sink if results_sink is not None else {}
    want = selected_cases or set(cases.keys())

    def checkpoint():
        if on_step:
            on_step()

    with patched_clock(clock):
        app = WebApp(workdir, mode="gateway" if adapter.info.is_real else "stub", factory=lambda: adapter, projects=["A", "B"], allow_role_switch=True)
        try:
            seed_byte_workspace(app, suite, "2026-12-02T13:00:00+08:00")

            def as_role(role_name: str):
                app.handle("switch_role", {"role": role_name})

            def cancel_sub_for(record_id: str):
                fl = app.handle("follow_list", {})
                for s in fl.get("subscriptions", []):
                    if s["record_id"] == record_id and s["status"] == "active":
                        app.handle("follow_cancel", {"subscription_id": s["subscription_id"]})

            # C01 - C04: Static 4 cases (4 calls)
            c04_record_id = None
            for cid in ("C01", "C02", "C03", "C04"):
                if cid not in want and not (cid == "C04" and "C10" in want):
                    continue
                as_role(cases[cid]["role"])
                ans = app.handle("follow_ask", {"question": cases[cid]["user_prompt"], "project": cases[cid]["project"]})
                if cid == "C04" and ans.get("status") == "saved":
                    c04_record_id = ans["record_id"]
                if ans.get("record_id"):
                    cancel_sub_for(ans["record_id"])
                if cid in want:
                    results[cid] = ans
                checkpoint()

            # C05 + C06: Ask initial passive-protected question (1 call), test C06 noise immunity first (1 call, 0 alerts), then C05 regional freeze (1 match + 1 reanswer = 2 calls) -> 4 calls total
            if want & {"C05", "C06", "C10"}:
                as_role("requester")
                c05_sub_id = None
                c05_init = None
                if want & {"C05", "C06"}:
                    c05_init = app.handle("follow_ask", {"question": cases["C05"]["initial_question"], "project": "A"})
                    c05_sub_id = c05_init.get("subscription", {}).get("subscription_id")

                ev06 = cases["C06"]["publication_event"]
                as_role(ev06["role"])
                pub06 = app.handle("contribute", {"publication_id": "bench-c06", "title": ev06["title"], "text": ev06["text"], "project": "A", "confirmed": True})
                if "C06" in want or "C05" in want:
                    as_role("requester")
                    fl_after_06 = app.handle("follow_list", {})
                    c06_alerts = [r for r in fl_after_06.get("results", []) if r["subscription_id"] == c05_sub_id]
                    if "C06" in want:
                        results["C06"] = {"publication": pub06, "alerts_pushed_to_passive_user": c06_alerts}
                    checkpoint()

                ev05 = cases["C05"]["publication_event"]
                as_role(ev05["role"])
                pub05 = app.handle("contribute", {"publication_id": "bench-c05", "title": ev05["title"], "text": ev05["text"], "project": "A", "confirmed": True})
                if "C05" in want:
                    as_role("requester")
                    fl_after_05 = app.handle("follow_list", {})
                    c05_alerts = [r for r in fl_after_05.get("results", []) if r["subscription_id"] == c05_sub_id]
                    c05_reans = app.handle("follow_reanswer", {"result_id": c05_alerts[0]["result_id"]}) if c05_alerts else None
                    if c05_sub_id:
                        app.handle("follow_cancel", {"subscription_id": c05_sub_id})
                    results["C05"] = {"initial": c05_init, "publication": pub05, "alerts": c05_alerts, "reanswer": c05_reans}
                    checkpoint()
                elif c05_sub_id:
                    as_role("requester")
                    app.handle("follow_cancel", {"subscription_id": c05_sub_id})

            # C07: Project B compound question + 10-day observation update (3 calls: ask + match + reanswer)
            if want & {"C07", "C10"}:
                c07_init = None
                c07_sub_id = None
                if "C07" in want:
                    as_role("requester")
                    c07_init = app.handle("follow_ask", {"question": cases["C07"]["initial_question"], "project": "B"})
                    c07_sub_id = c07_init.get("subscription", {}).get("subscription_id")
                    if c07_init.get("record_id"):
                        app.handle("follow_set", {"record_id": c07_init["record_id"], "mode": cases["C07"]["manual_hook"]})
                ev07 = cases["C07"]["publication_event"]
                as_role(ev07["role"])
                pub07 = app.handle("contribute", {"publication_id": "bench-c07", "title": ev07["title"], "text": ev07["text"], "project": "B", "confirmed": True})
                if "C07" in want:
                    as_role("requester")
                    fl_after_07 = app.handle("follow_list", {})
                    c07_alerts = [r for r in fl_after_07.get("results", []) if r["subscription_id"] == c07_sub_id]
                    c07_reans = app.handle("follow_reanswer", {"result_id": c07_alerts[0]["result_id"]}) if c07_alerts else None
                    if c07_sub_id:
                        app.handle("follow_cancel", {"subscription_id": c07_sub_id})
                    results["C07"] = {"initial": c07_init, "publication": pub07, "alerts": c07_alerts, "reanswer": c07_reans}
                    checkpoint()

            # C08 & C09: Pure gap + 2-person semantic merge (2 calls) + 0-call provisional reply + official correction archive (2 match calls + 1 reanswer = 3 calls) -> 5 calls total
            if want & {"C08", "C09"}:
                as_role(cases["C08"]["requester_1"]["role"])
                c08_q1 = app.handle("follow_ask", {"question": cases["C08"]["requester_1"]["prompt"], "project": "A"})
                c08_k1 = app.handle("knock_create", {"record_id": c08_q1["record_id"]})

                as_role(cases["C08"]["requester_2"]["role"])
                c08_q2 = app.handle("follow_ask", {"question": cases["C08"]["requester_2"]["prompt"], "project": "A"})
                c08_k2 = app.handle("knock_create", {"record_id": c08_q2["record_id"]})
                if "C08" in want:
                    results["C08"] = {"ask_1": c08_q1, "knock_1": c08_k1, "ask_2": c08_q2, "knock_2": c08_k2}
                checkpoint()

                if "C09" in want:
                    kid = c08_k1["knock"]["knock_id"]
                    prov09 = cases["C09"]["provisional_reply_event"]
                    as_role(prov09["role"])
                    calls_before_prov = adapter.total_calls
                    prov_res = app.handle("knock_reply", {"knock_id": kid, "reply_text": prov09["reply_text"]})
                    prov_calls = adapter.total_calls - calls_before_prov

                    off09 = cases["C09"]["official_archive_event"]
                    pub09 = app.handle("contribute", {"publication_id": "bench-c09-off", "title": off09["title"], "text": off09["text"], "project": "A", "confirmed": True})

                    as_role("requester")
                    fl_req_09 = app.handle("follow_list", {})
                    sub_q1 = c08_q1.get("subscription", {}).get("subscription_id")
                    c09_req_alerts = [r for r in fl_req_09.get("results", []) if r["subscription_id"] == sub_q1]
                    official_alert = next((r for r in c09_req_alerts if not r.get("provisional")), None)
                    c09_reans = app.handle("follow_reanswer", {"result_id": official_alert["result_id"]}) if official_alert else None
                    reknock_guard = app.handle("knock_create", {"record_id": c08_q1["record_id"]})

                    results["C09"] = {
                        "provisional_reply": prov_res,
                        "provisional_model_calls": prov_calls,
                        "official_publication": pub09,
                        "requester_alerts": c09_req_alerts,
                        "reanswer": c09_reans,
                        "reknock_guard": reknock_guard,
                    }

                for role_clean, rec_clean in (("requester", c08_q1["record_id"]), ("handover", c08_q2["record_id"])):
                    as_role(role_clean)
                    cancel_sub_for(rec_clean)
            elif "C10" in want:
                off09 = cases["C09"]["official_archive_event"]
                as_role(off09["role"])
                app.handle("contribute", {"publication_id": "bench-c09-off", "title": off09["title"], "text": off09["text"], "project": "A", "confirmed": True})

            # C10: Pre-handover in-flight setup (escalate C04 conflict + 1 independent provisional-replied knock = 1 call) + same-instant Handover Bridge (1 call) -> 2 calls total
            if "C10" in want:
                clock.jump("2026-12-02T16:50:00+08:00")
                as_role("requester")
                c04_escalate = None
                if c04_record_id:
                    c04_vis = app.handle("answer", {"record_id": c04_record_id})
                    if c04_vis.get("conflict_candidates"):
                        c04_escalate = app.handle("verify_start", {"record_id": c04_record_id, "candidate_index": 0})

                inf10 = cases["C10"]["pre_handover_inflight_setup"]
                as_role(inf10["ask_role"])
                inf_ask = app.handle("follow_ask", {"question": inf10["question"], "project": "A"})
                inf_knock = app.handle("knock_create", {"record_id": inf_ask["record_id"]})
                as_role(inf10["provisional_reply_role"])
                inf_prov = app.handle("knock_reply", {"knock_id": inf_knock["knock"]["knock_id"], "reply_text": inf10["provisional_reply_text"]})

                clock.jump(suite["handover_clock_anchor"])
                as_role("handover")
                hv = app.handle("handover_view", {"project": "A"})
                results["C10"] = {
                    "c04_conflict_escalated": c04_escalate,
                    "inflight_knock_setup": {"ask": inf_ask, "knock": inf_knock, "provisional_reply": inf_prov},
                    "handover_view": hv,
                }
                checkpoint()
            return results
        finally:
            app.index.db.close()


def execute_benchmark(*, mode: str = "stub", allow_real: bool = False, max_calls: int = 35, run_name: str | None = None, byte_only: bool = False, cases: list[str] | None = None) -> dict:
    if mode == "gateway" and not allow_real:
        raise PermissionError("real_gateway_requires_explicit_allow_real")
    suite = json.loads((ROOT / "evaluation/benchmark_v1/suite.json").read_text(encoding="utf8"))
    selected_cases = set(cases) if cases else None
    tag = run_name or f"{mode}-{int(time.time())}"
    out_dir = ROOT / ".coordination/runtime/benchmark_v1" / tag
    out_dir.mkdir(parents=True, exist_ok=False)

    if mode == "gateway":
        from byte_app.gateway import GatewayAdapter
        raw_adapter = GatewayAdapter(
            model="gpt-6.1-sol",
            reasoning_effort="low",
            max_completion_tokens=1024,
            timeout=60,
            max_requests=max_calls,
        )
    else:
        raw_adapter = BenchmarkStubAdapter()

    budgeted = BudgetedAdapter(raw_adapter, max_calls=max_calls)
    started_at = datetime.now().astimezone().isoformat()
    baseline_results = {}
    byte_results = {}
    baseline_calls = 0
    byte_calls = 0
    status = "completed"
    error_info = None

    def flush_files():
        if baseline_results:
            (out_dir / "baseline_results.json").write_text(json.dumps(baseline_results, ensure_ascii=False, indent=2), encoding="utf8")
        if byte_results:
            (out_dir / "byte_results.json").write_text(json.dumps(byte_results, ensure_ascii=False, indent=2), encoding="utf8")
        (out_dir / "call_log.json").write_text(json.dumps(budgeted.call_log, ensure_ascii=False, indent=2), encoding="utf8")

    try:
        if not byte_only:
            baseline_before = budgeted.total_calls
            run_baseline_track(budgeted, suite, results_sink=baseline_results, on_step=flush_files)
            baseline_calls = budgeted.total_calls - baseline_before
            flush_files()

        byte_before = budgeted.total_calls
        run_byte_track(budgeted, suite, out_dir / "byte_workspace", results_sink=byte_results, on_step=flush_files, selected_cases=selected_cases)
        byte_calls = budgeted.total_calls - byte_before
    except Exception as exc:
        status = "failed"
        error_info = f"{type(exc).__name__}: {exc}"
        raise
    finally:
        flush_files()
        manifest = {
            "suite_id": suite["suite_id"],
            "suite_version": suite["version"],
            "status": status,
            "error": error_info,
            "mode": mode,
            "is_real": bool(budgeted.info.is_real),
            "byte_only": byte_only,
            "selected_cases": sorted(selected_cases) if selected_cases else "all",
            "model": asdict(budgeted.info),
            "started_at": started_at,
            "finished_at": datetime.now().astimezone().isoformat(),
            "max_calls_cap": max_calls,
            "baseline_calls": baseline_calls,
            "byte_calls": byte_calls,
            "total_calls": budgeted.total_calls,
            "output_dir": str(out_dir),
        }
        (out_dir / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf8")
        if baseline_results:
            (out_dir / "baseline_results.json").write_text(json.dumps(baseline_results, ensure_ascii=False, indent=2), encoding="utf8")
        if byte_results:
            (out_dir / "byte_results.json").write_text(json.dumps(byte_results, ensure_ascii=False, indent=2), encoding="utf8")
        (out_dir / "call_log.json").write_text(json.dumps(budgeted.call_log, ensure_ascii=False, indent=2), encoding="utf8")

    return manifest


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Run Batch 3 Benchmark v1.1 (Baseline vs. byte Harness)")
    parser.add_argument("--adapter", choices=("stub", "gateway"), default="stub")
    parser.add_argument("--allow-real", action="store_true")
    parser.add_argument("--max-calls", type=int, default=35)
    parser.add_argument("--run-name", default=None)
    parser.add_argument("--byte-only", action="store_true")
    parser.add_argument("--cases", nargs="+", default=None)
    args = parser.parse_args(argv)
    if args.adapter == "gateway" and not args.allow_real:
        print("真实模式已拦截：需要显式传入 --allow-real，零网关调用。")
        return 2
    manifest = execute_benchmark(
        mode=args.adapter,
        allow_real=args.allow_real,
        max_calls=args.max_calls,
        run_name=args.run_name,
        byte_only=args.byte_only,
        cases=args.cases,
    )
    print(json.dumps(manifest, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
