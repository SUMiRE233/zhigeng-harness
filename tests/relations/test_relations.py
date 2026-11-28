"""Explicit relation component tests; no Gold or semantic assertion judging."""
from copy import deepcopy
import hashlib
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
from byte_core.relations import RelationStore

NOW = "2026-12-03T12:00:00+08:00"
QUERY = {"project": "A", "industry": "家居", "region": "上海", "action": "申请"}
EMPTY = {"status": "available", "relations": [], "checks": []}


class RelationTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.path = Path(self.temp.name) / "relations.sqlite3"
        self.sources = SourceStore(self.path)
        self.store = RelationStore(self.sources)
        docs = json.loads((ROOT / "fixtures/knowledge-v0.3/source_documents.json").read_text(encoding="utf-8"))["documents"]
        trust = json.loads((ROOT / "fixtures/knowledge-v0.3/trusted_sources.json").read_text(encoding="utf-8"))["sources"]
        self.items = {}
        for id in ("A-INTRO", "A-LIMIT-1", "B-INTRO", "A-CHANNEL", "A-UPLOAD"):
            doc = next(d for d in docs if d["id"] == id)
            self.items[id] = {"source_key": {"namespace": "fixture-v0.3", "upstream_source_id": id}, "document": doc,
                              "read_scopes": [doc["project"]], "trusted_source": trust[id], "ingested_at": doc["published_at"]}
        result = self.sources.publish_batch(list(self.items.values()))
        self.versions = {v["source_key"]["upstream_source_id"]: v["version_id"] for v in result["versions"]}

    def tearDown(self):
        self.sources.close()
        self.temp.cleanup()

    def ref(self, id, paragraph=1):
        return {"source_key": self.items[id]["source_key"], "version_id": self.versions[id], "paragraph_id": f"{id}#p{paragraph}"}

    def relation(self, id="R-SECRET"):
        return {"relation_id": id, "from_ref": self.ref("A-INTRO"), "to_ref": self.ref("A-LIMIT-1"),
                "evidence_refs": [self.ref("A-LIMIT-1"), self.ref("B-INTRO")], "relation_type": "supplements", "state": "established",
                "scope": {"project": "A", "industries": ["家居"], "regions": ["上海"], "actions": ["申请"]},
                "valid_from": "2026-11-30T00:00:00+08:00", "valid_to": "2026-12-02T00:00:00+08:00",
                "recorded_at": "2026-12-01T12:00:00+08:00", "required_scopes": ["A"], "rationale": "SYNTHETIC-RELATION-SECRET"}

    def register(self, value=None, scopes=None, now=NOW):
        return self.store.register_relation(value or self.relation(), current_read_scopes=["A", "B", "private"] if scopes is None else scopes, now=now)

    def expand(self, seed=None, scopes=None, now=NOW, target=NOW, query=None):
        return self.store.expand_one_hop(seed or self.ref("A-INTRO"), query_scope=QUERY if query is None else query,
                                         target_time=target, current_read_scopes=["A", "B", "private"] if scopes is None else scopes, now=now)

    def revoke(self, id, store=None):
        item = deepcopy(self.items[id])
        item["read_scopes"] = ["restricted"]
        item["ingested_at"] = "2026-12-02T12:00:00+08:00"
        self.assertEqual((store or self.sources).publish_batch([item])["status"], "published")

    def test_old_seed_expands_independent_notice_persists_original_versions(self):
        self.assertEqual(self.register(), {"status": "stored"})
        self.sources.close()
        self.sources = SourceStore(self.path)
        self.store = RelationStore(self.sources)
        result = self.expand()
        entry = result["relations"][0]
        self.assertEqual(entry["to"]["ref"], self.ref("A-LIMIT-1"))
        self.assertEqual(entry["to"]["source"]["paragraph"], self.items["A-LIMIT-1"]["document"]["paragraphs"][0])
        self.assertEqual(len(entry["evidence"]), 2)

    def test_exact_direction_version_paragraph_and_no_recursion(self):
        self.register()
        onward = self.relation("onward")
        onward.update(from_ref=self.ref("A-LIMIT-1"), to_ref=self.ref("A-CHANNEL"), evidence_refs=[self.ref("A-CHANNEL")])
        self.register(onward)
        self.assertEqual([r["relation"]["relation_id"] for r in self.expand()["relations"]], ["R-SECRET"])
        self.assertEqual(self.expand(seed=self.ref("A-CHANNEL")), EMPTY)
        self.assertEqual(self.expand(seed=self.ref("A-INTRO", 2)), EMPTY)
        wrong = self.ref("A-INTRO")
        wrong["version_id"] = self.versions["A-CHANNEL"]
        self.assertEqual(self.expand(seed=wrong), {"status": "unavailable"})

    def test_same_body_different_source_not_merged(self):
        record = self.relation()
        record.update(from_ref=self.ref("A-CHANNEL"), to_ref=self.ref("A-INTRO"), evidence_refs=[self.ref("A-INTRO")])
        self.register(record)
        self.assertEqual(self.items["A-CHANNEL"]["document"]["content_sha256"], self.items["A-UPLOAD"]["document"]["content_sha256"])
        self.assertEqual(self.expand(seed=self.ref("A-UPLOAD")), EMPTY)
        self.assertEqual(len(self.expand(seed=self.ref("A-CHANNEL"))["relations"]), 1)

    def test_normalized_retry_conflict_and_immutable_original_times(self):
        original = self.relation()
        self.register(original)
        retry = deepcopy(original)
        retry["required_scopes"] *= 2
        retry["evidence_refs"] = list(reversed(retry["evidence_refs"])) * 2
        retry["valid_from"] = "2026-11-29T16:00:00Z"
        retry["valid_to"] = "2026-12-01T16:00:00Z"
        retry["recorded_at"] = "2026-12-01T04:00:00Z"
        self.assertEqual(self.register(retry), {"status": "unchanged"})
        retry["rationale"] = "different"
        self.assertEqual(self.register(retry), {"status": "conflict"})
        self.assertEqual(self.expand()["relations"][0]["relation"]["recorded_at"], original["recorded_at"])
        self.assertEqual(self.sources.connection.execute("SELECT COUNT(*) FROM relation_records").fetchone()[0], 1)
        for sql in ("UPDATE relation_records SET record_json='{}'", "DELETE FROM relation_records"):
            with self.assertRaises(sqlite3.IntegrityError): self.sources.connection.execute(sql)

    def test_existing_id_cannot_bypass_original_relation_authorization(self):
        old = self.relation()
        old["required_scopes"] = ["A", "private"]
        self.register(old)
        narrow = self.relation()
        self.assertEqual(self.register(narrow, scopes=["A", "B"]), {"status": "unavailable"})
        self.assertEqual(self.register(old, scopes=["A", "B"]), {"status": "unavailable"})
        self.assertEqual(self.expand(scopes=["A", "B"]), EMPTY)

    def test_seed_target_and_third_evidence_revoke_hide_complete_assertion(self):
        for id in ("A-LIMIT-1", "B-INTRO", "A-INTRO"):
            # Each branch uses a fresh source scope restore via a later event.
            record = self.relation("hidden-" + id)
            self.register(record)
            self.revoke(id)
            result = self.expand()
            self.assertEqual(result, {"status": "unavailable"} if id == "A-INTRO" else EMPTY)
            for marker in (record["relation_id"], record["rationale"], "A-LIMIT-1", "B-INTRO"):
                self.assertNotIn(marker, json.dumps(result, ensure_ascii=False))
            restored = deepcopy(self.items[id])
            restored["ingested_at"] = "2026-12-02T13:00:00+08:00"
            self.sources.publish_batch([restored])

    def test_pending_own_authority_and_third_evidence_are_checked(self):
        pending = self.relation("pending-secret")
        pending.update(state="pending", to_ref=self.ref("B-INTRO"), required_scopes=["A", "private"])
        self.register(pending)
        self.assertEqual(self.expand(scopes=["A", "B"]), EMPTY)
        result = self.expand()
        self.assertEqual(result["relations"], [])
        self.assertTrue(result["checks"][0]["needs_confirmation"])
        self.revoke("B-INTRO")
        self.assertEqual(self.expand(), EMPTY)

    def test_exact_scope_all_dimensions_null_and_scope_out_pending(self):
        self.register()
        for field, other in (("project", "B"), ("industry", "服饰"), ("region", "浙江"), ("action", "投放")):
            self.assertEqual(self.expand(query={**QUERY, field: other}), EMPTY)
        broad = self.relation("broad")
        broad["scope"].update(industries=None, regions=None, actions=None)
        broad.update(state="pending", to_ref=self.ref("B-INTRO"))
        self.register(broad)
        self.assertEqual(len(self.expand(query={**QUERY, "industry": "other", "region": "other", "action": "other"})["checks"]), 1)
        self.assertEqual(self.expand(query={**QUERY, "project": "B"}), EMPTY)

    def test_half_open_interval_future_start_end_expired_and_timezone(self):
        self.register()
        cases = (("2026-11-29T23:59:59+08:00", "future"), ("2026-11-29T16:00:00Z", "within_interval"),
                 ("2026-12-01T23:59:59+08:00", "within_interval"), ("2026-12-01T16:00:00Z", "expired"), (NOW, "expired"))
        for target, expected in cases:
            self.assertEqual(self.expand(target=target)["relations"][0]["temporal_status"], expected)
        record = self.relation("no-end")
        record["valid_to"] = None
        self.register(record)
        self.assertEqual(next(r for r in self.expand(target="2030-01-01T00:00:00Z")["relations"] if r["relation"]["relation_id"] == "no-end")["temporal_status"], "within_interval")

    def test_now_visibility_not_target_time_and_no_backdated_registration(self):
        self.register()
        self.assertEqual(self.expand(now="2026-11-27T12:00:00+08:00", target="2030-01-01T00:00:00Z"), EMPTY)
        self.assertEqual(self.expand(now="2026-11-30T12:00:00+08:00", target=NOW), EMPTY)  # relation not recorded yet
        bad = self.relation("backdated")
        bad["recorded_at"] = "2026-11-27T12:00:00+08:00"
        with self.assertRaisesRegex(ValueError, "reference visibility"): self.register(bad)
        later = deepcopy(self.items["A-LIMIT-1"])
        later["ingested_at"] = "2026-12-02T11:00:00+08:00"
        version = self.sources.publish_batch([{**later, "trusted_source": {**later["trusted_source"], "confirmation_status": "pending"}}])["versions"][0]["version_id"]
        late_ref = self.relation("late-ingestion")
        late_ref["to_ref"]["version_id"] = version
        with self.assertRaisesRegex(ValueError, "reference visibility"): self.register(late_ref)
        self.revoke("B-INTRO")
        self.assertEqual(self.expand(target="2026-11-20T12:00:00+08:00"), EMPTY)

    def test_future_published_and_future_ingested_sources_remain_hidden(self):
        self.register()
        # Directly register only after all references visible; then query earlier now.
        late = deepcopy(self.items["B-INTRO"])
        late["trusted_source"]["confirmation_status"] = "pending"
        late["ingested_at"] = "2026-12-02T11:00:00+08:00"
        version = self.sources.publish_batch([late])["versions"][0]["version_id"]
        record = self.relation("later")
        record["recorded_at"] = "2026-12-02T12:00:00+08:00"
        record["evidence_refs"] = [{**self.ref("B-INTRO"), "version_id": version}]
        self.register(record)
        self.assertEqual(self.expand(now="2026-12-02T10:00:00+08:00", target="2030-01-01T00:00:00Z"), EMPTY)

    def test_missing_mismatched_and_unreadable_refs_cannot_register(self):
        for kind in ("source", "version", "paragraph", "third"):
            record = self.relation(kind)
            if kind == "source": record["to_ref"]["source_key"]["upstream_source_id"] = "missing"
            if kind == "version": record["to_ref"]["version_id"] = self.versions["A-INTRO"]
            if kind == "paragraph": record["to_ref"]["paragraph_id"] = "wrong"
            scopes = ["A"] if kind == "third" else None
            self.assertEqual(self.register(record, scopes=scopes), {"status": "unavailable"})
        self.assertEqual(self.sources.connection.execute("SELECT COUNT(*) FROM relation_records").fetchone()[0], 0)

    def test_unknown_fields_empty_sets_invalid_states_and_times_rejected(self):
        for key, value in (("extra", 1), ("state", "approved"), ("relation_type", "automatically_replaces"), ("evidence_refs", []), ("required_scopes", []), ("rationale", ""), ("valid_from", "2026-11-30T00:00:00"), ("valid_to", "2026-11-30T00:00:00+08:00"), ("recorded_at", "2030-01-01T00:00:00Z")):
            record = self.relation()
            record[key] = value
            with self.subTest(key=key), self.assertRaises(ValueError): self.register(record)
        for value in ([], "all"):
            record = self.relation()
            record["scope"]["industries"] = value
            with self.assertRaises(ValueError): self.register(record)
        record = self.relation()
        del record["scope"]["regions"]
        with self.assertRaises(ValueError): self.register(record)
        with self.assertRaises(ValueError): self.expand(query={"project": "A"})

    def test_write_fault_and_read_exception_release_transaction_no_partial_output(self):
        self.sources.connection.executescript("CREATE TRIGGER relation_test_fault AFTER INSERT ON relation_records BEGIN SELECT RAISE(ABORT,'synthetic write failure'); END;")
        with self.assertRaises(sqlite3.IntegrityError): self.register()
        self.assertEqual(self.sources.connection.execute("SELECT COUNT(*) FROM relation_records").fetchone()[0], 0)
        self.sources.connection.execute("DROP TRIGGER relation_test_fault")
        self.register()
        second = self.relation("second")
        second["evidence_refs"] = [self.ref("A-CHANNEL")]
        self.register(second)
        original = self.sources.read_paragraph
        calls = 0
        def failing(*args, **kwargs):
            nonlocal calls
            calls += 1
            if calls == 4: raise sqlite3.OperationalError("synthetic read failure after first complete relation")
            return original(*args, **kwargs)
        with patch.object(self.sources, "read_paragraph", failing), self.assertRaises(sqlite3.OperationalError): self.expand()
        self.assertFalse(self.sources.connection.in_transaction)

    def test_original_version_retained_multiple_assertions_stable_no_winner(self):
        for id, kind in (("z", "replaces"), ("a", "conflicts")):
            record = self.relation(id)
            record["relation_type"] = kind
            self.register(record)
        changed = deepcopy(self.items["A-LIMIT-1"])
        changed["document"]["paragraphs"][0]["text"] = "synthetic newer source text"
        changed["document"]["content_sha256"] = hashlib.sha256("\n".join(p["text"] for p in changed["document"]["paragraphs"]).encode()).hexdigest()
        changed["ingested_at"] = "2026-12-02T12:00:00+08:00"
        self.sources.publish_batch([changed])
        result = self.expand()
        self.assertEqual([r["relation"]["relation_id"] for r in result["relations"]], ["a", "z"])
        self.assertEqual(result["relations"][0]["to"]["source"]["paragraph"], self.items["A-LIMIT-1"]["document"]["paragraphs"][0])
        self.assertEqual(result["relations"][0]["to"]["ref"]["version_id"], self.versions["A-LIMIT-1"])
        self.assertIn("from", result["relations"][1])

    def test_single_read_snapshot_then_next_call_adopts_revocation(self):
        self.sources.connection.execute("PRAGMA journal_mode=WAL")
        self.register()
        original = self.sources.read_paragraph
        with SourceStore(self.path) as writer:
            calls = []
            statements = []
            def wrapped(*args, **kwargs):
                self.assertTrue(self.sources.connection.in_transaction)
                calls.append(kwargs["now"])
                result = original(*args, **kwargs)
                if len(calls) == 1: self.revoke("B-INTRO", store=writer)
                return result
            self.sources.connection.set_trace_callback(statements.append)
            with patch.object(self.sources, "read_paragraph", wrapped): result = self.expand()
            self.sources.connection.set_trace_callback(None)
            self.assertEqual(len(result["relations"]), 1)
            self.assertEqual(calls, [NOW] * 3)
            self.assertEqual(statements.count("BEGIN"), 1)
            self.assertEqual(statements.count("COMMIT"), 1)
            self.assertFalse(self.sources.connection.in_transaction)
            self.assertEqual(self.expand(), EMPTY)

    def test_outer_transaction_and_empty_scopes_denied(self):
        self.register()
        self.assertEqual(self.expand(scopes=[]), {"status": "unavailable"})
        self.sources.connection.execute("BEGIN")
        with self.assertRaises(RuntimeError): self.expand()
        with self.assertRaises(RuntimeError): self.register()
        self.sources.connection.execute("ROLLBACK")


if __name__ == "__main__":
    unittest.main()
