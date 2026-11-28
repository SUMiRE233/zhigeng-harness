"""Synthetic publication + link recovery demo; full evidence remains local."""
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
from byte_core.publication import SyntheticPublication, LocalPublicationRegistry


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    output = args.output.resolve()
    if not output.is_relative_to((ROOT / ".coordination/runtime").resolve()): raise ValueError("runtime output required")
    output.mkdir(parents=True, exist_ok=False)
    fixture = ROOT / "fixtures/knowledge-v0.3/source_documents.json"
    trusted = ROOT / "fixtures/knowledge-v0.3/trusted_sources.json"
    before = {str(p.relative_to(ROOT)): hashlib.sha256(p.read_bytes()).hexdigest() for p in (fixture, trusted)}
    doc = next(d for d in json.loads(fixture.read_text(encoding="utf8"))["documents"] if d["id"] == "A-INTRO")
    trust = json.loads(trusted.read_text(encoding="utf8"))["sources"]["A-INTRO"]
    base = {"source_key": {"namespace": "fixture-v0.3", "upstream_source_id": "A-INTRO"}, "document": doc, "read_scopes": ["A"], "trusted_source": trust, "ingested_at": doc["published_at"]}
    db = output / "publication.sqlite3"
    auth = {"principal_id": "synthetic-owner", "authenticated": True}
    now = "2026-12-03T14:00:00+08:00"
    cr, pr = LocalAuthorizationRegistry(), LocalPublicationRegistry()
    cr.set(auth["principal_id"], {"active": True, "read_scopes": ["A"], "confirmation_scopes": ["A"], "valid_from": "2026-11-01T00:00:00Z", "valid_to": None, "revision": "c1"})
    pr.set(auth["principal_id"], {"active": True, "projects": ["A"], "namespaces": ["synthetic-demo"], "read_scopes": ["A"], "grantable_read_scopes": ["A"], "valid_from": "2026-11-01T00:00:00Z", "valid_to": None, "revision": "p1"})
    operations = []
    def record(name, result):
        operations.append({"operation": name, "result": deepcopy(result)})
        (output / "operations.json").write_text(json.dumps(operations, ensure_ascii=False, indent=2), encoding="utf8")
        return result
    def command(id, target):
        item = deepcopy(base)
        item["source_key"] = {"namespace": "synthetic-demo", "upstream_source_id": target}
        item["document"]["published_at"] = item["ingested_at"] = "2026-12-03T13:00:00+08:00"
        return {"command_id": id, "event_id": "event", "source_item": item, "created_at": "2026-12-03T13:00:00+08:00"}
    with SourceStore(db) as sources:
        pending = PendingStore(sources)
        vid = sources.publish_batch([base])["versions"][0]["version_id"]
        issue = {"issue_id": "issue", "owner_id": auth["principal_id"], "question": "synthetic question", "gap": "synthetic gap", "required_confirmation_scopes": ["A"], "required_read_scopes": ["A"], "evidence_refs": [{"source_key": base["source_key"], "version_id": vid, "paragraph_id": "A-INTRO#p1"}], "created_at": "2026-12-01T12:00:00+08:00"}
        pending.create_pending(issue, current_principal_id=auth["principal_id"], current_read_scopes=["A"], now=now)
        writer = sqlite3.connect(str(db), isolation_level=None)
        try:
            intake = ConfirmationIntake(pending, cr, writer)
            intake.submit({"event_id": "event", "issue_id": "issue", "statement": "Explicit synthetic opinion", "occurred_at": "2026-12-03T11:00:00+08:00"}, auth_context=auth, now="2026-12-03T12:00:00+08:00")
            service = SyntheticPublication(sources, intake, pr)
            record("normal_intent", service.prepare_command(command("normal", "target"), auth_context=auth, now=now))
            normal = record("normal_publication", service.execute("normal", auth_context=auth, now=now))
            assert normal == {"status": "publication_linked"}
            service.prepare_command(command("collision", "target"), auth_context=auth, now=now)
            collision = record("collision_rejected", service.execute("collision", auth_context=auth, now=now))
            assert collision == {"status": "conflict"}
            service.prepare_command(command("recover", "target-recover"), auth_context=auth, now=now)
            sources.connection.executescript("CREATE TRIGGER demo_link_failure AFTER INSERT ON publication_links WHEN NEW.command_id='recover' BEGIN SELECT RAISE(ABORT,'synthetic fault'); END;")
            incomplete = record("source_committed_link_failed", service.execute("recover", auth_context=auth, now=now))
            assert incomplete["status"] == "incomplete"
            versions_before = sources.connection.execute("SELECT COUNT(*) FROM versions").fetchone()[0]
            sources.connection.execute("DROP TRIGGER demo_link_failure")
        finally: writer.close()
    with SourceStore(db) as sources:
        pending = PendingStore(sources)
        writer = sqlite3.connect(str(db), isolation_level=None)
        try:
            service = SyntheticPublication(sources, ConfirmationIntake(pending, cr, writer), pr)
            recovered = record("reopen_recover_receipt", service.execute("recover", auth_context=auth, now=now))
            assert recovered == {"status": "publication_linked"}
            record("repeat_link_unchanged", service.execute("recover", auth_context=auth, now=now))
            view = record("authorized_link_view", service.read_command("recover", auth_context=auth, now=now))
            assert view["receipt"]["replayed"] is True
            versions_after = sources.connection.execute("SELECT COUNT(*) FROM versions").fetchone()[0]
            assert versions_before == versions_after
            state = pending.read_pending("issue", current_principal_id=auth["principal_id"], current_read_scopes=["A"], now=now)["state"]
            links = sources.connection.execute("SELECT COUNT(*) FROM publication_links").fetchone()[0]
        finally: writer.close()
    after = {str(p.relative_to(ROOT)): hashlib.sha256(p.read_bytes()).hexdigest() for p in (fixture, trusted)}
    assert before == after and state == "pending"
    summary = {"scope": "synthetic_publication_component_test", "operation_count": len(operations), "normal": normal, "collision": collision, "after_link_failure": incomplete, "recovered": recovered, "versions_before_recovery": versions_before, "versions_after_recovery": versions_after, "link_count": links, "pending_state": state, "fixtures_unchanged": before == after, "not_run": ["real_business_approval", "C02_C03_end_to_end_resume"]}
    (output / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf8")
    print(json.dumps(summary, ensure_ascii=False))


if __name__ == "__main__": main()
