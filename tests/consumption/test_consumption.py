"""Offline delivery boundary tests. All consumers are explicit local fakes."""
from copy import deepcopy
import importlib.util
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
from byte_core.consumption import LocalConsumption, LocalFakeConsumer

NOW = "2026-12-03T12:00:00+08:00"


class ConsumptionTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.path = Path(self.temp.name) / "consume.sqlite3"
        self.sources = SourceStore(self.path)
        self.history = HistoryStore(self.sources)
        docs = json.loads((ROOT / "fixtures/knowledge-v0.3/source_documents.json").read_text(encoding="utf-8"))["documents"]
        trust = json.loads((ROOT / "fixtures/knowledge-v0.3/trusted_sources.json").read_text(encoding="utf-8"))["sources"]
        self.items = {}
        self.records = []
        for i, id in enumerate(("A-INTRO", "B-INTRO")):
            doc = next(d for d in docs if d["id"] == id)
            item = {"source_key": {"namespace": "fixture-v0.3", "upstream_source_id": id}, "document": doc,
                    "read_scopes": [doc["project"]], "trusted_source": trust[id], "ingested_at": doc["published_at"]}
            self.items[doc["project"]] = item
            version = self.sources.publish_batch([item])["versions"][0]["version_id"]
            record = {"record_id": "record-" + doc["project"], "session_id": "session-sensitive", "owner_id": "owner-1",
                      "question": "SYNTHETIC-QUESTION-" + doc["project"], "answer": "SYNTHETIC-ANSWER-" + doc["project"],
                      "required_scopes": [doc["project"]], "created_at": f"2026-12-03T11:0{i}:00+08:00",
                      "dependencies": [{"source_key": item["source_key"], "version_id": version, "paragraph_id": id + "#p1"}], "parent_record_ids": []}
            self.assertEqual(self.history.append_record(record, **self.identity()), {"status": "stored"})
            self.records.append(record)
        child = deepcopy(self.records[1])
        child.update(record_id="child-A-sensitive", question="SYNTHETIC-CHILD-QUESTION", answer="SYNTHETIC-CHILD-ANSWER", created_at="2026-12-03T11:02:00+08:00", parent_record_ids=[self.records[0]["record_id"]])
        self.assertEqual(self.history.append_record(child, **self.identity()), {"status": "stored"})
        self.records.append(child)
        self.consumer = LocalFakeConsumer()
        self.service = LocalConsumption(self.history, self.consumer)

    def tearDown(self):
        self.sources.close()
        self.temp.cleanup()

    def identity(self, principal="owner-1", scopes=None):
        return {"current_principal_id": principal, "current_read_scopes": ["A", "B"] if scopes is None else scopes, "now": NOW}

    def consume(self, service=None, session="session-sensitive", **identity):
        return (service or self.service).consume(session, **(identity or self.identity()))

    def revoke(self, project, store=None):
        item = deepcopy(self.items[project])
        item["read_scopes"] = ["restricted"]
        item["ingested_at"] = "2026-12-02T12:00:00+08:00"
        self.assertEqual((store or self.sources).publish_batch([item])["status"], "published")

    def test_normal_each_call_prepares_once_and_actual_entry_matches(self):
        original = self.history.prepare_resume_context
        expected = original("session-sensitive", **self.identity())["messages"]
        with patch.object(self.history, "prepare_resume_context", wraps=original) as prepare:
            first = self.consume()
            second = self.consume()
        self.assertEqual(prepare.call_count, 2)
        self.assertEqual(len(self.consumer.calls), 2)
        self.assertNotEqual(first["attempt_id"], second["attempt_id"])
        for result, call in zip((first, second), self.consumer.calls):
            self.assertEqual(result, {"status": "local_consumed", "attempt_id": call["attempt_id"], "consumer_attempted": True})
            self.assertEqual(call["messages"], expected)

    def test_preview_revoke_only_b_enters_consumer(self):
        preview = self.history.prepare_resume_context("session-sensitive", **self.identity())
        preview["messages"][0]["content"] = "CORRUPTED-OLD-PREVIEW"
        self.revoke("A")
        result = self.consume()
        self.assertEqual(result["status"], "local_consumed")
        actual = self.consumer.calls[0]["messages"]
        self.assertEqual(actual, [{"role": "user", "content": self.records[1]["question"]}, {"role": "assistant", "content": self.records[1]["answer"]}])
        serialized = json.dumps(self.consumer.calls)
        for marker in ("SYNTHETIC-QUESTION-A", "SYNTHETIC-ANSWER-A", "SYNTHETIC-CHILD", "CORRUPTED-OLD-PREVIEW", "A-INTRO"):
            self.assertNotIn(marker, serialized)

    def test_all_revoked_is_unavailable_zero_calls(self):
        self.revoke("A")
        self.revoke("B")
        self.assertEqual(self.consume(), {"status": "unavailable", "consumer_attempted": False})
        self.assertEqual(self.consumer.calls, [])

    def test_other_empty_unknown_identity_and_session_never_delivered(self):
        for identity in (self.identity(principal="other"), self.identity(principal=""), self.identity(principal=None), self.identity(scopes=[]), self.identity(scopes=["unknown"])):
            self.assertEqual(self.consume(**identity), {"status": "unavailable", "consumer_attempted": False})
        self.assertEqual(self.consume(session="unknown"), {"status": "unavailable", "consumer_attempted": False})
        self.assertEqual(self.consumer.calls, [])
        self.assertNotIn("session-sensitive", json.dumps(self.service.attempts))

    def test_same_service_uses_new_identity_and_scope_arguments(self):
        self.consume()
        self.assertEqual(self.consume(**self.identity(principal="other"))["consumer_attempted"], False)
        self.assertEqual(len(self.consumer.calls), 1)
        self.consume(**self.identity(scopes=["B"]))
        self.assertEqual(len(self.consumer.calls), 2)
        self.assertEqual(len(self.consumer.calls[-1]["messages"]), 2)
        self.assertNotIn("SYNTHETIC-ANSWER-A", json.dumps(self.consumer.calls[-1]))

    def test_mutable_scopes_copied_at_entry(self):
        scopes = ["A", "B"]
        original = self.history.prepare_resume_context
        def wrapped(*args, **kwargs):
            self.assertIsNot(kwargs["current_read_scopes"], scopes)
            scopes.clear()
            return original(*args, **kwargs)
        with patch.object(self.history, "prepare_resume_context", wrapped):
            self.assertEqual(self.consume(**self.identity(scopes=scopes))["status"], "local_consumed")
        self.assertEqual(len(self.consumer.calls[0]["messages"]), 6)
        self.assertEqual(self.consume(**self.identity(scopes=scopes))["status"], "unavailable")

    def test_consumer_mutation_and_evidence_copy_do_not_pollute_next_call(self):
        consumer = LocalFakeConsumer(mutate_messages=True)
        service = LocalConsumption(self.history, consumer)
        self.consume(service)
        saved = consumer.calls
        original_messages = deepcopy(saved[0]["messages"])
        saved[0]["messages"].clear()
        self.assertEqual(consumer.calls[0]["messages"], original_messages)
        self.consume(service)
        self.assertEqual(consumer.calls[1]["messages"], original_messages)
        attempts = service.attempts
        attempts.clear()
        self.assertEqual(len(service.attempts), 2)

    def test_prepare_database_failure_has_zero_new_calls_no_fallback_or_error_text(self):
        self.consume()
        with patch.object(self.history, "prepare_resume_context", side_effect=sqlite3.OperationalError("SECRET-PREPARE-ERROR")):
            result = self.consume()
        self.assertEqual(result, {"status": "failed", "stage": "prepare", "consumer_attempted": False, "outcome": "not_attempted"})
        self.assertEqual(len(self.consumer.calls), 1)
        self.assertNotIn("SECRET-PREPARE", json.dumps([result, self.service.attempts]))

    def test_consumer_entry_then_sensitive_exception_is_unconfirmed_not_zero_attempts(self):
        class ThrowAfterEntry(LocalFakeConsumer):
            def consume(self, attempt_id, messages):
                super().consume(attempt_id, messages)
                raise RuntimeError("SECRET-CONSUMER-ERROR:" + json.dumps(messages))
        consumer = ThrowAfterEntry()
        service = LocalConsumption(self.history, consumer)
        result = self.consume(service)
        self.assertEqual(result, {"status": "failed", "stage": "consumer", "consumer_attempted": True, "outcome": "unconfirmed"})
        self.assertEqual(len(consumer.calls), 1)
        self.assertEqual(len(consumer.calls[0]["messages"]), 6)
        for marker in ("SECRET-CONSUMER", "SYNTHETIC-ANSWER", "session-sensitive"):
            self.assertNotIn(marker, json.dumps([result, service.attempts]))

    def test_invalid_status_wrong_id_and_arbitrary_receipts_never_mark_consumed(self):
        for behavior in ("invalid_status", "wrong_attempt"):
            consumer = LocalFakeConsumer(behavior=behavior)
            result = self.consume(LocalConsumption(self.history, consumer))
            self.assertEqual(result["status"], "failed")
            self.assertEqual(result["outcome"], "unconfirmed")
            self.assertEqual(len(consumer.calls), 1)
        for receipt in (None, [], {"status": "accepted"}, {"status": "accepted", "attempt_id": "wrong", "secret": "SECRET-OUTPUT"}):
            consumer = LocalFakeConsumer()
            original = consumer.consume
            def wrapped(attempt_id, messages):
                original(attempt_id, messages)
                return receipt
            with patch.object(consumer, "consume", wrapped):
                result = self.consume(LocalConsumption(self.history, consumer))
            self.assertEqual(result["status"], "failed")
            self.assertEqual(len(consumer.calls), 1)
            self.assertNotIn("SECRET-OUTPUT", json.dumps(result))

    def test_malformed_or_empty_prepared_never_delivered(self):
        for prepared in ({"status": "prepared", "messages": []}, {"status": "prepared", "messages": [{"role": "assistant", "content": "bad"}]}, {"status": "prepared", "messages": [{"role": "user", "content": "q"}, {"role": "user", "content": "a"}]}, None):
            with patch.object(self.history, "prepare_resume_context", return_value=prepared):
                self.assertEqual(self.consume()["stage"], "prepare")
        self.assertEqual(self.consumer.calls, [])

    def test_post_prepare_revoke_window_old_snapshot_once_then_new_filter(self):
        original = self.history.prepare_resume_context
        with SourceStore(self.path) as writer:
            def wrapped(*args, **kwargs):
                result = original(*args, **kwargs)
                self.assertFalse(self.sources.connection.in_transaction)
                self.revoke("A", store=writer)
                return result
            entry = self.consumer.consume
            def observed_entry(*args):
                self.assertFalse(self.sources.connection.in_transaction)
                return entry(*args)
            with patch.object(self.history, "prepare_resume_context", wrapped), patch.object(self.consumer, "consume", observed_entry):
                first = self.consume()
            self.assertEqual(first["status"], "local_consumed")
            self.assertEqual(len(self.consumer.calls[0]["messages"]), 6)
            second = self.consume()
            self.assertEqual(second["status"], "local_consumed")
            self.assertEqual(len(self.consumer.calls[1]["messages"]), 2)
            self.assertNotIn("SYNTHETIC-ANSWER-A", json.dumps(self.consumer.calls[1]))

    def test_no_history_or_source_writes_and_no_real_resume_status(self):
        before = self.sources.connection.total_changes
        result = self.consume()
        self.assertEqual(self.sources.connection.total_changes, before)
        self.assertEqual(set(result), {"status", "attempt_id", "consumer_attempted"})
        self.assertNotIn("resumed", json.dumps(result))
        self.assertFalse(self.sources.connection.in_transaction)

    def test_prepared_cache_receipt_and_nonfake_adapters_not_accepted(self):
        for argument in ("messages", "prepared", "receipt"):
            with self.assertRaises(TypeError):
                self.service.consume("session-sensitive", **self.identity(), **{argument: []})
        with self.assertRaises(TypeError): LocalConsumption(self.history, object())
        self.assertEqual(self.consumer.calls, [])

    def test_demo_evidence_write_failure_propagates_without_erasing_actual_call(self):
        spec = importlib.util.spec_from_file_location("local_consumption_demo_test", ROOT / "evaluation/consumption/demo_consumption.py")
        demo = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(demo)
        root = Path(self.temp.name) / "demo-root"
        fixtures = root / "fixtures/knowledge-v0.3"
        fixtures.mkdir(parents=True)
        for name in ("source_documents.json", "trusted_sources.json"):
            (fixtures / name).write_bytes((ROOT / "fixtures/knowledge-v0.3" / name).read_bytes())
        output = root / ".coordination/runtime/test-demo"
        created = []
        def factory(**kwargs):
            consumer = LocalFakeConsumer(**kwargs)
            created.append(consumer)
            return consumer
        original_write = Path.write_text
        def broken_write(path, *args, **kwargs):
            if path.name == "evidence.json":
                raise OSError("synthetic evidence write failure")
            return original_write(path, *args, **kwargs)
        with patch.object(demo, "ROOT", root), patch.object(demo, "LocalFakeConsumer", factory), patch.object(sys, "argv", ["demo", "--output", str(output)]), patch.object(Path, "write_text", broken_write):
            with self.assertRaisesRegex(OSError, "evidence write failure"):
                demo.main()
        self.assertEqual(sum(len(c.calls) for c in created), 1)
        self.assertEqual(len(created[0].calls[0]["messages"]), 6)
        self.assertFalse((output / "summary.json").exists())


if __name__ == "__main__":
    unittest.main()
