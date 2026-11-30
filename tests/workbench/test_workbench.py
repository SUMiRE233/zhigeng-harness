import importlib.util
import json
from pathlib import Path
import sqlite3
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
from byte_app.workbench import Workbench, Index, LazyAdapter, bootstrap, now, main
from byte_app.resume import EvidenceStub
from byte_app.resume_cli import application

spec = importlib.util.spec_from_file_location("t13_driver", ROOT / "evaluation/app/demo_workbench.py")
driver = importlib.util.module_from_spec(spec)
spec.loader.exec_module(driver)


class WorkbenchTests(unittest.TestCase):
    def setUp(self):
        root = ROOT / ".coordination/runtime"
        root.mkdir(parents=True, exist_ok=True)
        self.temp = tempfile.TemporaryDirectory(dir=root)
        self.runtime = Path(self.temp.name) / "workspace"
        self.text = Path(self.temp.name) / "input.txt"
        self.text.write_text("PRIVATE BODY 本人合成参数未设定。", encoding="utf8")
        self.supplement = Path(self.temp.name) / "supplement.txt"
        self.supplement.write_text("本人合成参数明确设为17，不是组织批准。", encoding="utf8")

    def tearDown(self): self.temp.cleanup()

    def run_menu(self, lines, **kwargs):
        iterator, output = iter(lines), []
        def read(prompt):
            output.append(prompt)
            try: return next(iterator)
            except StopIteration: raise EOFError()
        workbench = Workbench(self.runtime, reader=read, writer=output.append, **kwargs)
        self.assertEqual(workbench.run(), 0)
        return "\n".join(output)

    def setup_lines(self):
        return ["1", "PRIVATE TITLE", str(self.text), "导入", "2", "PRIVATE QUESTION?", "4", "1", "PRIVATE GAP", "5", "1", "本人明确输入17", "6", "1", "本人补充", str(self.supplement), "发布"]

    def test_actual_stdin_three_process_driver(self):
        # Unique persistent runtime evidence; driver intentionally does not delete.
        result = driver.drive()
        self.assertTrue(result["passed"])
        self.assertEqual((result["process_count"], result["exit_codes"], result["conservative_call_reservations"]), (3, [0, 0, 0], 2))
        runtime = ROOT / ".coordination/runtime/workbench" / result["workspace"]
        self.assertTrue((runtime / "phase-3.stdout.txt").is_file())

    def test_cancel_missing_file_empty_eof_and_no_material_zero_calls(self):
        factory = Mock()
        output = self.run_menu(["2", "no material", "1", "title", "does-not-exist.txt", "1", "", "0"], mode="gateway", factory=factory)
        self.assertIn("未保存回答", output)
        self.assertIn("无法读取", output)
        factory.assert_not_called()
        index = Index(self.runtime)
        self.assertEqual(index.count("gateway"), 0)
        index.db.close()
        self.run_menu([], mode="gateway", factory=factory)
        factory.assert_not_called()

    def test_import_cancel_and_publish_cancel_do_not_create_sources_or_calls(self):
        self.run_menu(["1", "title", str(self.text), "取消", "0"])
        config = json.loads((self.runtime / "operator.json").read_text(encoding="utf8"))
        with application(self.runtime, config, EvidenceStub()) as (app, auth):
            self.assertEqual(app.qa.sources.list_current(current_read_scopes=["A"], now=now())["sources"], [])
        lines = self.setup_lines()[:-1] + ["取消", "7", "1", "0"]
        output = self.run_menu(lines)
        self.assertIn("已取消发布", output)
        self.assertIn("尚未就绪", output)
        index = Index(self.runtime)
        issue = index.db.execute("SELECT * FROM issues").fetchone()
        self.assertTrue(issue["event_id"])
        self.assertIsNone(issue["command_id"])
        self.assertEqual(index.count("stub"), 1)
        index.db.close()
        with application(self.runtime, config, EvidenceStub()) as (app, auth):
            self.assertEqual(len(app.qa.sources.list_current(current_read_scopes=["A"], now=now())["sources"]), 1)

    def test_gateway_budget_is_lazy_and_conservative_across_reopen(self):
        bootstrap(self.runtime)
        index = Index(self.runtime)
        factory = Mock(side_effect=RuntimeError("synthetic construction failure"))
        lazy = LazyAdapter(index, self.runtime, "gateway", factory)
        factory.assert_not_called()
        for _ in range(6):
            with self.assertRaises(RuntimeError): lazy.generate([])
        self.assertEqual(index.count("gateway"), 6)
        self.assertEqual({r[0] for r in index.db.execute("SELECT status FROM calls")}, {"unknown"})
        index.db.executemany("INSERT INTO calls VALUES (?,'gateway','unknown')", [("quota-seed-"+str(i),) for i in range(993)])
        index.db.close()
        reopened = Index(self.runtime)
        second = Mock()
        with self.assertRaisesRegex(RuntimeError, "workspace_request_limit"):
            LazyAdapter(reopened, self.runtime, "gateway", second).generate([])
        second.assert_not_called()
        self.assertEqual(reopened.count("gateway"), 999)
        reopened.db.close()

    def test_gateway_opt_in_and_viewing_never_constructs(self):
        with patch("byte_app.workbench.Workbench") as construct:
            self.assertEqual(main(["--adapter", "gateway"]), 2)
            construct.assert_not_called()
        factory = Mock()
        self.run_menu(["3", "5", "0"], mode="gateway", factory=factory)
        factory.assert_not_called()

    def test_reopen_current_authorization_no_cached_sensitive_content(self):
        self.run_menu(self.setup_lines() + ["0"])
        config = json.loads((self.runtime / "operator.json").read_text(encoding="utf8"))
        config["principals"]["personal-local"]["confirmation"]["active"] = False
        (self.runtime / "operator.json").write_text(json.dumps(config), encoding="utf8")
        output = self.run_menu(["3", "5", "8", "0"])
        for fragment in ("PRIVATE BODY", "PRIVATE TITLE", "PRIVATE QUESTION", "PRIVATE GAP"):
            self.assertNotIn(fragment, output)
        index = Index(self.runtime)
        dumped = "\n".join(index.db.iterdump())
        self.assertNotIn("PRIVATE", dumped)
        self.assertNotIn("OPENAI", dumped)
        self.assertEqual(index.count("stub"), 1)
        index.db.close()

    def test_failed_model_attempt_persists_and_same_attempt_does_not_retry(self):
        class FailingSecond(EvidenceStub):
            def generate(self, messages):
                if self.calls: raise RuntimeError("synthetic model failure")
                return super().generate(messages)
        self.run_menu(self.setup_lines() + ["7", "1", "7", "1", "", "0"], factory=FailingSecond)
        index = Index(self.runtime)
        self.assertEqual(index.count("stub"), 2)
        self.assertEqual(index.db.execute("SELECT status FROM attempts").fetchone()[0], "incomplete")
        index.db.close()
        factory = Mock()
        self.run_menu(["7", "1", "", "0"], factory=factory)
        factory.assert_not_called()

    def test_source_acl_revoked_reopen_hides_history_gap_and_original(self):
        self.run_menu(self.setup_lines() + ["0"])
        config = json.loads((self.runtime / "operator.json").read_text(encoding="utf8"))
        with application(self.runtime, config, EvidenceStub()) as (app, auth):
            sources = app.qa.sources.list_current(current_read_scopes=["A"], now=now())["sources"]
            source = next(s for s in sources if s["document"]["title"] == "PRIVATE TITLE")
            item = {key: source[key] for key in ("source_key", "document", "trusted_source")}
            item.update(ingested_at=now(), read_scopes=[])
            self.assertEqual(app.qa.sources.publish_batch([item])["status"], "published")
        output = self.run_menu(["3", "1", "5", "1", "8", "1", "0"])
        self.assertIn("当前不可用", output)
        for fragment in ("PRIVATE BODY", "PRIVATE TITLE", "PRIVATE QUESTION", "PRIVATE GAP"):
            self.assertNotIn(fragment, output)

    def test_result_index_failure_is_unknown_then_replays_without_model(self):
        self.run_menu(self.setup_lines() + ["0"])
        index = Index(self.runtime)
        index.db.execute("CREATE TRIGGER test_link_fail BEFORE UPDATE ON attempts BEGIN SELECT RAISE(ABORT,'synthetic result association failure'); END")
        index.db.close()
        self.run_menu(["7", "1", "0"])
        index = Index(self.runtime)
        self.assertEqual(index.db.execute("SELECT status FROM attempts").fetchone()[0], "unknown")
        self.assertEqual(index.count("stub"), 2)
        index.db.execute("DROP TRIGGER test_link_fail")
        index.db.close()
        factory = Mock()
        output = self.run_menu(["7", "1", "0"], factory=factory)
        factory.assert_not_called()
        self.assertIn("本次模型入口次数 0", output)
        index = Index(self.runtime)
        self.assertEqual(index.db.execute("SELECT status FROM attempts").fetchone()[0], "completed")
        index.db.close()


if __name__ == "__main__": unittest.main()
