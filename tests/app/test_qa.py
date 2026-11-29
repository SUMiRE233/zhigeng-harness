from copy import deepcopy
import json
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
from byte_core.sources import SourceStore
from byte_core.history import HistoryStore
from byte_eval.runner import AdapterInfo, Response
from byte_app.qa import QuestionAnswerApp, OfflineQAStub

NOW = "2026-11-30T12:00:00+08:00"
IDENTITY = {"current_principal_id": "synthetic-user", "current_read_scopes": ["A", "B", "common"], "now": NOW}


class AppTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.base = Path(self.temp.name)
        self.sources = SourceStore(self.base / "app.sqlite3")
        docs = json.loads((ROOT / "fixtures/knowledge-v0.3/source_documents.json").read_text(encoding="utf8"))["documents"]
        trust = json.loads((ROOT / "fixtures/knowledge-v0.3/trusted_sources.json").read_text(encoding="utf8"))["sources"]
        self.items = {}
        for id in ("COMMON", "A-INTRO", "B-INTRO", "A-LIMIT-1", "A-CHANNEL", "A-UPLOAD"):
            doc = next(d for d in docs if d["id"] == id)
            self.items[id] = {"source_key": {"namespace": "fixture-v0.3", "upstream_source_id": id}, "document": doc, "read_scopes": [doc["project"]], "trusted_source": trust[id], "ingested_at": doc["published_at"]}
        self.sources.publish_batch(list(self.items.values()))
        self.history = HistoryStore(self.sources)
        self.stub = OfflineQAStub()
        self.app = QuestionAnswerApp(self.sources, self.history, self.stub, trace_dir=self.base / "traces")

    def tearDown(self):
        self.sources.close()
        self.temp.cleanup()

    def ask(self, app=None, identity=None, project="A"):
        return (app or self.app).ask("synthetic arbitrary question", project, "session", **(IDENTITY if identity is None else identity))

    def count(self):
        return self.sources.connection.execute("SELECT COUNT(*) FROM history_records").fetchone()[0]

    def revoke(self, id="A-INTRO"):
        changed = deepcopy(self.items[id])
        changed.update(read_scopes=[], ingested_at=NOW)
        self.assertEqual(self.sources.publish_batch([changed])["status"], "published")

    def test_question_persistent_history_and_original_citation(self):
        result = self.ask()
        self.assertEqual(result["status"], "saved")
        self.assertTrue(result["simulation"])
        self.assertIn("离线模拟", result["answer"])
        self.assertEqual(result["model_calls"], 1)
        record = result["record_id"]
        opened = self.app.open_citation(record, 0, **IDENTITY)
        self.assertEqual(opened["status"], "available")
        self.assertEqual(opened["reference"], result["citations"][0])
        self.sources.close()
        self.sources = SourceStore(self.base / "app.sqlite3")
        self.history = HistoryStore(self.sources)
        self.app = QuestionAnswerApp(self.sources, self.history, self.stub, trace_dir=self.base / "traces")
        self.assertEqual(self.app.read_history(record, **IDENTITY)["answer"], result["answer"])

    def test_project_full_context_common_trust_and_same_content_sources(self):
        self.ask()
        context = json.loads(self.stub.calls[0][1]["content"])
        ids = {d["source_key"]["upstream_source_id"] for d in context["documents"]}
        self.assertEqual(ids, set(self.items) - {"B-INTRO"})
        by_id = {d["source_key"]["upstream_source_id"]: d for d in context["documents"]}
        self.assertEqual(by_id["A-CHANNEL"]["document"]["content_sha256"], by_id["A-UPLOAD"]["document"]["content_sha256"])
        self.assertEqual(by_id["A-UPLOAD"]["trusted_source"]["publication_class"], "unverified")
        self.assertEqual(by_id["A-CHANNEL"]["trusted_source"]["publication_class"], "official")
        self.assertNotIn('"expected"', json.dumps(context))

    def test_future_publication_hidden_but_known_future_effective_notice_preserved(self):
        identity = {**IDENTITY, "now": "2026-11-28T10:30:00+08:00"}
        self.assertEqual(self.ask(identity=identity)["status"], "saved")
        context = json.loads(self.stub.calls[0][1]["content"])
        ids = [d["source_key"]["upstream_source_id"] for d in context["documents"]]
        self.assertNotIn("A-CHANNEL", ids)
        doc = next(d for d in context["documents"] if d["source_key"]["upstream_source_id"] == "A-LIMIT-1")
        self.assertEqual(doc["document"]["effective_from"], "2026-11-30T00:00:00+08:00")

    def test_identity_project_missing_data_and_budget_reject_before_call(self):
        for identity in ({**IDENTITY, "current_principal_id": ""}, {**IDENTITY, "current_read_scopes": []}, {**IDENTITY, "current_read_scopes": ["B"]}):
            self.assertEqual(self.ask(identity=identity)["model_calls"], 0)
        self.assertEqual(self.ask(identity={**IDENTITY, "now": "2026-11-01T12:00:00+08:00"})["status"], "unavailable")
        app = QuestionAnswerApp(self.sources, self.history, self.stub, trace_dir=self.base / "traces", context_char_limit=5)
        self.assertEqual(self.ask(app)["reason"], "context_char_limit")
        self.assertEqual(self.stub.calls, [])

    def test_no_selected_project_material_even_with_common_rejects(self):
        for id in ("A-INTRO", "A-CHANNEL", "A-UPLOAD", "A-LIMIT-1"): self.revoke(id)
        self.assertEqual(self.ask()["status"], "unavailable")
        self.assertEqual(self.stub.calls, [])

    def test_forged_reference_malformed_and_empty_response_never_saved(self):
        original = self.stub.generate
        bad = [Response("not json"), Response(json.dumps({"answer": "", "citations": []})), None,
               Response(json.dumps({"answer": "real but unsupplied B source", "citations": [{"source_key": self.items["B-INTRO"]["source_key"], "version_id": self.sources.read_current(self.items["B-INTRO"]["source_key"], current_read_scopes=["B"], now=NOW)["version_id"], "paragraph_id": "B-INTRO#p1"}]})),
               Response(json.dumps({"answer": "forged", "citations": [{"source_key": {"namespace": "x", "upstream_source_id": "B"}, "version_id": "fake", "paragraph_id": "fake"}]}))]
        for response in bad:
            def generated(messages):
                original(messages)
                return response
            with patch.object(self.stub, "generate", generated):
                result = self.ask()
            self.assertEqual(result["status"], "failed")
            self.assertEqual(result["model_calls"], 1)
        self.assertEqual(self.count(), 0)

    def test_call_exception_has_one_attempt_raw_controlled_trace_no_external_secret(self):
        def generated(messages):
            self.assertFalse(self.sources.connection.in_transaction)
            raise RuntimeError("SENSITIVE-ADAPTER-ERROR")
        with patch.object(self.stub, "generate", generated): result = self.ask()
        self.assertEqual(result["model_calls"], 1)
        self.assertEqual(result["stage"], "adapter")
        self.assertNotIn("SENSITIVE", json.dumps(result))
        trace = (self.base / "traces" / (result["run_id"] + ".jsonl")).read_text(encoding="utf8")
        self.assertIn("SENSITIVE-ADAPTER-ERROR", trace)
        self.assertEqual(self.count(), 0)

    def test_adapter_request_copy_and_actual_entry_evidence_match(self):
        original = self.stub.generate
        def mutate(messages):
            self.assertFalse(self.sources.connection.in_transaction)
            response = original(messages)
            messages.clear()
            return response
        with patch.object(self.stub, "generate", mutate): result = self.ask()
        events = [json.loads(l) for l in (self.base / "traces" / (result["run_id"] + ".jsonl")).read_text(encoding="utf8").splitlines()]
        request = next(e for e in events if e["event"] == "request")
        self.assertEqual(request["messages"], self.stub.calls[0])
        self.assertEqual(next(e for e in events if e["event"] == "finished")["usage"]["input_tokens"], "unknown")

    def test_permission_revoked_during_model_no_answer_return_or_history_save(self):
        original = self.stub.generate
        def withdraw(messages):
            response = original(messages)
            self.revoke("A-INTRO")
            return response
        with patch.object(self.stub, "generate", withdraw): result = self.ask()
        self.assertEqual(result["status"], "unavailable")
        self.assertEqual(result["model_calls"], 1)
        self.assertNotIn("answer", result)
        self.assertEqual(self.count(), 0)

    def test_all_sent_dependencies_survive_sparse_model_citation_and_recheck(self):
        result = self.ask()
        record = self.history.read_record(result["record_id"], **IDENTITY)["record"]
        self.assertGreater(len(record["dependencies"]), len(result["citations"]))
        self.assertNotIn("A-INTRO", [c["source_key"]["upstream_source_id"] for c in result["citations"]])
        self.revoke("A-INTRO")
        for returned in (self.app.read_history(result["record_id"], **IDENTITY), self.app.open_citation(result["record_id"], 0, **IDENTITY)):
            self.assertEqual(returned, {"status": "unavailable"})

    def test_source_update_keeps_original_citation_and_other_owner_cannot_open(self):
        result = self.ask()
        ref = result["citations"][0]
        before = self.app.open_citation(result["record_id"], 0, **IDENTITY)
        source = deepcopy(self.items[ref["source_key"]["upstream_source_id"]])
        source["document"]["title"] = "new synthetic title"
        source["ingested_at"] = NOW
        self.sources.publish_batch([source])
        self.assertEqual(self.app.open_citation(result["record_id"], 0, **IDENTITY), before)
        self.assertEqual(self.app.read_history(result["record_id"], **{**IDENTITY, "current_principal_id": "other"}), {"status": "unavailable"})

    def test_storage_fault_no_success_and_single_turn_no_session_cache(self):
        with patch.object(self.history, "append_record", side_effect=sqlite3.OperationalError("SENSITIVE-STORAGE")):
            failed = self.ask()
        self.assertEqual(failed["status"], "failed")
        self.assertEqual(self.count(), 0)
        self.assertEqual(self.ask()["status"], "saved")
        self.assertEqual(self.ask()["status"], "saved")
        self.assertTrue(all([m["role"] for m in call] == ["system", "system", "user"] for call in self.stub.calls))

    def test_real_adapter_blocked_without_opt_in(self):
        self.stub.info = AdapterInfo(model="not-called", adapter="placeholder", is_real=True)
        self.assertEqual(self.ask()["status"], "blocked")
        self.assertEqual(self.stub.calls, [])

    def test_revocation_after_save_before_display_never_returns_sensitive_answer(self):
        original = self.history.append_record
        def save_then_withdraw(*args, **kwargs):
            saved = original(*args, **kwargs)
            self.revoke("A-INTRO")
            return saved
        with patch.object(self.history, "append_record", save_then_withdraw): result = self.ask()
        self.assertEqual(result["status"], "unavailable")
        self.assertEqual(result["model_calls"], 1)
        self.assertNotIn("answer", result)
        self.assertNotIn("record_id", result)
        self.assertEqual(self.count(), 1)  # valid at save, hidden after withdrawal

    def test_trace_write_failure_after_adapter_keeps_attempt_count_not_success(self):
        original_generate = self.stub.generate
        original_open = Path.open
        block_writes = False
        def generated(messages):
            nonlocal block_writes
            response = original_generate(messages)
            block_writes = True
            return response
        def trace_open(path, *args, **kwargs):
            if block_writes and path.suffix == ".jsonl" and args and args[0] == "a":
                raise OSError("SENSITIVE-DISK-ERROR")
            return original_open(path, *args, **kwargs)
        with patch.object(self.stub, "generate", generated), patch.object(Path, "open", trace_open): result = self.ask()
        self.assertEqual(result["status"], "failed")
        self.assertEqual(result["stage"], "trace")
        self.assertEqual(result["model_calls"], 1)
        self.assertEqual(len(self.stub.calls), 1)
        self.assertNotIn("SENSITIVE-DISK", json.dumps(result))
        self.assertEqual(self.count(), 0)

    def test_cli_question_history_citation_and_revoke(self):
        runtime_root = ROOT / ".coordination/runtime"
        runtime_root.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=runtime_root) as parent:
            runtime = Path(parent) / "new-run"
            def cli(command, *extra):
                p = subprocess.run([sys.executable, "-B", "-X", "utf8", str(ROOT / "evaluation/app/run.py"), command, "--runtime", str(runtime), "--now", NOW, *extra], cwd=ROOT, capture_output=True, text=True, encoding="utf8")
                return p.returncode, json.loads(p.stdout)
            self.assertEqual(cli("init", "--sources", "A-INTRO")[0], 0)
            identity = ["--principal", "u", "--read-scopes", "A"]
            code, result = cli("ask", "--question", "synthetic question", "--project", "A", "--session", "s", *identity)
            self.assertEqual(code, 0)
            self.assertEqual(result["status"], "saved")
            self.assertEqual(cli("history", "--record-id", result["record_id"], *identity)[1]["status"], "available")
            self.assertEqual(cli("open-citation", "--record-id", result["record_id"], *identity)[1]["status"], "available")
            self.assertEqual(cli("revoke-source", "--source-id", "A-INTRO", "--read-scopes", "A")[0], 0)
            self.assertEqual(cli("history", "--record-id", result["record_id"], *identity)[1], {"status": "unavailable"})
            _, denied = cli("ask", "--question", "synthetic question", "--project", "A", "--session", "s", *identity)
            self.assertEqual(denied["model_calls"], 0)


if __name__ == "__main__": unittest.main()
