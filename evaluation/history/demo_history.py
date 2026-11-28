"""Synthetic local history permission demo. Runtime evidence stays ignored."""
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


def main():
    parser = argparse.ArgumentParser(description="Personal history permission component demo, no model calls")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    output = args.output.resolve()
    runtime = (ROOT / ".coordination/runtime").resolve()
    if not output.is_relative_to(runtime):
        raise ValueError("history demo database and full records must remain in ignored .coordination/runtime")
    output.mkdir(parents=True, exist_ok=False)
    files = [ROOT / "fixtures/knowledge-v0.3/source_documents.json", ROOT / "fixtures/knowledge-v0.3/trusted_sources.json"]
    before = {str(p.relative_to(ROOT)): hashlib.sha256(p.read_bytes()).hexdigest() for p in files}
    documents = {d["id"]: d for d in json.loads(files[0].read_text(encoding="utf-8"))["documents"]}
    registry = json.loads(files[1].read_text(encoding="utf-8"))["sources"]
    selected = []
    for id in ("A-INTRO", "B-INTRO"):
        doc = deepcopy(documents[id])
        selected.append({"source_key": {"namespace": "fixture-v0.3", "upstream_source_id": id}, "document": doc,
                         "read_scopes": [doc["project"]], "trusted_source": registry[id], "ingested_at": doc["published_at"]})
    operations = []
    def log(operation, result):
        operations.append({"operation": operation, "result": result})
        (output / "operations.json").write_text(json.dumps(operations, ensure_ascii=False, indent=2), encoding="utf-8")
        return result
    identity = {"current_principal_id": "synthetic-owner", "current_read_scopes": ["A", "B"], "now": "2026-12-03T12:00:00+08:00"}
    database = output / "history.sqlite3"
    with SourceStore(database) as source:
        versions = source.publish_batch(selected)["versions"]
        history = HistoryStore(source)
        records = []
        for i, (item, version) in enumerate(zip(selected, versions)):
            project = item["document"]["project"]
            record = {"record_id": "synthetic-" + project, "session_id": "synthetic-session", "owner_id": identity["current_principal_id"],
                      "question": f"synthetic-{project}-question", "answer": f"synthetic-{project}-answer",
                      "required_scopes": [project], "created_at": f"2026-12-03T11:0{i}:00+08:00",
                      "dependencies": [{"source_key": item["source_key"], "version_id": version["version_id"], "paragraph_id": item["document"]["id"] + "#p1"}], "parent_record_ids": []}
            records.append(record)
            assert log("store_" + project, history.append_record(record, **identity)) == {"status": "stored"}
        child = deepcopy(records[1])
        child.update(record_id="synthetic-child-of-A", question="synthetic-parent-dependent-question", answer="synthetic-parent-dependent-answer", created_at="2026-12-03T11:02:00+08:00", parent_record_ids=[records[0]["record_id"]])
        assert log("store_explicit_child", history.append_record(child, **identity)) == {"status": "stored"}
        assert log("same_record_retry", history.append_record(child, **identity)) == {"status": "unchanged"}
    with SourceStore(database) as source:
        history = HistoryStore(source)
        original = log("reopen_authorized_history", history.read_record(records[0]["record_id"], **identity))
        assert original["record"]["answer"] == records[0]["answer"]
        first = log("first_prepared", history.prepare_resume_context("synthetic-session", **identity))
        assert first["status"] == "prepared" and len(first["messages"]) == 6
        log("other_owner_denied", history.read_record(records[0]["record_id"], **{**identity, "current_principal_id": "other-owner"}))
        revoked = deepcopy(selected[0])
        revoked["read_scopes"] = ["restricted"]
        revoked["ingested_at"] = "2026-12-03T11:30:00+08:00"
        log("revoke_A_source", source.publish_batch([revoked]))
        assert log("A_history_unavailable", history.read_record(records[0]["record_id"], **identity)) == {"status": "unavailable"}
        assert log("child_unavailable", history.read_record(child["record_id"], **identity)) == {"status": "unavailable"}
        second = log("second_prepared_B_only", history.prepare_resume_context("synthetic-session", **identity))
        assert second == {"status": "prepared", "messages": [{"role": "user", "content": records[1]["question"]}, {"role": "assistant", "content": records[1]["answer"]}]}
        assert log("B_history_still_available", history.read_record(records[1]["record_id"], **identity))["status"] == "available"
    after = {str(p.relative_to(ROOT)): hashlib.sha256(p.read_bytes()).hexdigest() for p in files}
    assert before == after
    summary = {"scope": "history_permission_component_test", "operations": len(operations), "saved_records": 3,
               "first_prepared_message_count": len(first["messages"]), "after_revoke_message_count": len(second["messages"]),
               "owner_denied": True, "A_and_child_filtered": True, "B_preserved": True,
               "fixture_hashes_before": before, "fixture_hashes_after": after, "fixtures_unchanged": True,
               "end_to_end": {"C02": "not_run", "real_resume": "not_run"}, "prepared_is_not_resume": True}
    (output / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False))


if __name__ == "__main__":
    main()
