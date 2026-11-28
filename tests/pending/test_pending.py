"""Offline immutable pending issue component tests."""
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

NOW = "2026-12-03T12:00:00+08:00"


class PendingTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.path = Path(self.temp.name) / "pending.sqlite3"
        self.sources = SourceStore(self.path)
        self.store = PendingStore(self.sources)
        docs = json.loads((ROOT / "fixtures/knowledge-v0.3/source_documents.json").read_text(encoding="utf-8"))["documents"]
        trust = json.loads((ROOT / "fixtures/knowledge-v0.3/trusted_sources.json").read_text(encoding="utf-8"))["sources"]
        self.items = {}
        for id in ("A-INTRO", "B-INTRO"):
            doc = next(d for d in docs if d["id"] == id)
            self.items[id] = {"source_key": {"namespace": "fixture-v0.3", "upstream_source_id": id}, "document": doc,
                              "read_scopes": [doc["project"]], "trusted_source": trust[id], "ingested_at": doc["published_at"]}
        result = self.sources.publish_batch(list(self.items.values()))
        self.versions = {v["source_key"]["upstream_source_id"]: v["version_id"] for v in result["versions"]}

    def tearDown(self):
        self.sources.close()
        self.temp.cleanup()

    def ref(self, id):
        return {"source_key": self.items[id]["source_key"], "version_id": self.versions[id], "paragraph_id": id + "#p1"}

    def record(self):
        return {"issue_id": "issue-sensitive", "owner_id": "owner-1", "question": "SYNTHETIC-QUESTION-SECRET",
                "gap": "SYNTHETIC-GAP-SECRET", "required_confirmation_scopes": ["confirm-A"], "required_read_scopes": ["A"],
                "evidence_refs": [self.ref("A-INTRO")], "created_at": "2026-12-01T12:00:00+08:00"}

    def create(self, value=None, principal="owner-1", scopes=None, now=NOW):
        return self.store.create_pending(value or self.record(), current_principal_id=principal, current_read_scopes=["A", "B"] if scopes is None else scopes, now=now)

    def read(self, id="issue-sensitive", principal="owner-1", scopes=None, now=NOW):
        return self.store.read_pending(id, current_principal_id=principal, current_read_scopes=["A", "B"] if scopes is None else scopes, now=now)

    def revoke(self, id="A-INTRO", store=None):
        changed = deepcopy(self.items[id])
        changed["read_scopes"] = ["restricted"]
        changed["ingested_at"] = "2026-12-02T12:00:00+08:00"
        self.assertEqual((store or self.sources).publish_batch([changed])["status"], "published")

    def test_persistence_normalized_retry_conflict_and_original_content(self):
        original = self.record()
        self.assertEqual(self.create(original), {"status": "stored"})
        retry = deepcopy(original)
        retry["created_at"] = "2026-12-01T04:00:00Z"
        retry["required_read_scopes"] *= 2
        retry["required_confirmation_scopes"] *= 2
        retry["evidence_refs"] *= 2
        self.assertEqual(self.create(retry), {"status": "unchanged"})
        retry["gap"] = "changed gap"
        self.assertEqual(self.create(retry), {"status": "conflict"})
        self.sources.close()
        self.sources = SourceStore(self.path)
        self.store = PendingStore(self.sources)
        self.assertEqual(self.read(), {"status": "available", "state": "pending", "record": original})

    def test_owner_identity_all_scopes_and_unknown_issue_do_not_leak(self):
        value = self.record()
        value["required_read_scopes"] = ["A", "B"]
        self.create(value)
        for principal, scopes in (("other", ["A", "B"]), (None, ["A", "B"]), ("", ["A", "B"]), ("owner-1", []), ("owner-1", ["A"]), ("owner-1", ["B"]), ("owner-1", ["unknown"])):
            result = self.read(principal=principal, scopes=scopes)
            self.assertEqual(result, {"status": "unavailable"})
            for marker in (value["issue_id"], value["question"], value["gap"], "A-INTRO", "confirm-A"):
                self.assertNotIn(marker, json.dumps(result))
        self.assertEqual(self.read(id="missing"), {"status": "unavailable"})

    def test_confirmation_scope_does_not_grant_read_or_publish(self):
        self.create()
        self.assertEqual(self.read(scopes=["confirm-A"]), {"status": "unavailable"})
        self.assertEqual(self.read(scopes=["A"])["state"], "pending")
        self.assertEqual(self.create({**self.record(), "issue_id": "other"}, scopes=["confirm-A"]), {"status": "unavailable"})

    def test_existing_issue_authorization_cannot_be_bypassed_by_new_declaration(self):
        original = self.record()
        original["required_read_scopes"] = ["A", "B"]
        self.create(original)
        self.assertEqual(self.create(self.record(), scopes=["A"]), {"status": "unavailable"})
        changed_owner = {**self.record(), "owner_id": "other"}
        self.assertEqual(self.create(changed_owner, principal="other"), {"status": "unavailable"})
        self.revoke()
        alternative = self.record()
        alternative.update(required_read_scopes=["B"], evidence_refs=[self.ref("B-INTRO")])
        self.assertEqual(self.create(alternative), {"status": "unavailable"})

    def test_unique_evidence_revoke_old_version_and_clock_rollback_fail_closed(self):
        self.create()
        self.revoke()
        for now in (NOW, "2026-12-01T12:00:00+08:00"):
            self.assertEqual(self.read(now=now), {"status": "unavailable"})
        self.assertEqual(self.create(), {"status": "unavailable"})

    def test_multi_evidence_any_one_revoke_hides_whole_issue(self):
        value = self.record()
        value["evidence_refs"].append(self.ref("B-INTRO"))
        self.create(value)
        self.revoke("B-INTRO")
        self.assertEqual(self.read(), {"status": "unavailable"})

    def test_invalid_references_cannot_create(self):
        for kind in ("source", "version", "paragraph"):
            value = self.record()
            if kind == "source": value["evidence_refs"][0]["source_key"]["upstream_source_id"] = "missing"
            if kind == "version": value["evidence_refs"][0]["version_id"] = self.versions["B-INTRO"]
            if kind == "paragraph": value["evidence_refs"][0]["paragraph_id"] = "missing"
            self.assertEqual(self.create(value), {"status": "unavailable"})
        self.assertEqual(self.sources.connection.execute("SELECT COUNT(*) FROM pending_issues").fetchone()[0], 0)

    def test_no_future_creation_or_backfill_before_publication_or_ingestion(self):
        for time in ("2026-12-04T12:00:00+08:00", "2026-11-19T12:00:00+08:00"):
            with self.assertRaises(ValueError): self.create({**self.record(), "created_at": time})
        changed = deepcopy(self.items["A-INTRO"])
        changed["trusted_source"]["confirmation_status"] = "pending"
        changed["ingested_at"] = "2026-12-02T12:00:00+08:00"
        version = self.sources.publish_batch([changed])["versions"][0]["version_id"]
        value = self.record()
        value["evidence_refs"][0]["version_id"] = version
        with self.assertRaisesRegex(ValueError, "evidence visibility"): self.create(value)
        value["created_at"] = "2026-12-02T04:00:00Z"  # exactly ingestion time
        self.assertEqual(self.create(value), {"status": "stored"})
        self.assertEqual(self.read(now="2026-12-02T11:59:59+08:00"), {"status": "unavailable"})

    def test_unknown_fields_completion_state_empty_collections_invalid_time_rejected(self):
        for key, value in (("state", "confirmed"), ("status", "resolved"), ("extra", "unknown"), ("created_at", "2026-12-01T12:00:00"),
                           ("required_read_scopes", []), ("required_confirmation_scopes", []), ("evidence_refs", []), ("question", ""), ("gap", "")):
            with self.subTest(key=key), self.assertRaises(ValueError): self.create({**self.record(), key: value})
        value = self.record()
        value["evidence_refs"][0]["extra"] = "unknown"
        with self.assertRaises(ValueError): self.create(value)

    def test_failed_write_and_read_error_do_not_return_partial_records(self):
        self.sources.connection.executescript("CREATE TRIGGER pending_test_fault AFTER INSERT ON pending_issues BEGIN SELECT RAISE(ABORT,'synthetic fault'); END;")
        with self.assertRaises(sqlite3.IntegrityError): self.create()
        self.assertEqual(self.sources.connection.execute("SELECT COUNT(*) FROM pending_issues").fetchone()[0], 0)
        self.assertFalse(self.sources.connection.in_transaction)
        self.sources.connection.execute("DROP TRIGGER pending_test_fault")
        value = self.record()
        value["evidence_refs"].append(self.ref("B-INTRO"))
        self.create(value)
        original = self.sources.read_paragraph
        calls = 0
        def broken(*args, **kwargs):
            nonlocal calls
            calls += 1
            if calls == 2: raise sqlite3.OperationalError("synthetic failure")
            return original(*args, **kwargs)
        with patch.object(self.sources, "read_paragraph", broken), self.assertRaises(sqlite3.OperationalError): self.read()
        self.assertFalse(self.sources.connection.in_transaction)

    def test_no_reply_repeated_reads_reopen_pending_copies_do_not_mutate(self):
        before_versions = self.sources.connection.execute("SELECT COUNT(*) FROM versions").fetchone()[0]
        self.create()
        result = self.read()
        result["record"]["gap"] = "caller mutation"
        result["record"]["required_read_scopes"].clear()
        for _ in range(3):
            found = self.read()
            self.assertEqual(found["state"], "pending")
            self.assertEqual(found["record"]["gap"], self.record()["gap"])
        self.sources.close()
        self.sources = SourceStore(self.path)
        self.store = PendingStore(self.sources)
        self.assertEqual(self.read()["state"], "pending")
        self.assertEqual(self.sources.connection.execute("SELECT COUNT(*) FROM versions").fetchone()[0], before_versions)
        for sql in ("UPDATE pending_issues SET owner_id='other'", "DELETE FROM pending_issues"):
            with self.assertRaises(sqlite3.IntegrityError): self.sources.connection.execute(sql)

    def test_single_read_snapshot_new_call_adopts_revoke_and_outer_tx_rejected(self):
        self.sources.connection.execute("PRAGMA journal_mode=WAL")
        value = self.record()
        value["evidence_refs"].append(self.ref("B-INTRO"))
        self.create(value)
        original = self.sources.read_paragraph
        with SourceStore(self.path) as writer:
            count = 0
            def wrapped(*args, **kwargs):
                nonlocal count
                self.assertTrue(self.sources.connection.in_transaction)
                result = original(*args, **kwargs)
                count += 1
                if count == 1: self.revoke("B-INTRO", store=writer)
                return result
            with patch.object(self.sources, "read_paragraph", wrapped):
                self.assertEqual(self.read()["state"], "pending")
            self.assertEqual(count, 2)
            self.assertFalse(self.sources.connection.in_transaction)
            self.assertEqual(self.read(), {"status": "unavailable"})
        self.sources.connection.execute("BEGIN")
        with self.assertRaises(RuntimeError): self.read()
        with self.assertRaises(RuntimeError): self.create()
        self.sources.connection.execute("ROLLBACK")


if __name__ == "__main__":
    unittest.main()
