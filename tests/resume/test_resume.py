from contextlib import redirect_stdout
from copy import deepcopy
import importlib.util
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
from byte_app import cli, resume_cli
from byte_app.qa import OfflineQAStub
from byte_core.sources import encoded

spec = importlib.util.spec_from_file_location("t12_demo", ROOT / "evaluation/app/demo_resume.py")
demo = importlib.util.module_from_spec(spec)
spec.loader.exec_module(demo)
NOW = "2026-12-03T14:00:00+08:00"
LATER = "2026-12-03T15:00:00+08:00"


class ResumeTests(unittest.TestCase):
    def setUp(self):
        root = ROOT / ".coordination/runtime"
        root.mkdir(parents=True, exist_ok=True)
        self.temp = tempfile.TemporaryDirectory(dir=root)
        self.runtime = Path(self.temp.name) / "app"
        with redirect_stdout(io.StringIO()):
            self.assertEqual(cli.main(["init", "--runtime", str(self.runtime), "--now", NOW, "--sources", "A-INTRO", "COMMON"]), 0)
        cg = {"active": True, "read_scopes": ["A", "common"], "confirmation_scopes": ["A"], "valid_from": "2026-11-01T00:00:00Z", "valid_to": None, "revision": "c1"}
        pg = {"active": True, "projects": ["A", "B"], "namespaces": ["synthetic-test"], "read_scopes": ["A", "B", "common"], "grantable_read_scopes": ["A", "B"], "valid_from": "2026-11-01T00:00:00Z", "valid_to": None, "revision": "p1"}
        self.config = {"operator": "u", "principals": {p: {"confirmation": deepcopy(cg), "publication": deepcopy(pg)} for p in ("u", "other")}}
        self.stub = demo.EvidenceStub()
        self.context = resume_cli.application(self.runtime, self.config, self.stub)
        self.app, self.auth = self.context.__enter__()
        self.identity = self.app.identity(self.auth, NOW)
        self.original = self.app.qa.ask("original exact question?", "A", "session", **self.identity)
        self.assertEqual(self.original["status"], "saved")
        self.rid = self.original["record_id"]
        self.assertEqual(self.app.create(self.rid, "issue", "controlled gap", ["A"], auth=self.auth, now=NOW)["status"], "pending")
        self.event = {"event_id": "event", "issue_id": "issue", "statement": "explicit synthetic statement", "occurred_at": NOW}
        base = self.app.qa.sources.list_current(current_read_scopes=["A"], now=NOW)["sources"][0]
        self.item = {"source_key": {"namespace": "synthetic-test", "upstream_source_id": "supplement"}, "document": deepcopy(base["document"]), "trusted_source": deepcopy(base["trusted_source"]), "read_scopes": ["A"], "ingested_at": NOW}
        self.item["document"]["published_at"] = NOW
        self.command = {"command_id": "command", "event_id": "event", "source_item": self.item, "created_at": NOW}

    def tearDown(self):
        self.context.__exit__(None, None, None)
        self.temp.cleanup()

    def ready(self):
        self.assertEqual(self.app.confirm(self.event, auth=self.auth, now=NOW)["status"], "input_recorded")
        self.assertEqual(self.app.publish("issue", self.command, auth=self.auth, now=NOW)["status"], "publication_linked")

    def resume(self, **kwargs):
        args = {"issue_id": "issue", "event_id": "event", "command_id": "command", "attempt_id": "attempt", "auth": self.auth, "now": NOW}
        args.update(kwargs)
        return self.app.resume(**args)

    def test_success_parent_union_original_question_supplement_and_reopen(self):
        self.ready()
        value = self.resume()
        self.assertEqual(value["status"], "completed")
        new = self.app.qa.history.read_record(value["answer"]["record_id"], **self.identity)["record"]
        old = self.app.qa.history.read_record(self.rid, **self.identity)["record"]
        self.assertEqual(new["parent_record_ids"], [self.rid])
        self.assertTrue(set(map(encoded, old["dependencies"])) <= set(map(encoded, new["dependencies"])))
        self.assertEqual((new["question"], new["session_id"], new["owner_id"]), (old["question"], old["session_id"], "u"))
        self.assertTrue(any(r["source_key"] == self.item["source_key"] for r in value["answer"]["citations"]))
        self.assertEqual(self.app.status("issue", auth=self.auth, now=NOW)["status"], "pending")
        self.assertEqual(self.resume()["model_calls"], 0)
        self.assertEqual(len(self.stub.calls), 2)
        with resume_cli.application(self.runtime, self.config, self.stub) as (app, auth):
            self.assertEqual(app.read_attempt("attempt", auth=auth, now=NOW)["status"], "completed")

    def test_no_input_and_unpublished_are_zero_calls(self):
        self.assertEqual(self.resume()["status"], "not_ready")
        self.app.confirm(self.event, auth=self.auth, now=NOW)
        self.assertEqual(self.resume()["model_calls"], 0)
        self.assertEqual(len(self.stub.calls), 1)

    def test_wrong_issue_event_command_and_other_owner_zero_calls(self):
        self.ready()
        for override in ({"issue_id": "different"}, {"event_id": "different"}, {"command_id": "different"}, {"auth": {"principal_id": "other", "authenticated": True}}):
            self.assertEqual(self.resume(**override)["model_calls"], 0)
        self.assertEqual(len(self.stub.calls), 1)
        self.app.create(self.rid, "issue2", "gap", ["A"], auth=self.auth, now=NOW)
        self.app.confirm(self.event | {"issue_id": "issue2", "event_id": "event2"}, auth=self.auth, now=NOW)
        alternate = deepcopy(self.command)
        alternate.update(command_id="command2", event_id="event2")
        alternate["source_item"]["source_key"]["upstream_source_id"] = "supplement2"
        self.assertEqual(self.app.publish("issue2", alternate, auth=self.auth, now=NOW)["status"], "publication_linked")
        self.assertEqual(self.resume(event_id="event2", command_id="command2")["model_calls"], 0)
        self.assertEqual(len(self.stub.calls), 1)

    def test_current_new_context_inherits_old_version_dependency(self):
        self.ready()
        old_record = self.app.qa.history.read_record(self.rid, **self.identity)["record"]
        source = self.app.qa.sources.read_current(old_record["dependencies"][0]["source_key"], current_read_scopes=["A", "common"], now=NOW)
        changed = {key: deepcopy(source[key]) for key in ("document", "trusted_source")}
        changed["source_key"] = deepcopy(old_record["dependencies"][0]["source_key"])
        changed.update(ingested_at=LATER, read_scopes=[source["document"]["project"]])
        changed["document"]["title"] += " updated"
        self.assertEqual(self.app.qa.sources.publish_batch([changed])["status"], "published")
        value = self.resume(now=LATER)
        self.assertEqual(value["status"], "completed")
        record = self.app.qa.history.read_record(value["answer"]["record_id"], **(self.identity | {"now": LATER}))["record"]
        self.assertTrue(set(map(encoded, old_record["dependencies"])) < set(map(encoded, record["dependencies"])))
        context = json.loads(self.stub.calls[-1][1]["content"])
        self.assertTrue(any(d["document"]["title"].endswith(" updated") for d in context["documents"]))
        self.assertEqual(self.stub.calls[-1][-1]["content"], "original exact question?")

    def test_wrong_project_publication_rejected(self):
        self.app.confirm(self.event, auth=self.auth, now=NOW)
        changed = deepcopy(self.command)
        changed["source_item"]["document"]["project"] = "B"
        self.assertEqual(self.app.publish("issue", changed, auth=self.auth, now=NOW)["status"], "unavailable")
        self.assertEqual(len(self.stub.calls), 1)

    def test_rollback_clock_and_expired_auth_zero_calls(self):
        self.ready()
        self.assertEqual(self.resume(now="2026-12-03T13:59:59+08:00")["model_calls"], 0)
        grant = deepcopy(self.config["principals"]["u"]["confirmation"])
        grant["valid_to"] = LATER
        self.app.registry.set("u", grant)
        self.assertEqual(self.resume(now=LATER)["model_calls"], 0)
        self.assertEqual(len(self.stub.calls), 1)

    def test_revocation_and_active_version_change_zero_calls(self):
        self.ready()
        changed = deepcopy(self.item)
        changed["document"]["title"] = "replacement version"
        changed["ingested_at"] = LATER
        self.assertEqual(self.app.qa.sources.publish_batch([changed])["status"], "published")
        self.assertEqual(self.resume(now=LATER)["model_calls"], 0)
        self.assertEqual(len(self.stub.calls), 1)

    def test_old_dependency_revocation_blocks_parent_and_result(self):
        self.ready()
        answer = self.resume()
        old = self.app.qa.sources.list_current(current_read_scopes=["A"], now=NOW)["sources"][0]
        self.assertEqual(self.app.qa.sources.publish_batch([{key: deepcopy(old[key]) for key in ("source_key", "document", "trusted_source")} | {"ingested_at": LATER, "read_scopes": []}])["status"], "published")
        self.assertEqual(self.app.read_attempt("attempt", auth=self.auth, now=LATER)["status"], "unavailable")
        self.assertEqual(self.app.qa.read_history(answer["answer"]["record_id"], **(self.identity | {"now": LATER}))["status"], "unavailable")
        self.assertEqual(self.resume(now=LATER)["model_calls"], 0)

    def test_failed_model_and_uncited_supplement_never_auto_retry(self):
        self.ready()
        with patch.object(self.stub, "generate", side_effect=RuntimeError("synthetic failure")) as generate:
            failed = self.resume()
            self.assertEqual(failed["status"], "incomplete")
            self.assertEqual(failed["model_calls"], 1)
            self.assertEqual(self.resume()["model_calls"], 0)
            self.assertEqual(generate.call_count, 1)
        self.app.qa.adapter = OfflineQAStub()
        uncited = self.resume(attempt_id="new")
        self.assertEqual(uncited["status"], "incomplete")
        self.assertEqual(uncited["model_calls"], 1)

    def test_parent_different_session_rejected_before_adapter(self):
        value = self.app.qa.ask("q", "A", "different", parent_record_ids=[self.rid], **self.identity)
        self.assertEqual((value["status"], value["model_calls"]), ("unavailable", 0))

    def test_binding_failure_reports_incomplete_after_model(self):
        self.ready()
        # Fail only the result association, after QA history has committed.
        self.app.db.execute("CREATE TRIGGER test_no_result BEFORE UPDATE ON app_resume_attempts BEGIN SELECT RAISE(ABORT,'test association failure'); END")
        value = self.resume()
        self.assertEqual((value["status"], value["model_calls"]), ("incomplete", 1))
        replay = self.resume()
        self.assertEqual(replay["status"], "started")
        self.assertEqual(replay["original_model_calls"], "unknown")
        self.assertEqual(len(self.stub.calls), 2)

    def test_full_actual_cli_demo(self):
        summary = demo.demo(Path(self.temp.name) / "full-demo", demo.EvidenceStub())
        self.assertTrue(summary["passed"])
        self.assertEqual(summary["actual_calls"], 2)

    def test_cli_fake_gateway_shared_two_calls_and_explicit_guard(self):
        from byte_app.gateway import GatewayAdapter
        env = Path(self.temp.name) / "fake.env"
        env.write_text("OPENAI_API_KEY=fake-key-only\nOPENAI_BASE_URL=https://gateway.invalid/custom/v1\n", encoding="utf8")
        stub = demo.EvidenceStub()
        class Reply:
            def __init__(self, content): self.content = content
            def __enter__(self): return self
            def __exit__(self, *args): pass
            def getcode(self): return 200
            def read(self, limit): return json.dumps({"choices": [{"finish_reason": "stop", "message": {"content": self.content}}], "usage": {"prompt_tokens": 12, "completion_tokens": 10}}).encode()[:limit]
        class Opener:
            def open(self, request, timeout): return Reply(stub.generate(json.loads(request.data)["messages"]).content)
        adapter = GatewayAdapter(env_file=env, model="gpt-6.1-sol", reasoning_effort="low", max_completion_tokens=1024, timeout=10, opener=Opener())
        summary = demo.demo(Path(self.temp.name) / "fake-gateway", adapter, allow_real=True)
        self.assertTrue(summary["passed"])
        self.assertEqual(adapter.request_count, 2)
        cfg = self.runtime / "operator.json"
        cfg.write_text(json.dumps(self.config), encoding="utf8")
        with patch("byte_app.gateway.GatewayAdapter") as construct, redirect_stdout(io.StringIO()):
            code = resume_cli.main(["resume", "--runtime", str(self.runtime), "--config", str(cfg), "--now", NOW, "--adapter", "gateway"])
        self.assertEqual(code, 2)
        self.assertFalse(construct.called)


if __name__ == "__main__": unittest.main()
