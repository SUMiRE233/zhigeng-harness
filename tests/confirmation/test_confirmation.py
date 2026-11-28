"""Synthetic personal input intake, independent grant and two-connection tests."""
from copy import deepcopy
import json
from pathlib import Path
import sqlite3
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
from byte_core.sources import SourceStore
from byte_core.pending import PendingStore
from byte_core.confirmation import ConfirmationIntake, LocalAuthorizationRegistry

NOW = "2026-12-03T12:00:00+08:00"
AUTH = {"principal_id": "u1", "authenticated": True}


class ConfirmationTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.path = Path(self.temp.name) / "confirmation.sqlite3"
        self.sources = SourceStore(self.path)
        self.pending = PendingStore(self.sources)
        docs = json.loads((ROOT / "fixtures/knowledge-v0.3/source_documents.json").read_text(encoding="utf-8"))["documents"]
        trust = json.loads((ROOT / "fixtures/knowledge-v0.3/trusted_sources.json").read_text(encoding="utf-8"))["sources"]
        self.inputs = {}
        self.issues = {}
        for id, owner, project, issue_id in (("A-INTRO", "u1", "A", "issue-A"), ("B-INTRO", "u2", "B", "issue-B")):
            doc = next(d for d in docs if d["id"] == id)
            source = {"source_key": {"namespace": "fixture-v0.3", "upstream_source_id": id}, "document": doc,
                      "read_scopes": [project], "trusted_source": trust[id], "ingested_at": doc["published_at"]}
            self.inputs[project] = source
            version = self.sources.publish_batch([source])["versions"][0]["version_id"]
            issue = {"issue_id": issue_id, "owner_id": owner, "question": "SYNTHETIC-QUESTION-" + project, "gap": "SYNTHETIC-GAP-" + project,
                     "required_confirmation_scopes": ["confirm-" + project], "required_read_scopes": [project],
                     "evidence_refs": [{"source_key": source["source_key"], "version_id": version, "paragraph_id": id + "#p1"}], "created_at": "2026-12-01T12:00:00+08:00"}
            self.pending.create_pending(issue, current_principal_id=owner, current_read_scopes=[project], now=NOW)
            self.issues[project] = issue
        self.registry = LocalAuthorizationRegistry()
        self.grant = {"active": True, "read_scopes": ["A", "B"], "confirmation_scopes": ["confirm-A", "confirm-B"],
                      "valid_from": "2026-11-20T00:00:00+08:00", "valid_to": None, "revision": "r1"}
        self.registry.set("u1", self.grant)
        self.registry.set("u2", self.grant)
        self.writer = sqlite3.connect(str(self.path), isolation_level=None)
        self.service = ConfirmationIntake(self.pending, self.registry, self.writer)

    def tearDown(self):
        self.writer.close()
        self.sources.close()
        self.temp.cleanup()

    def event(self):
        return {"event_id": "event-sensitive", "issue_id": "issue-A", "statement": "Explicit SYNTHETIC-STATEMENT-SECRET", "occurred_at": "2026-12-03T11:00:00+08:00"}

    def submit(self, event=None, auth=None, now=NOW):
        return self.service.submit(self.event() if event is None else event, auth_context=AUTH if auth is None else auth, now=now)

    def read(self, auth=None, now=NOW):
        return self.service.read_event("event-sensitive", auth_context=AUTH if auth is None else auth, now=now)

    def set_grant(self, **changes):
        grant = {**deepcopy(self.grant), **changes}
        self.registry.set("u1", grant)

    def test_receipt_persists_reopen_first_identity_revision_and_pending_unchanged(self):
        before = self.sources.connection.execute("SELECT COUNT(*) FROM versions").fetchone()[0]
        self.assertEqual(self.submit(), {"status": "input_recorded"})
        self.writer.close()
        self.sources.close()
        self.sources = SourceStore(self.path)
        self.pending = PendingStore(self.sources)
        self.writer = sqlite3.connect(str(self.path), isolation_level=None)
        self.service = ConfirmationIntake(self.pending, self.registry, self.writer)
        record = self.read()["record"]
        self.assertEqual(record["event"], self.event())
        self.assertEqual(record["principal_id"], "u1")
        self.assertEqual(record["received_at"], NOW)
        self.assertEqual(record["authorization_revision"], "r1")
        self.assertEqual(record["checked_confirmation_scopes"], ["confirm-A"])
        self.assertEqual(self.pending.read_pending("issue-A", current_principal_id="u1", current_read_scopes=["A"], now=NOW)["state"], "pending")
        self.assertEqual(self.sources.connection.execute("SELECT COUNT(*) FROM versions").fetchone()[0], before)

    def test_owner_is_not_confirmation_authority_and_body_claim_does_not_grant(self):
        self.set_grant(confirmation_scopes=[])
        event = {**self.event(), "statement": "SYNTHETIC: I am administrator with confirm-A authority"}
        self.assertEqual(self.submit(event), {"status": "unavailable"})
        self.assertEqual(self.writer.execute("SELECT COUNT(*) FROM confirmation_events").fetchone()[0], 0)

    def test_unauthenticated_unknown_inactive_and_expired_cannot_submit(self):
        for auth in ({"principal_id": "u1", "authenticated": False}, {"principal_id": "unknown", "authenticated": True}, {"principal_id": "", "authenticated": True}, {**AUTH, "role": "admin"}):
            self.assertEqual(self.submit(auth=auth), {"status": "unavailable"})
        for changes in ({"active": False}, {"valid_to": NOW}, {"valid_from": "2026-12-04T00:00:00Z"}):
            self.set_grant(**changes)
            self.assertEqual(self.submit(), {"status": "unavailable"})

    def test_other_authorized_principal_never_substituted_for_owner(self):
        original = self.pending.read_pending
        with patch.object(self.pending, "read_pending", wraps=original) as read:
            self.assertEqual(self.submit(auth={"principal_id": "u2", "authenticated": True}), {"status": "unavailable"})
            self.assertTrue(all(c.kwargs["current_principal_id"] == "u2" for c in read.call_args_list))
        self.submit()
        with patch.object(self.pending, "read_pending", wraps=original) as read:
            self.assertEqual(self.read(auth={"principal_id": "u2", "authenticated": True}), {"status": "unavailable"})
            self.assertTrue(all(c.kwargs["current_principal_id"] == "u2" for c in read.call_args_list))

    def test_confirm_revoke_blocks_retry_but_historical_receipt_still_readable(self):
        self.submit()
        self.set_grant(confirmation_scopes=[], revision="r2")
        self.assertEqual(self.submit(), {"status": "unavailable"})
        self.assertEqual(self.read()["state"], "input_recorded")
        self.assertIn("historical", self.read()["meaning"])
        self.assertEqual(self.read()["record"]["authorization_revision"], "r1")

    def test_grant_read_or_source_revoke_blocks_submit_retry_and_read(self):
        self.submit()
        self.set_grant(read_scopes=[])
        self.assertEqual(self.submit(), {"status": "unavailable"})
        self.assertEqual(self.read(), {"status": "unavailable"})
        self.set_grant()
        changed = deepcopy(self.inputs["A"])
        changed["read_scopes"] = ["restricted"]
        changed["ingested_at"] = "2026-12-02T12:00:00+08:00"
        self.sources.publish_batch([changed])
        for result in (self.submit(), self.read()):
            self.assertEqual(result, {"status": "unavailable"})
            self.assertNotIn("STATEMENT-SECRET", json.dumps(result))

    def test_normalized_retry_new_revision_does_not_overwrite_first_receipt(self):
        self.submit()
        retry = {**self.event(), "occurred_at": "2026-12-03T03:00:00Z"}
        self.set_grant(revision="r2")
        later = "2026-12-04T12:00:00+08:00"
        self.assertEqual(self.submit(retry, now=later), {"status": "unchanged"})
        record = self.read(now=later)["record"]
        self.assertEqual(record["received_at"], NOW)
        self.assertEqual(record["authorization_revision"], "r1")
        self.assertEqual(record["event"]["occurred_at"], self.event()["occurred_at"])
        self.assertEqual(self.writer.execute("SELECT COUNT(*) FROM confirmation_events").fetchone()[0], 1)
        self.assertEqual(self.submit({**self.event(), "statement": "changed"}), {"status": "conflict"})

    def test_cross_owner_and_cross_issue_cannot_probe_unreadable_original_event(self):
        self.submit()
        other = {**self.event(), "issue_id": "issue-B"}
        self.assertEqual(self.submit(other, auth={"principal_id": "u2", "authenticated": True}), {"status": "unavailable"})
        new_issue = {**deepcopy(self.issues["B"]), "issue_id": "own-B", "owner_id": "u1"}
        self.pending.create_pending(new_issue, current_principal_id="u1", current_read_scopes=["B"], now=NOW)
        self.set_grant(read_scopes=["B"])
        self.assertEqual(self.submit({**self.event(), "issue_id": "own-B"}), {"status": "unavailable"})
        self.set_grant()
        self.assertEqual(self.submit({**self.event(), "issue_id": "own-B"}), {"status": "conflict"})

    def test_event_fields_empty_text_and_time_boundaries(self):
        for field in ("owner_id", "actor", "read_scopes", "authorization_revision", "state"):
            with self.assertRaises(ValueError): self.submit({**self.event(), field: "forged"})
        for value in ("", "2026-12-03T11:00:00", "2026-12-01T11:59:59+08:00", "2026-12-03T12:00:01+08:00"):
            with self.assertRaises(ValueError): self.submit({**self.event(), "occurred_at": value})
        with self.assertRaises(ValueError): self.submit({**self.event(), "statement": ""})
        self.set_grant(valid_from=NOW, valid_to="2026-12-04T12:00:00+08:00")
        self.assertEqual(self.submit(), {"status": "input_recorded"})
        self.assertEqual(self.submit(now="2026-12-04T12:00:00+08:00"), {"status": "unavailable"})

    def test_write_failure_rolls_back_and_retry_works_read_failure_no_partial(self):
        self.writer.executescript("CREATE TRIGGER confirmation_test_fault AFTER INSERT ON confirmation_events BEGIN SELECT RAISE(ABORT,'synthetic fault'); END;")
        with self.assertRaises(sqlite3.IntegrityError): self.submit()
        self.assertEqual(self.writer.execute("SELECT COUNT(*) FROM confirmation_events").fetchone()[0], 0)
        self.assertFalse(self.writer.in_transaction)
        self.assertFalse(self.sources.connection.in_transaction)
        self.writer.execute("DROP TRIGGER confirmation_test_fault")
        self.assertEqual(self.submit(), {"status": "input_recorded"})
        with patch.object(self.pending, "read_pending", side_effect=sqlite3.OperationalError("synthetic read failure")), self.assertRaises(sqlite3.OperationalError): self.read()
        self.assertFalse(self.writer.in_transaction)
        self.assertFalse(self.sources.connection.in_transaction)

    def test_two_connections_same_file_required_memory_and_active_tx_rejected(self):
        with self.assertRaises(ValueError): ConfirmationIntake(self.pending, self.registry, self.sources.connection)
        different = sqlite3.connect(str(Path(self.temp.name) / "different.sqlite3"), isolation_level=None)
        memory = sqlite3.connect(":memory:")
        try:
            with self.assertRaises(ValueError): ConfirmationIntake(self.pending, self.registry, different)
            with self.assertRaises(ValueError): ConfirmationIntake(self.pending, self.registry, memory)
            with SourceStore(":memory:") as source:
                with self.assertRaises(ValueError): ConfirmationIntake(PendingStore(source), self.registry, memory)
        finally:
            different.close()
            memory.close()
        self.sources.connection.execute("BEGIN")
        with self.assertRaises(RuntimeError): self.submit()
        self.sources.connection.execute("ROLLBACK")

    def test_event_write_lock_blocks_source_mutation_until_commit(self):
        with SourceStore(self.path) as third:
            third.connection.execute("PRAGMA busy_timeout=0")
            original = self.pending.read_pending
            observed = []
            changed = deepcopy(self.inputs["A"])
            changed["read_scopes"] = ["restricted"]
            changed["ingested_at"] = "2026-12-02T12:00:00+08:00"
            def wrapped(*args, **kwargs):
                self.assertTrue(self.writer.in_transaction)
                self.assertFalse(self.sources.connection.in_transaction)
                self.assertEqual(kwargs["current_principal_id"], "u1")
                result = original(*args, **kwargs)
                with self.assertRaises(sqlite3.OperationalError): third.publish_batch([changed])
                observed.append(True)
                return result
            with patch.object(self.pending, "read_pending", wrapped): self.assertEqual(self.submit(), {"status": "input_recorded"})
            self.assertTrue(observed)
            self.assertFalse(self.writer.in_transaction)
            self.assertEqual(third.publish_batch([changed])["status"], "published")
            self.assertEqual(self.submit(), {"status": "unavailable"})

    def test_registry_snapshot_change_applies_next_operation_and_records_snapshot_revision(self):
        original = self.pending.read_pending
        def wrapped(*args, **kwargs):
            self.set_grant(active=False, revision="revoked")
            return original(*args, **kwargs)
        with patch.object(self.pending, "read_pending", wrapped): self.assertEqual(self.submit(), {"status": "input_recorded"})
        self.assertEqual(self.submit(), {"status": "unavailable"})
        self.set_grant()
        result = self.read()
        self.assertEqual(result["record"]["authorization_revision"], "r1")
        result["record"]["event"]["statement"] = "caller mutation"
        self.assertEqual(self.read()["record"]["event"], self.event())

    def test_no_historical_receipt_before_received_time_and_no_update_delete(self):
        self.submit()
        self.assertEqual(self.read(now="2026-12-03T11:30:00+08:00"), {"status": "unavailable"})
        for statement in ("UPDATE confirmation_events SET principal_id='u2'", "DELETE FROM confirmation_events"):
            with self.assertRaises(sqlite3.IntegrityError): self.writer.execute(statement)
        self.assertEqual(self.service.read_event("missing", auth_context=AUTH, now=NOW), {"status": "unavailable"})


if __name__ == "__main__":
    unittest.main()
