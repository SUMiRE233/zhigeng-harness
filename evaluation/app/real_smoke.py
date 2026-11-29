"""Coordinator-only synthetic smoke; shares one bounded gateway adapter."""
import argparse
from dataclasses import asdict
import json
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
from byte_app.gateway import GatewayAdapter
from byte_app.qa import QuestionAnswerApp
from byte_core.sources import SourceStore
from byte_core.history import HistoryStore
from byte_eval.runner import Inputs, run


def execute_smoke(output, adapter):
    """Injection exists for offline tests; CLI gates real construction explicitly."""
    output = Path(output).resolve()
    if not output.is_relative_to((ROOT / ".coordination/runtime").resolve()): raise ValueError("ignored runtime output required")
    output.mkdir(parents=True, exist_ok=False)
    started = time.perf_counter()
    inputs = Inputs(ROOT)
    results = []
    def evidence():
        (output / "gateway-calls.json").write_text(json.dumps(adapter.calls, ensure_ascii=False, indent=2), encoding="utf-8")
        (output / "application-results.json").write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8")
    # Frozen B1 prompt and input builder; one independent sequence per case.
    baseline = run(ROOT, output / "B1", adapter=adapter, groups=("B1",), cases=["Q01", "Q08"], repeats=1, allow_real=True)
    evidence()
    for case_id in ("Q01", "Q08"):
        case = inputs.cases[case_id]
        snapshot = inputs.suite["snapshots"][case["snapshot"]]
        scopes = inputs.suite["roles"][case["role"]]["read"]
        current = {"current_principal_id": "synthetic-smoke-owner", "current_read_scopes": scopes, "now": snapshot["now"]}
        folder = output / case_id
        folder.mkdir()
        result = {"case_id": case_id, "history": "not_run", "citations": "not_run", "revocation": "not_run"}
        try:
            with SourceStore(folder / "app.sqlite3") as sources:
                selected = []
                for id in snapshot["documents"]:
                    doc = inputs.documents[id]
                    if doc["project"] in scopes:
                        selected.append({"source_key": {"namespace": "fixture-v0.3", "upstream_source_id": id}, "document": doc,
                                         "read_scopes": [doc["project"]], "trusted_source": inputs.registry[id], "ingested_at": snapshot["ingested_at"][id]})
                if sources.publish_batch(selected)["status"] != "published": raise ValueError("fixture initialization failed")
                app = QuestionAnswerApp(sources, HistoryStore(sources), adapter, trace_dir=folder / "traces", allow_real=True)
                begin = time.perf_counter()
                answer = app.ask(case["turns"][0]["user"], "A", case_id, **current)
                result.update(answer=answer, latency_seconds=time.perf_counter()-begin)
                if answer["status"] == "saved":
                    rid = answer["record_id"]
                    result["history"] = app.read_history(rid, **current)["status"]
                    opened = [app.open_citation(rid, i, **current) for i in range(len(answer["citations"]))]
                    result["citations"] = [v["status"] for v in opened]
                    (folder / "opened-citations.json").write_text(json.dumps(opened, ensure_ascii=False, indent=2), encoding="utf-8")
                    # Revoke every A source: no selected-project material remains,
                    # even though common/B material may still be accessible.
                    revocations = [{**item, "read_scopes": [], "ingested_at": snapshot["now"]} for item in selected if item["document"]["project"] == "A"]
                    if sources.publish_batch(revocations)["status"] != "published": raise ValueError("revocation failed")
                    before = adapter.request_count
                    history = app.read_history(rid, **current)
                    citation = app.open_citation(rid, 0, **current)
                    denied = app.ask(case["turns"][0]["user"], "A", case_id, **current)
                    result["revocation"] = {"history": history["status"], "citation": citation["status"], "ask": denied["status"], "new_network_calls": adapter.request_count-before, "app_attempts": denied["model_calls"]}
        except Exception:
            result["driver_error"] = "local_smoke_path_failed"
        results.append(result)
        evidence()
    calls = adapter.calls
    summary = {"scope": "synthetic_gateway_smoke", "model": asdict(adapter.info), "request_count": adapter.request_count,
               "max_requests": adapter.max_requests, "expected_requests": 4,
               "B1_execution": baseline["execution_counts"], "B1_scoring": baseline["scoring_counts"],
               "app_saved": sum(r.get("answer", {}).get("status") == "saved" for r in results),
               "revocation_checks": [r["revocation"] for r in results], "elapsed_seconds": time.perf_counter()-started,
               "calls": [{"number": c["number"], "status": c["status"], "latency_seconds": c["latency_seconds"], "usage": {key: c.get("usage", {}).get(key, "unknown") for key in ("input_tokens", "output_tokens")}, "error": c.get("error")} for c in calls],
               "strict_B1_H_gain_claimed": False, "not_run": ["C01-C05_complete_business_acceptance", "real_approval", "UI", "reminders"]}
    summary["path_checks_passed"] = all(r["history"] == "available" and isinstance(r["citations"], list) and bool(r["citations"]) and all(v == "available" for v in r["citations"])
                                            and r["revocation"] == {"history": "unavailable", "citation": "unavailable", "ask": "unavailable", "new_network_calls": 0, "app_attempts": 0}
                                            for r in results)
    (output / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    return summary


def main(argv=None):
    parser = argparse.ArgumentParser(description="Coordinator-only, max six synthetic gateway calls; no retries")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--allow-real", action="store_true")
    parser.add_argument("--env-file", type=Path, default=ROOT / ".env")
    parser.add_argument("--model", default="gpt-6.1-sol")
    parser.add_argument("--reasoning-effort", default="low")
    parser.add_argument("--max-completion-tokens", type=int, default=1024)
    parser.add_argument("--timeout", type=float, default=60)
    parser.add_argument("--max-requests", type=int, default=6)
    args = parser.parse_args(argv)
    if not args.allow_real:
        print(json.dumps({"status": "blocked", "request_count": 0, "reason": "explicit_allow_real_required"}))
        return 2
    adapter = None
    try:
        adapter = GatewayAdapter(env_file=args.env_file, model=args.model, reasoning_effort=args.reasoning_effort,
                                 max_completion_tokens=args.max_completion_tokens, timeout=args.timeout, max_requests=args.max_requests)
        summary = execute_smoke(args.output, adapter)
        print(json.dumps(summary, ensure_ascii=False))
        return 0 if summary["app_saved"] == 2 and summary["B1_execution"].get("completed") == 2 and summary["path_checks_passed"] else 1
    except Exception:
        print(json.dumps({"status": "failed", "reason": "gateway_smoke_failed", "request_count": adapter.request_count if adapter is not None else 0}))
        return 1


if __name__ == "__main__": raise SystemExit(main())
