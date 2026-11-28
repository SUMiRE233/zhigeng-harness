"""Local pending issue persistence demo, with no confirmation or resume."""
import argparse
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
from byte_core.sources import SourceStore
from byte_core.pending import PendingStore


def main():
    parser = argparse.ArgumentParser(description="Synthetic pending issue component demo")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    output = args.output.resolve()
    if not output.is_relative_to((ROOT / ".coordination/runtime").resolve()):
        raise ValueError("database and full issue evidence must remain in ignored runtime")
    output.mkdir(parents=True, exist_ok=False)
    paths = [ROOT / "fixtures/knowledge-v0.3/source_documents.json", ROOT / "fixtures/knowledge-v0.3/trusted_sources.json"]
    hashes = lambda: {str(p.relative_to(ROOT)): hashlib.sha256(p.read_bytes()).hexdigest() for p in paths}
    before = hashes()
    docs = json.loads(paths[0].read_text(encoding="utf-8"))["documents"]
    trust = json.loads(paths[1].read_text(encoding="utf-8"))["sources"]
    doc = next(d for d in docs if d["id"] == "A-INTRO")
    source_input = {"source_key": {"namespace": "fixture-v0.3", "upstream_source_id": "A-INTRO"}, "document": doc,
                    "read_scopes": ["A"], "trusted_source": trust["A-INTRO"], "ingested_at": doc["published_at"]}
    events = []
    def record(name, result):
        events.append({"operation": name, "result": deepcopy(result)})
        (output / "operations.json").write_text(json.dumps(events, ensure_ascii=False, indent=2), encoding="utf-8")
        return result
    identity = {"current_principal_id": "synthetic-owner", "current_read_scopes": ["A"], "now": "2026-12-03T12:00:00+08:00"}
    database = output / "pending.sqlite3"
    with SourceStore(database) as sources:
        version = sources.publish_batch([source_input])["versions"][0]["version_id"]
        store = PendingStore(sources)
        issue = {"issue_id": "synthetic-issue", "owner_id": "synthetic-owner", "question": "Explicit synthetic original question",
                 "gap": "Explicit synthetic missing applicability evidence", "required_confirmation_scopes": ["A"],
                 "required_read_scopes": ["A"], "evidence_refs": [{"source_key": source_input["source_key"], "version_id": version, "paragraph_id": "A-INTRO#p1"}],
                 "created_at": "2026-12-01T12:00:00+08:00"}
        stored = record("create_pending", store.create_pending(issue, **identity))
        assert stored == {"status": "stored"}
        retry = record("same_content_retry", store.create_pending(issue, **identity))
        assert retry == {"status": "unchanged"}
        first = record("read_without_reply", store.read_pending(issue["issue_id"], **identity))
        assert first["state"] == "pending"
    with SourceStore(database) as sources:
        store = PendingStore(sources)
        reopened = record("reopened_without_reply", store.read_pending(issue["issue_id"], **identity))
        repeated = record("repeated_without_reply", store.read_pending(issue["issue_id"], **identity))
        assert reopened["record"] == issue and repeated["state"] == "pending"
        changed = {**issue, "gap": "different synthetic gap"}
        conflict = record("different_content_conflict", store.create_pending(changed, **identity))
        assert conflict == {"status": "conflict"}
        denied = record("other_owner_denied", store.read_pending(issue["issue_id"], **{**identity, "current_principal_id": "other-owner"}))
        assert denied == {"status": "unavailable"}
        revoked = deepcopy(source_input)
        revoked["read_scopes"] = ["restricted"]
        revoked["ingested_at"] = "2026-12-02T12:00:00+08:00"
        assert record("revoke_source_read", sources.publish_batch([revoked]))["status"] == "published"
        hidden = record("issue_after_revoke", store.read_pending(issue["issue_id"], **identity))
        assert hidden == {"status": "unavailable"}
    after = hashes()
    assert before == after
    summary = {"scope": "pending_issue_component_test", "operation_count": len(events), "create_status": stored["status"],
               "retry_status": retry["status"], "conflict_status": conflict["status"],
               "unanswered_states": [r["state"] for r in (first, reopened, repeated)],
               "other_owner_result": denied, "after_revoke_result": hidden,
               "fixture_hashes_before": before, "fixture_hashes_after": after, "fixtures_unchanged": before == after,
               "not_run": ["C02_confirmation_publication_resume", "C03_confirmation_branches", "real_model_call"]}
    (output / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False))


if __name__ == "__main__":
    main()
