"""Offline handoff demo; complete synthetic evidence stays in ignored runtime."""
import argparse
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
from byte_core.sources import SourceStore
from byte_core.history import HistoryStore
from byte_core.consumption import LocalConsumption, LocalFakeConsumer


def main():
    parser = argparse.ArgumentParser(description="Local consumption component demo, no model/network calls")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    output = args.output.resolve()
    if not output.is_relative_to((ROOT / ".coordination/runtime").resolve()):
        raise ValueError("full inputs and database must remain in ignored .coordination/runtime")
    output.mkdir(parents=True, exist_ok=False)
    paths = [ROOT / "fixtures/knowledge-v0.3/source_documents.json", ROOT / "fixtures/knowledge-v0.3/trusted_sources.json"]
    hashes = lambda: {str(p.relative_to(ROOT)): hashlib.sha256(p.read_bytes()).hexdigest() for p in paths}
    before = hashes()
    docs = {d["id"]: d for d in json.loads(paths[0].read_text(encoding="utf-8"))["documents"]}
    trusted = json.loads(paths[1].read_text(encoding="utf-8"))["sources"]
    operations = []
    accepted = LocalFakeConsumer()
    failing = LocalFakeConsumer(behavior="raise")
    def record(name, result):
        # Any write error propagates: no success summary or false zero-call result.
        operations.append({"operation": name, "result": deepcopy(result)})
        evidence = {"scope": "controlled_synthetic_entry_evidence", "operations": operations,
                    "actual_consumer_entries": {"accepted_fake": accepted.calls, "failing_fake": failing.calls}}
        (output / "evidence.json").write_text(json.dumps(evidence, ensure_ascii=False, indent=2), encoding="utf-8")
        return result
    identity = {"current_principal_id": "synthetic-owner", "current_read_scopes": ["A", "B"], "now": "2026-12-03T12:00:00+08:00"}
    with SourceStore(output / "consumption.sqlite3") as sources:
        history = HistoryStore(sources)
        inputs = {}
        records = []
        for i, id in enumerate(("A-INTRO", "B-INTRO")):
            doc = deepcopy(docs[id])
            source = {"source_key": {"namespace": "fixture-v0.3", "upstream_source_id": id}, "document": doc,
                      "read_scopes": [doc["project"]], "trusted_source": trusted[id], "ingested_at": doc["published_at"]}
            inputs[doc["project"]] = source
            version = sources.publish_batch([source])["versions"][0]["version_id"]
            value = {"record_id": "synthetic-" + doc["project"], "session_id": "synthetic-session", "owner_id": "synthetic-owner",
                     "question": "synthetic-question-" + doc["project"], "answer": "synthetic-answer-" + doc["project"],
                     "required_scopes": [doc["project"]], "created_at": f"2026-12-03T11:0{i}:00+08:00",
                     "dependencies": [{"source_key": source["source_key"], "version_id": version, "paragraph_id": id + "#p1"}], "parent_record_ids": []}
            assert history.append_record(value, **identity)["status"] == "stored"
            records.append(value)
        child = deepcopy(records[1])
        child.update(record_id="synthetic-child-A", question="synthetic-child-question", answer="synthetic-child-answer", created_at="2026-12-03T11:02:00+08:00", parent_record_ids=[records[0]["record_id"]])
        assert history.append_record(child, **identity)["status"] == "stored"
        service = LocalConsumption(history, accepted)
        first = record("normal_consumption", service.consume("synthetic-session", **identity))
        assert first["status"] == "local_consumed" and len(accepted.calls) == 1
        assert len(accepted.calls[0]["messages"]) == 6
        preview = record("old_preview", history.prepare_resume_context("synthetic-session", **identity))
        preview["messages"][0]["content"] = "mutated old preview"
        def revoke(project):
            value = deepcopy(inputs[project])
            value["read_scopes"] = ["restricted"]
            value["ingested_at"] = "2026-12-02T12:00:00+08:00"
            assert record("revoke_" + project, sources.publish_batch([value]))["status"] == "published"
        revoke("A")
        second = record("fresh_consumption_B_only", service.consume("synthetic-session", **identity))
        expected_b = [{"role": "user", "content": records[1]["question"]}, {"role": "assistant", "content": records[1]["answer"]}]
        assert second["status"] == "local_consumed" and accepted.calls[-1]["messages"] == expected_b
        failed_service = LocalConsumption(history, failing)
        failure = record("consumer_entry_then_exception", failed_service.consume("synthetic-session", **identity))
        assert failure == {"status": "failed", "stage": "consumer", "consumer_attempted": True, "outcome": "unconfirmed"}
        assert len(failing.calls) == 1 and failing.calls[0]["messages"] == expected_b
        revoke("B")
        count_before = len(accepted.calls)
        unavailable = record("all_revoked_no_call", service.consume("synthetic-session", **identity))
        assert unavailable == {"status": "unavailable", "consumer_attempted": False}
        assert len(accepted.calls) == count_before
        record("local_attempt_records", {"accepted_service": service.attempts, "failing_service": failed_service.attempts})
    after = hashes()
    assert before == after
    summary = {"scope": "local_consumption_component_test", "operation_count": len(operations),
               "actual_consumer_calls": len(accepted.calls) + len(failing.calls),
               "accepted_fake_calls": len(accepted.calls), "failing_fake_calls": len(failing.calls),
               "successful_statuses": [first["status"], second["status"]],
               "delivered_message_counts": [len(c["messages"]) for c in accepted.calls],
               "failure": failure, "all_revoked_result": unavailable,
               "all_revoked_new_calls": len(accepted.calls) - count_before, "fixtures_unchanged": before == after,
               "fixture_hashes_before": before, "fixture_hashes_after": after,
               "not_run": ["C02_end_to_end", "real_model_call", "real_resume"],
               "authorization_boundary": "prepare_read_snapshot; revocation_window_before_handoff_remains"}
    (output / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False))


if __name__ == "__main__":
    main()
