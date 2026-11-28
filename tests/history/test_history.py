"""Synthetic personal history permission tests, including SQLite snapshots."""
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
from byte_core.history import HistoryStore

NOW = "2026-12-03T12:00:00+08:00"


def item(id):
    docs = json.loads((ROOT / "fixtures/knowledge-v0.3/source_documents.json").read_text(encoding="utf-8"))["documents"]
    registry = json.loads((ROOT / "fixtures/knowledge-v0.3/trusted_sources.json").read_text(encoding="utf-8"))["sources"]
    doc = next(d for d in docs if d["id"] == id)
    return {"source_key": {"namespace": "fixture-v0.3", "upstream_source_id": id}, "document": doc,
            "read_scopes": [doc["project"]], "trusted_source": registry[id], "ingested_at": doc["published_at"]}


class HistoryTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.database = Path(self.temp.name) / "history.sqlite3"
        self.sources = SourceStore(self.database)
        self.history = HistoryStore(self.sources)
        self.a, self.b = item("A-INTRO"), item("B-INTRO")
        result = self.sources.publish_batch([self.a, self.b])
        self.versions = {v["source_key"]["upstream_source_id"]: v["version_id"] for v in result["versions"]}

    def tearDown(self):
        self.sources.close()
        self.temp.cleanup()

    def dependency(self, id):
        return {"source_key": {"namespace": "fixture-v0.3", "upstream_source_id": id}, "version_id": self.versions[id], "paragraph_id": id + "#p1"}

    def record(self, id="r-A-SECRET", scopes=None, dependencies=None, parents=None, owner="owner-1", session="session-1", created=NOW):
        return {"record_id": id, "session_id": session, "owner_id": owner,
                "question": "synthetic-question-" + id, "answer": "synthetic-answer-" + id,
                "required_scopes": scopes or ["A"], "created_at": created,
                "dependencies": dependencies or [self.dependency("A-INTRO")], "parent_record_ids": parents or []}

    def append(self, record, owner="owner-1", scopes=None, now=NOW):
        return self.history.append_record(record, current_principal_id=owner, current_read_scopes=["A", "B"] if scopes is None else scopes, now=now)

    def read(self, id="r-A-SECRET", owner="owner-1", scopes=None, now=NOW):
        return self.history.read_record(id, current_principal_id=owner, current_read_scopes=["A", "B"] if scopes is None else scopes, now=now)

    def prepare(self, owner="owner-1", scopes=None, session="session-1", now=NOW):
        return self.history.prepare_resume_context(session, current_principal_id=owner, current_read_scopes=["A", "B"] if scopes is None else scopes, now=now)

    def revoke(self, source=None):
        changed = deepcopy(self.a if source is None else source)
        changed["read_scopes"] = ["restricted"]
        changed["ingested_at"] = "2026-12-02T11:00:00+08:00"
        self.assertEqual(self.sources.publish_batch([changed])["status"], "published")

    def test_persistence_original_citations_and_idempotent_normalization(self):
        record = self.record()
        self.assertEqual(self.append(record), {"status": "stored"})
        retry = deepcopy(record)
        retry["required_scopes"] = ["A", "A"]
        retry["dependencies"] *= 2
        retry["created_at"] = "2026-12-03T04:00:00Z"
        self.assertEqual(self.append(retry), {"status": "unchanged"})
        changed = deepcopy(record)
        changed["answer"] = "changed synthetic content"
        self.assertEqual(self.append(changed), {"status": "conflict"})
        self.sources.close()
        self.sources = SourceStore(self.database)
        self.history = HistoryStore(self.sources)
        found = self.read()
        self.assertEqual(found["record"]["question"], record["question"])
        self.assertEqual(found["record"]["answer"], record["answer"])
        self.assertEqual(found["record"]["created_at"], NOW)
        self.assertEqual(found["citations"][0]["version_id"], self.versions["A-INTRO"])
        self.assertEqual(found["citations"][0]["source"]["paragraph"], self.a["document"]["paragraphs"][0])

    def test_other_owner_empty_identity_and_unknown_ids_fail_closed(self):
        self.append(self.record())
        for principal in ("other-owner", "", None, "unknown"):
            with self.subTest(principal=principal):
                self.assertEqual(self.read(owner=principal), {"status": "unavailable"})
                self.assertEqual(self.prepare(owner=principal), {"status": "unavailable"})
        for scopes in ([], ["unknown"]):
            self.assertEqual(self.read(scopes=scopes), {"status": "unavailable"})
            self.assertEqual(self.prepare(scopes=scopes), {"status": "unavailable"})
        self.assertEqual(self.read(id="missing"), {"status": "unavailable"})
        self.assertEqual(self.prepare(session="missing"), {"status": "unavailable"})

    def test_save_requires_owner_scopes_and_current_source_access(self):
        record = self.record()
        self.assertEqual(self.append(record, owner="other"), {"status": "unavailable"})
        self.assertEqual(self.append(record, scopes=["B"]), {"status": "unavailable"})
        self.revoke()
        self.assertEqual(self.append(record), {"status": "unavailable"})
        self.assertEqual(self.sources.connection.execute("SELECT COUNT(*) FROM history_records").fetchone()[0], 0)

    def test_same_scopes_different_owner_cannot_overwrite_or_parent(self):
        record = self.record()
        self.append(record)
        other = self.record(owner="other-owner")
        self.assertEqual(self.append(other, owner="other-owner"), {"status": "unavailable"})
        child = self.record(id="child", owner="other-owner", parents=[record["record_id"]])
        self.assertEqual(self.append(child, owner="other-owner"), {"status": "unavailable"})

    def test_revoke_removes_entire_pair_but_independent_b_survives(self):
        a = self.record()
        b = self.record(id="r-B-public", scopes=["B"], dependencies=[self.dependency("B-INTRO")])
        self.append(a)
        self.append(b)
        initial = self.prepare()
        self.assertEqual(initial["status"], "prepared")
        self.assertEqual(len(initial["messages"]), 4)
        initial["messages"][0]["content"] = "caller cache mutation"
        self.revoke()
        self.assertEqual(self.read(), {"status": "unavailable"})
        after = self.prepare()
        self.assertEqual(after, {"status": "prepared", "messages": [{"role": "user", "content": b["question"]}, {"role": "assistant", "content": b["answer"]}]})
        serialized = json.dumps(after, ensure_ascii=False)
        for sensitive in (a["record_id"], a["question"], a["answer"], "A-INTRO", self.versions["A-INTRO"], self.a["document"]["title"]):
            self.assertNotIn(sensitive, serialized)
        self.assertNotIn("resumed", serialized)

    def test_mixed_and_transitive_parent_dependency_union_cannot_be_washed(self):
        parent = self.record(id="mixed-secret", scopes=["A", "B"], dependencies=[self.dependency("A-INTRO"), self.dependency("B-INTRO")])
        self.append(parent)
        child = self.record(id="child-secret", scopes=["B"], dependencies=[self.dependency("B-INTRO")], parents=[parent["record_id"]])
        self.assertEqual(self.append(child), {"status": "stored"})
        grandchild = self.record(id="grandchild-secret", scopes=["B"], dependencies=[self.dependency("B-INTRO")], parents=[child["record_id"]])
        self.assertEqual(self.append(grandchild), {"status": "stored"})
        found = self.read(id=grandchild["record_id"])
        self.assertEqual(found["record"]["required_scopes"], ["A", "B"])
        self.assertEqual(len(found["record"]["dependencies"]), 2)
        self.assertEqual(self.read(id=child["record_id"], scopes=["B"]), {"status": "unavailable"})
        self.revoke()
        for record in (parent, child, grandchild):
            self.assertEqual(self.read(id=record["record_id"]), {"status": "unavailable"})
        self.assertEqual(self.prepare(), {"status": "unavailable"})

    def test_required_scopes_are_all_required_not_source_publishing_scope(self):
        record = self.record(scopes=["A", "B"])
        self.append(record)
        self.assertEqual(self.read(scopes=["A"]), {"status": "unavailable"})
        self.assertEqual(self.read(scopes=["A", "B"])["status"], "available")

    def test_bad_or_future_dependencies_do_not_store_partial_history(self):
        for kind in ("missing_source", "wrong_version", "wrong_paragraph", "future_source"):
            with self.subTest(kind=kind):
                record = self.record(id=kind)
                if kind == "missing_source": record["dependencies"][0]["source_key"]["upstream_source_id"] = "missing"
                if kind == "wrong_version": record["dependencies"][0]["version_id"] = self.versions["B-INTRO"]
                if kind == "wrong_paragraph": record["dependencies"][0]["paragraph_id"] = "B-INTRO#p1"
                if kind == "future_source":
                    future = item("A-LIMIT-1")
                    version = self.sources.publish_batch([future])["versions"][0]["version_id"]
                    record["dependencies"] = [{"source_key": future["source_key"], "version_id": version, "paragraph_id": "A-LIMIT-1#p1"}]
                    record["created_at"] = "2026-11-27T12:00:00+08:00"
                now = record["created_at"]
                self.assertEqual(self.append(record, now=now), {"status": "unavailable"})
        self.assertEqual(self.sources.connection.execute("SELECT COUNT(*) FROM history_records").fetchone()[0], 0)
        self.assertEqual(self.sources.connection.execute("SELECT COUNT(*) FROM history_dependencies").fetchone()[0], 0)

    def test_invalid_record_fields_empty_scopes_dependencies_and_time_rejected(self):
        mutations = [("extra", 1), ("required_scopes", []), ("dependencies", []), ("created_at", "2026-12-03T12:00:00")]
        for key, value in mutations:
            record = self.record()
            record[key] = value
            with self.subTest(key=key), self.assertRaises(ValueError): self.append(record)
        record = self.record()
        record["dependencies"][0]["extra"] = "unknown"
        with self.assertRaises(ValueError): self.append(record)
        self.assertEqual(self.append(self.record(created="2026-12-04T12:00:00+08:00")), {"status": "unavailable"})

    def test_parent_must_exist_be_same_session_and_currently_readable(self):
        self.append(self.record())
        for parent_id, session in (("missing", "session-1"), ("r-A-SECRET", "other-session"), ("child", "session-1")):
            child = self.record(id="child", parents=[parent_id], session=session)
            self.assertEqual(self.append(child), {"status": "unavailable"})
        self.revoke()
        self.assertEqual(self.append(self.record(id="child", parents=["r-A-SECRET"])), {"status": "unavailable"})

    def test_insert_failure_rolls_back_record_and_dependencies(self):
        self.sources.connection.executescript("""CREATE TRIGGER history_test_fault BEFORE INSERT ON history_dependencies WHEN NEW.ordinal=1 BEGIN SELECT RAISE(ABORT,'injected save failure'); END;""")
        record = self.record(scopes=["A", "B"], dependencies=[self.dependency("A-INTRO"), self.dependency("B-INTRO")])
        with self.assertRaises(sqlite3.IntegrityError): self.append(record)
        for table in ("history_records", "history_dependencies"):
            self.assertEqual(self.sources.connection.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0], 0)
        self.assertFalse(self.sources.connection.in_transaction)
        self.sources.connection.execute("DROP TRIGGER history_test_fault")
        self.assertEqual(self.append(record), {"status": "stored"})

    def test_normal_source_update_keeps_original_answer_and_citation(self):
        record = self.record()
        self.append(record)
        changed = deepcopy(self.a)
        changed["document"]["paragraphs"][0]["text"] = "synthetic replacement source text"
        changed["document"]["content_sha256"] = hashlib.sha256("\n".join(p["text"] for p in changed["document"]["paragraphs"]).encode()).hexdigest()
        changed["ingested_at"] = "2026-12-02T12:00:00+08:00"
        self.sources.publish_batch([changed])
        result = self.read()
        self.assertEqual(result["record"]["answer"], record["answer"])
        self.assertEqual(result["citations"][0]["source"]["paragraph"], self.a["document"]["paragraphs"][0])
        self.assertEqual(result["citations"][0]["version_id"], self.versions["A-INTRO"])
        self.assertEqual(result["meaning"], "historical_answer_with_original_citations")

    def test_project_and_acl_change_and_backdated_clock_cannot_restore_history(self):
        self.append(self.record())
        changed = deepcopy(self.a)
        changed["document"]["project"] = "B"
        changed["read_scopes"] = ["B"]
        changed["ingested_at"] = "2026-12-02T12:00:00+08:00"
        self.sources.publish_batch([changed])
        self.assertEqual(self.read(scopes=["A"]), {"status": "unavailable"})
        self.assertEqual(self.read(scopes=["A", "B"])["status"], "available")
        self.assertEqual(self.read(scopes=["A"], now="2026-12-03T11:59:59+08:00"), {"status": "unavailable"})

    def test_deterministic_order_whole_pairs_and_no_resume_state_written(self):
        self.append(self.record(id="z"))
        self.append(self.record(id="a"))
        result = self.prepare()
        self.assertEqual([m["role"] for m in result["messages"]], ["user", "assistant", "user", "assistant"])
        self.assertEqual(result["messages"][0]["content"], "synthetic-question-a")
        before = self.sources.connection.execute("SELECT COUNT(*) FROM history_records").fetchone()[0]
        result["messages"].clear()
        self.assertEqual(len(self.prepare()["messages"]), 4)
        self.assertEqual(self.sources.connection.execute("SELECT COUNT(*) FROM history_records").fetchone()[0], before)
        self.assertEqual(set(self.prepare()), {"status", "messages"})

    def test_one_read_snapshot_for_multiple_records_and_dependencies(self):
        self.sources.connection.execute("PRAGMA journal_mode=WAL")
        mixed = self.record(id="a-mixed", scopes=["A", "B"], dependencies=[self.dependency("A-INTRO"), self.dependency("B-INTRO")])
        self.append(mixed)
        self.append(self.record(id="b-A"))
        with SourceStore(self.database) as writer:
            original = self.sources.read_paragraph
            calls = []
            statements = []
            self.sources.connection.set_trace_callback(statements.append)
            def wrapped(*args, **kwargs):
                self.assertTrue(self.sources.connection.in_transaction)
                result = original(*args, **kwargs)
                calls.append(args)
                if len(calls) == 1:
                    changes = []
                    for source in (self.a, self.b):
                        changed = deepcopy(source)
                        changed["read_scopes"] = ["restricted"]
                        changed["ingested_at"] = "2026-12-02T12:00:00+08:00"
                        changes.append(changed)
                    self.assertEqual(writer.publish_batch(changes)["status"], "published")
                return result
            with patch.object(self.sources, "read_paragraph", wrapped):
                prepared = self.prepare()
            self.sources.connection.set_trace_callback(None)
            self.assertEqual(len(prepared["messages"]), 4)
            self.assertEqual(len(calls), 3)
            self.assertEqual(sum(s == "BEGIN" for s in statements), 1)
            self.assertEqual(sum(s == "COMMIT" for s in statements), 1)
            self.assertFalse(self.sources.connection.in_transaction)
            self.assertEqual(self.prepare(), {"status": "unavailable"})
            self.assertEqual(self.read(id=mixed["record_id"]), {"status": "unavailable"})

    def test_database_exception_does_not_return_partial_prepared_messages(self):
        self.append(self.record(id="a"))
        self.append(self.record(id="b"))
        original = self.sources.read_paragraph
        count = 0
        def fail(*args, **kwargs):
            nonlocal count
            count += 1
            if count == 2: raise sqlite3.OperationalError("synthetic database failure")
            return original(*args, **kwargs)
        with patch.object(self.sources, "read_paragraph", fail), self.assertRaises(sqlite3.OperationalError):
            self.prepare()
        self.assertFalse(self.sources.connection.in_transaction)
        self.assertEqual(self.prepare()["status"], "prepared")

    def test_shared_active_transaction_is_explicitly_rejected(self):
        self.append(self.record())
        self.sources.connection.execute("BEGIN")
        with self.assertRaises(RuntimeError): self.prepare()
        with self.assertRaises(RuntimeError): self.read()
        self.sources.connection.execute("ROLLBACK")

    def test_backdated_child_rejected_and_cannot_leak_parent_before_visibility(self):
        parent = self.record(id="future-parent-sensitive", created="2026-12-03T11:00:00+08:00")
        self.assertEqual(self.append(parent), {"status": "stored"})
        child = self.record(id="derived-child-sensitive", created="2026-12-03T10:00:00+08:00", parents=[parent["record_id"]])
        child["answer"] = "synthetic-derived-parent-secret"
        self.assertEqual(self.append(child), {"status": "unavailable"})
        self.assertEqual(self.sources.connection.execute("SELECT COUNT(*) FROM history_records").fetchone()[0], 1)
        self.assertEqual(self.sources.connection.execute("SELECT COUNT(*) FROM history_dependencies").fetchone()[0], 1)
        early = "2026-12-03T10:30:00+08:00"
        results = [self.read(id=parent["record_id"], now=early), self.read(id=child["record_id"], now=early), self.prepare(now=early)]
        for result in results:
            self.assertEqual(result, {"status": "unavailable"})
            for marker in (parent["record_id"], parent["question"], child["record_id"], child["answer"], "A-INTRO"):
                self.assertNotIn(marker, json.dumps(result))
        self.assertEqual(self.read(id=parent["record_id"])["record"]["created_at"], parent["created_at"])
        self.assertFalse(self.sources.connection.in_transaction)

    def test_equal_parent_child_instants_in_different_timezones_are_accepted(self):
        parent = self.record(id="equal-parent", created="2026-12-03T11:00:00+08:00")
        child = self.record(id="equal-child", created="2026-12-03T03:00:00Z", parents=[parent["record_id"]])
        self.assertEqual(self.append(parent), {"status": "stored"})
        self.assertEqual(self.append(child), {"status": "stored"})
        self.assertEqual(self.append(child), {"status": "unchanged"})
        early = "2026-12-03T10:59:59+08:00"
        for id in (parent["record_id"], child["record_id"]):
            self.assertEqual(self.read(id=id, now=early), {"status": "unavailable"})
        self.assertEqual(self.prepare(now=early), {"status": "unavailable"})
        at_boundary = "2026-12-03T03:00:00+00:00"
        self.assertEqual(self.read(id=child["record_id"], now=at_boundary)["record"]["created_at"], child["created_at"])
        self.assertEqual(len(self.prepare(now=at_boundary)["messages"]), 4)

    def test_child_must_not_precede_any_parent_using_actual_time_comparison(self):
        first = self.record(id="first-parent", created="2026-12-03T10:00:00+08:00")
        latest = self.record(id="latest-parent", created="2026-12-03T11:00:00+08:00")
        self.append(first)
        self.append(latest)
        # 11:15 at +09:00 is 10:15 at +08:00: after one parent, before the other.
        child = self.record(id="multi-parent-child", created="2026-12-03T11:15:00+09:00", parents=[first["record_id"], latest["record_id"]])
        self.assertEqual(self.append(child), {"status": "unavailable"})
        self.assertEqual(self.sources.connection.execute("SELECT COUNT(*) FROM history_records").fetchone()[0], 2)
        # A lexically earlier UTC string represents a later, valid instant.
        child["created_at"] = "2026-12-03T03:30:00Z"
        self.assertEqual(self.append(child), {"status": "stored"})
        self.assertEqual(self.append(child), {"status": "unchanged"})
        self.assertEqual(self.read(id=child["record_id"], now="2026-12-03T11:15:00+08:00"), {"status": "unavailable"})


if __name__ == "__main__":
    unittest.main()
