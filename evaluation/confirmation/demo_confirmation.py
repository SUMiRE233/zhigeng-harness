"""Synthetic personal input receipt demo; never confirms or publishes policy."""
import argparse
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import sqlite3
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
from byte_core.sources import SourceStore
from byte_core.pending import PendingStore
from byte_core.confirmation import ConfirmationIntake, LocalAuthorizationRegistry


def main():
    parser = argparse.ArgumentParser(description="Local personal synthetic confirmation input demo")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    output = args.output.resolve()
    if not output.is_relative_to((ROOT / ".coordination/runtime").resolve()):
        raise ValueError("full input and database must remain in ignored runtime")
    output.mkdir(parents=True, exist_ok=False)
    paths = [ROOT / "fixtures/knowledge-v0.3/source_documents.json", ROOT / "fixtures/knowledge-v0.3/trusted_sources.json"]
    hashes = lambda: {str(p.relative_to(ROOT)): hashlib.sha256(p.read_bytes()).hexdigest() for p in paths}
    before = hashes()
    doc = next(d for d in json.loads(paths[0].read_text(encoding="utf-8"))["documents"] if d["id"] == "A-INTRO")
    trust = json.loads(paths[1].read_text(encoding="utf-8"))["sources"]["A-INTRO"]
    source_input = {"source_key": {"namespace": "fixture-v0.3", "upstream_source_id": "A-INTRO"}, "document": doc,
                    "read_scopes": ["A"], "trusted_source": trust, "ingested_at": doc["published_at"]}
    events = []
    def record(name, result):
        events.append({"operation": name, "result": deepcopy(result)})
        (output / "operations.json").write_text(json.dumps(events, ensure_ascii=False, indent=2), encoding="utf-8")
        return result
    database = output / "confirmation.sqlite3"
    now = "2026-12-03T12:00:00+08:00"
    auth = {"principal_id": "synthetic-owner", "authenticated": True}
    grant = {"active": True, "read_scopes": ["A"], "confirmation_scopes": [], "valid_from": "2026-11-20T00:00:00+08:00", "valid_to": None, "revision": "r1"}
    registry = LocalAuthorizationRegistry()
    registry.set(auth["principal_id"], grant)
    with SourceStore(database) as sources:
        version = sources.publish_batch([source_input])["versions"][0]["version_id"]
        pending = PendingStore(sources)
        issue = {"issue_id": "synthetic-issue", "owner_id": auth["principal_id"], "question": "Explicit synthetic question", "gap": "Explicit synthetic evidence gap",
                 "required_confirmation_scopes": ["confirm-A"], "required_read_scopes": ["A"], "evidence_refs": [{"source_key": source_input["source_key"], "version_id": version, "paragraph_id": "A-INTRO#p1"}], "created_at": "2026-12-01T12:00:00+08:00"}
        assert pending.create_pending(issue, current_principal_id=auth["principal_id"], current_read_scopes=["A"], now=now)["status"] == "stored"
        versions_before = sources.connection.execute("SELECT COUNT(*) FROM versions").fetchone()[0]
        event = {"event_id": "synthetic-input", "issue_id": issue["issue_id"], "statement": "Explicit SYNTHETIC supplemental opinion; not a business decision", "occurred_at": "2026-12-03T11:00:00+08:00"}
        writer = sqlite3.connect(str(database), isolation_level=None)
        try:
            service = ConfirmationIntake(pending, registry, writer)
            denied = record("owner_without_confirmation_authority", service.submit(event, auth_context=auth, now=now))
            assert denied == {"status": "unavailable"}
            registry.set(auth["principal_id"], {**grant, "confirmation_scopes": ["confirm-A"], "revision": "r2"})
            accepted = record("authorized_personal_input", service.submit(event, auth_context=auth, now=now))
            assert accepted == {"status": "input_recorded"}
            registry.set("other-principal", {**grant, "confirmation_scopes": ["confirm-A"], "revision": "other-r1"})
            other = record("other_principal_still_denied", service.submit(event, auth_context={"principal_id": "other-principal", "authenticated": True}, now=now))
            assert other == {"status": "unavailable"}
            registry.set(auth["principal_id"], {**grant, "confirmation_scopes": ["confirm-A"], "revision": "r3"})
            retried = record("new_revision_same_event_retry", service.submit({**event, "occurred_at": "2026-12-03T03:00:00Z"}, auth_context=auth, now="2026-12-03T13:00:00+08:00"))
            assert retried == {"status": "unchanged"}
        finally:
            writer.close()
    with SourceStore(database) as sources:
        pending = PendingStore(sources)
        writer = sqlite3.connect(str(database), isolation_level=None)
        try:
            service = ConfirmationIntake(pending, registry, writer)
            reopened = record("reopened_original_receipt", service.read_event(event["event_id"], auth_context=auth, now=now))
            assert reopened["record"]["authorization_revision"] == "r2" and reopened["record"]["received_at"] == now
            registry.set(auth["principal_id"], {**grant, "confirmation_scopes": [], "revision": "r4"})
            revoked = record("confirmation_revoked_retry_denied", service.submit(event, auth_context=auth, now=now))
            assert revoked == {"status": "unavailable"}
            historical = record("confirmation_revoked_history_readable", service.read_event(event["event_id"], auth_context=auth, now=now))
            assert historical["state"] == "input_recorded"
            registry.set(auth["principal_id"], {**grant, "read_scopes": [], "revision": "r5"})
            hidden = record("read_authority_revoked", service.read_event(event["event_id"], auth_context=auth, now=now))
            assert hidden == {"status": "unavailable"}
            issue_after = record("issue_still_pending", pending.read_pending(issue["issue_id"], current_principal_id=auth["principal_id"], current_read_scopes=["A"], now=now))
            assert issue_after["state"] == "pending"
            versions_after = sources.connection.execute("SELECT COUNT(*) FROM versions").fetchone()[0]
            count = writer.execute("SELECT COUNT(*) FROM confirmation_events").fetchone()[0]
            assert count == 1 and versions_before == versions_after
        finally:
            writer.close()
    after = hashes()
    assert before == after
    summary = {"scope": "confirmation_input_component_test", "operation_count": len(events), "without_confirmation_authority": denied,
               "authorized_submit": accepted, "other_principal_result": other, "retry_result": retried,
               "confirmation_revoked_retry": revoked, "historical_receipt_state": historical["state"], "read_revoked_result": hidden,
               "pending_state": issue_after["state"], "event_count": count, "source_versions_before": versions_before,
               "source_versions_after": versions_after, "fixtures_unchanged": before == after, "fixture_hashes_before": before, "fixture_hashes_after": after,
               "not_run": ["C02_real_confirmation_publication_resume", "C03_end_to_end", "real_model_call"]}
    (output / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False))


if __name__ == "__main__":
    main()
