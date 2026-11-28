"""Offline fault tests: real temporary Git repos, mocked model calls only."""
import copy
import importlib.util
import json
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch, MagicMock

MODULE = Path(__file__).resolve().parents[1] / "tools/duet.py"
spec = importlib.util.spec_from_file_location("duet", MODULE)
d = importlib.util.module_from_spec(spec)
spec.loader.exec_module(d)


class ProtocolTests(unittest.TestCase):
    def setUp(self):
        self.request = dict(request_id="r1", task_id="T01", role="reviewer", expected_commit="abc")
        self.result = dict(self.request, decision="PASS", summary="ok", evidence=["test command passed"], issues=[])

    def test_valid_pass(self):
        self.assertEqual(d.validate_result(self.result, self.request)["decision"], "PASS")

    def test_stale_request_and_commit(self):
        for field in self.request:
            with self.subTest(field=field), self.assertRaises(d.Halt):
                d.validate_result(dict(self.result, **{field: "wrong"}), self.request)

    def test_completion_is_not_acceptance(self):
        with self.assertRaises(d.Halt):
            d.validate_result(dict(self.result, decision="turn.completed"), self.request)

    def test_role_cannot_self_accept(self):
        req = dict(self.request, role="developer")
        with self.assertRaises(d.Halt):
            d.validate_result(dict(self.result, role="developer"), req)

    def test_missing_evidence_or_issue(self):
        for value in [dict(self.result, evidence=[]), dict(self.result, decision="REJECT", issues=[]), dict(self.result, evidence="passed")]:
            with self.assertRaises(d.Halt):
                d.validate_result(value, self.request)
        with self.assertRaises(d.Halt):
            d.validate_result(dict(self.result, issues=["unresolved"]), self.request)

    def test_invalid_json_events_and_missing_completion(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "events.jsonl"
            path.write_text('{"type":"thread.started","thread_id":"id"}\n', encoding="utf-8")
            with self.assertRaises(d.Halt):
                d.parse_events(path, "id")
            path.write_text('not json', encoding="utf-8")
            with self.assertRaises(ValueError):
                d.parse_events(path, "id")

    def test_failed_event_overrides_completion(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "events.jsonl"
            events = [{"type": "thread.started", "thread_id": "id"}, {"type": "error"}, {"type": "turn.completed"}]
            path.write_text("\n".join(map(json.dumps, events)), encoding="utf-8")
            with self.assertRaises(d.Halt):
                d.parse_events(path, "id")

    def test_repair_cap(self):
        state = dict(task_index=0, head="abc", completed=[], revisions=3)
        d.apply_review(state, dict(self.result, decision="REJECT", issues=["bug"]), 3)
        self.assertEqual(state["status"], "blocked")

    def test_allowed_paths_and_secret_extensions(self):
        for path in ["../src/a.py", "docs/gold.md", "src/.env", "src/token.key"]:
            self.assertFalse(d.allowed_change(path, ["src/"]))
        self.assertTrue(d.allowed_change("src/runner.py", ["src/"]))

    def test_exclusive_lock(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "lock"
            with d.lock(path):
                code = "import runpy,sys; m=runpy.run_path(sys.argv[1]);\nwith m['lock'](__import__('pathlib').Path(sys.argv[2])): print('acquired')"
                proc = subprocess.run([d.sys.executable, "-c", code, str(MODULE), str(path)], capture_output=True)
                self.assertNotEqual(proc.returncode, 0)
            with d.lock(path):
                pass


class WorkflowTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        (self.root / ".coordination").mkdir()
        cfg = {
            "scope": "offline", "frozen": [".coordination/config.json", ".coordination/developer.md", ".coordination/reviewer.md"],
            "limits": {"run_seconds": 60, "turn_seconds": 30, "max_agent_turns": 8, "max_revisions": 3},
            "tasks": [{"id": "T01", "allowed_paths": ["src/"]}],
            "threads": {"developer": "dev", "reviewer": "review"},
        }
        d.write(self.root / ".coordination/config.json", cfg)
        for role in ["developer", "reviewer"]:
            (self.root / f".coordination/{role}.md").write_text(role, encoding="utf-8")
        (self.root / ".gitignore").write_text(".coordination/runtime/\n.coordination/approval.json\n.coordination/state.json\n.coordination/pause\n.coordination/runner.lock\n", encoding="utf-8")
        d.git(self.root, "init", "-q")
        d.git(self.root, "add", ".")
        d.git(self.root, "-c", "user.name=sumire", "-c", "user.email=sumire@localhost", "commit", "-qm", "test baseline")
        self.dev_calls = 0

    def approve(self):
        d.write(self.root / ".coordination/approval.json", {"approved_by": "sumire", "fingerprint": d.fingerprint(self.root)[0], "base_commit": d.git(self.root, "rev-parse", "HEAD")})

    def fake(self, root, role, task_id, commit, prompt, cwd, timeout):
        if role == "developer":
            self.dev_calls += 1
            (root / "src").mkdir(exist_ok=True)
            (root / "src/result.py").write_text(f"value = {self.dev_calls}\n", encoding="utf-8")
        else:
            self.assertEqual(d.git(cwd, "rev-parse", "HEAD"), commit)
            self.assertNotEqual(cwd, root)
        return {"decision": "READY" if role == "developer" else "PASS", "evidence": ["offline test"], "issues": []}, "mocked-transport"

    def test_no_approval_never_dispatches(self):
        with patch.object(d, "invoke") as invoke, self.assertRaises(d.Halt):
            d.run(self.root)
        invoke.assert_not_called()

    def test_changed_contract_invalidates_approval(self):
        self.approve()
        (self.root / ".coordination/developer.md").write_text("changed", encoding="utf-8")
        with patch.object(d, "invoke") as invoke, self.assertRaises(d.Halt):
            d.run(self.root)
        invoke.assert_not_called()

    def test_real_git_delivery_and_independent_review(self):
        self.approve()
        with patch.object(d, "invoke", side_effect=self.fake):
            state = d.run(self.root)
        self.assertEqual(state["status"], "completed")
        self.assertEqual(state["agent_turns"], 2)
        self.assertEqual(len(state["completed"]), 1)
        self.assertFalse(d.changes(self.root))

    def test_reject_repair_then_pass(self):
        self.approve()
        def invoke(*args):
            result, artifact = self.fake(*args)
            if args[1] == "reviewer" and self.dev_calls == 1:
                result.update(decision="REJECT", issues=["synthetic test defect; not project evidence"])
            return result, artifact
        with patch.object(d, "invoke", side_effect=invoke):
            state = d.run(self.root)
        self.assertEqual(state["status"], "completed")
        self.assertEqual(state["agent_turns"], 4)
        self.assertEqual(self.dev_calls, 2)

    def test_pause_and_resume_preserves_stage(self):
        self.approve()
        def invoke(*args):
            value = self.fake(*args)
            (self.root / ".coordination/pause").touch()
            return value
        with patch.object(d, "invoke", side_effect=invoke):
            state = d.run(self.root)
        self.assertEqual(state["status"], "paused")
        self.assertEqual(state["phase"], "reviewer")
        (self.root / ".coordination/pause").unlink()
        with patch.object(d, "invoke", side_effect=self.fake):
            self.assertEqual(d.run(self.root)["status"], "completed")
        self.assertEqual(self.dev_calls, 1)

    def test_crash_requires_explicit_recovery(self):
        self.approve()
        with patch.object(d, "invoke", side_effect=d.Halt("simulated process failure")), self.assertRaises(d.Halt):
            d.run(self.root)
        self.assertEqual(d.state_load(self.root)["status"], "inflight")
        with patch.object(d, "invoke") as invoke, self.assertRaises(d.Halt):
            d.run(self.root)
        invoke.assert_not_called()
        d.main(["recover", "--head", d.git(self.root, "rev-parse", "HEAD"), "--confirm", "inspected-and-retry"], self.root)
        with patch.object(d, "invoke", side_effect=self.fake):
            self.assertEqual(d.run(self.root)["status"], "completed")

    def test_out_of_scope_change_is_not_committed(self):
        self.approve()
        head = d.git(self.root, "rev-parse", "HEAD")
        def invoke(*args):
            value = self.fake(*args)
            (self.root / "unrelated.txt").write_text("keep this evidence")
            return value
        with patch.object(d, "invoke", side_effect=invoke), self.assertRaises(d.Halt):
            d.run(self.root)
        self.assertEqual(d.git(self.root, "rev-parse", "HEAD"), head)
        self.assertTrue((self.root / "unrelated.txt").exists())

    def test_turn_budget_and_pause_prevent_dispatch(self):
        self.approve()
        state = d.state_load(self.root)
        state["agent_turns"] = 8
        d.state_save(self.root, state)
        with patch.object(d, "invoke") as invoke:
            self.assertEqual(d.run(self.root)["status"], "paused")
        invoke.assert_not_called()

    def test_dirty_workspace_prevents_dispatch(self):
        self.approve()
        (self.root / "other.txt").write_text("unrelated")
        with patch.object(d, "invoke") as invoke, self.assertRaises(d.Halt):
            d.run(self.root)
        invoke.assert_not_called()

    def test_extra_commit_after_approval_rejected(self):
        self.approve()
        (self.root / "unreviewed.txt").write_text("new")
        d.git(self.root, "add", "unreviewed.txt")
        d.git(self.root, "-c", "user.name=sumire", "-c", "user.email=sumire@localhost", "commit", "-qm", "unreviewed")
        with patch.object(d, "invoke") as invoke, self.assertRaises(d.Halt):
            d.run(self.root)
        invoke.assert_not_called()

    def test_lost_state_does_not_reset_budget(self):
        self.approve()
        state = d.state_load(self.root)
        state["agent_turns"] = 4
        d.state_save(self.root, state)
        (self.root / ".coordination/state.json").unlink()
        with self.assertRaises(d.Halt):
            d.state_load(self.root)
        with self.assertRaises(d.Halt):
            d.main(["approve", "--by", "sumire", "--fingerprint", d.fingerprint(self.root)[0], "--confirm", "approve-offline-batch"], self.root)

    def test_staged_and_worktree_cancel_cannot_hide(self):
        self.approve()
        path = self.root / ".gitignore"
        original = path.read_text()
        path.write_text(original + "secret-change\n")
        d.git(self.root, "add", ".gitignore")
        path.write_text(original)
        self.assertIn(".gitignore", d.changes(self.root))
        head = d.git(self.root, "rev-parse", "HEAD")
        with self.assertRaises(d.Halt):
            d.commit_delivery(self.root, {"id": "T01", "allowed_paths": ["src/"]}, {}, head)
        self.assertEqual(head, d.git(self.root, "rev-parse", "HEAD"))

    def app_response(self, envelope, decision):
        result = {key: envelope[key] for key in ["request_id", "task_id", "role", "expected_commit"]}
        result.update(decision=decision, summary="mocked response", evidence=["offline validation"], issues=[])
        path = self.root / ".coordination/runtime" / envelope["request_id"] / "response.json"
        d.write(path, result)
        return path

    def test_app_dispatch_accept_and_idempotent_receive(self):
        self.approve()
        env = d.prepare_app(self.root)
        self.assertEqual(env["role"], "developer")
        with self.assertRaises(d.Halt):
            d.prepare_app(self.root)
        with self.assertRaises(d.Halt):
            d.prepare_app(self.root, "developer")
        (self.root / "src").mkdir()
        (self.root / "src/output.py").write_text("value = 1\n")
        response = self.app_response(env, "READY")
        self.assertEqual(d.accept_app(self.root, env["request_id"], response)["phase"], "reviewer")
        self.assertEqual(d.accept_app(self.root, env["request_id"], response)["status"], "already_accepted")
        review = d.prepare_app(self.root)
        self.assertEqual(review["role"], "reviewer")
        response = self.app_response(review, "PASS")
        self.assertEqual(d.accept_app(self.root, review["request_id"], response)["status"], "completed")

    def test_app_reject_repair_pass(self):
        self.approve()
        for decision in ["READY", "REJECT", "READY", "PASS"]:
            env = d.prepare_app(self.root)
            response = self.app_response(env, decision)
            if decision == "REJECT":
                value = d.read(response)
                value["issues"] = ["synthetic fault for controller test"]
                d.write(response, value)
            state = d.accept_app(self.root, env["request_id"], response)
        self.assertEqual(state["status"], "completed")
        self.assertEqual(state["agent_turns"], 4)

    def test_app_probe_does_not_approve_or_create_run_state(self):
        env = d.prepare_app(self.root, "developer")
        self.assertEqual(d.accept_app(self.root, env["request_id"], self.app_response(env, "ACK"))["status"], "communication_passed")
        self.assertFalse((self.root / ".coordination/approval.json").exists())
        self.assertFalse((self.root / ".coordination/state.json").exists())

    def test_app_pause_and_elapsed_budget(self):
        self.approve()
        (self.root / ".coordination/pause").touch()
        self.assertEqual(d.prepare_app(self.root)["status"], "paused")
        (self.root / ".coordination/pause").unlink()
        state = d.state_load(self.root)
        state["started_at_epoch"] = 0
        d.state_save(self.root, state)
        self.assertEqual(d.prepare_app(self.root)["status"], "paused")

    def test_expired_developer_delivery_is_not_committed(self):
        self.approve()
        env = d.prepare_app(self.root)
        before = d.git(self.root, "rev-parse", "HEAD")
        (self.root / "src").mkdir()
        (self.root / "src/result.py").write_text("value = 1\n")
        response = self.app_response(env, "READY")
        with patch.object(d.time, "time", return_value=env["deadline_epoch"] + 1):
            state = d.accept_app(self.root, env["request_id"], response)
        self.assertEqual(state["status"], "blocked")
        self.assertEqual(d.git(self.root, "rev-parse", "HEAD"), before)
        self.assertTrue((self.root / "src/result.py").exists())

    def test_expired_review_does_not_pass_and_completed_receive_is_idempotent(self):
        self.approve()
        env = d.prepare_app(self.root)
        response = self.app_response(env, "READY")
        d.accept_app(self.root, env["request_id"], response)
        with patch.object(d.time, "time", return_value=env["deadline_epoch"] + 1000):
            self.assertEqual(d.accept_app(self.root, env["request_id"], response)["status"], "already_accepted")
        env = d.prepare_app(self.root)
        response = self.app_response(env, "PASS")
        with patch.object(d.time, "time", return_value=env["deadline_epoch"] + 1):
            state = d.accept_app(self.root, env["request_id"], response)
        self.assertEqual(state["status"], "blocked")
        self.assertFalse(state["completed"])

    def test_app_deadline_is_minimum_of_turn_and_batch(self):
        self.approve()
        state = d.state_load(self.root)
        state["started_at_epoch"] = d.time.time() - 55
        d.state_save(self.root, state)
        env = d.prepare_app(self.root)
        self.assertAlmostEqual(env["deadline_epoch"], state["started_at_epoch"] + 60, places=3)

    def test_timeout_failed_termination_is_bounded_and_blocks_recovery(self):
        self.approve()
        process = MagicMock(pid=987654)
        process.communicate.side_effect = subprocess.TimeoutExpired("fake", 1)
        process.wait.side_effect = subprocess.TimeoutExpired("fake", 10)
        with patch.object(d, "codex_command", return_value=["fake"]), patch.object(d.subprocess, "Popen", return_value=process), patch.object(d.subprocess, "run", return_value=MagicMock(returncode=1)), self.assertRaises(d.Halt):
            d.invoke(self.root, "developer", "COMM", "communication-only", "test", timeout=1)
        process.wait.assert_called_once_with(timeout=10)
        self.assertTrue((self.root / ".coordination/runtime/uncertain-process.json").exists())
        with self.assertRaises(d.Halt):
            d.approval_check(self.root)


if __name__ == "__main__":
    unittest.main()
