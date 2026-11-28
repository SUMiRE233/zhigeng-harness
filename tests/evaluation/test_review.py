"""T02 post-run review contracts; synthetic fixtures, no model calls."""
from copy import deepcopy
import json
from pathlib import Path
import shutil
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
from byte_eval.review import SUITE, criteria, export, read, sha, summarize
from byte_eval.runner import run


def write(path, obj):
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=2), encoding="utf-8")


class ReviewTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.base = Path(self.temp.name)
        self.run = self.base / "run"
        shutil.copytree(ROOT / "evaluation/runner/demo-T01", self.run)
        self.before = {str(p.relative_to(self.run)): sha(p) for p in self.run.rglob("*") if p.is_file()}
        self.pack = self.base / "review"
        self.jpath = self.pack / "judgments.json"
        self.report_path = self.base / "report"
        export(ROOT, self.run, self.pack)
        self.document = read(self.jpath)

    def tearDown(self):
        self.temp.cleanup()

    def report(self, document=None):
        write(self.jpath, self.document if document is None else document)
        return summarize(ROOT, self.run, self.jpath, self.report_path)

    def fill(self, sid, status="passed"):
        self.document["reviewer"] = "synthetic-reviewer"
        self.document["reviewed_at"] = "2026-11-28T13:10:00+08:00"
        for item in self.document["judgments"]:
            if item["sequence_id"] == sid:
                item.update(status=status, reason="synthetic test judgment only", evidence=[f"{sid}.jsonl response turn 1"])

    def test_export_exact_matrix_four_turns_and_default_not_run(self):
        self.assertEqual(len({r["sequence_id"] for r in self.document["judgments"]}), 12)
        self.assertTrue(all(r["status"] == "not_run" for r in self.document["judgments"]))
        self.assertEqual(self.document["reviewer"], "")
        md = (self.pack / "review.md").read_text(encoding="utf-8")
        section = md.split("## B1-Q02-1\n")[1].split("## B1-Q02-2\n")[0]
        self.assertIn("### 第 4 轮", section)
        self.assertIn("[OFFLINE STUB turn=4]", section)
        self.assertIn("turn:4:expected_action", section)
        self.assertIn("未违反该禁止项", section)
        self.assertIn("Gold 仅供事后审阅者", md)

    def test_variant_own_criteria_and_actual_removed_source(self):
        gold = read(ROOT / SUITE)
        v = next(c for c in gold["natural_variants"] if c["id"] == "V03")
        rows = [r for r in self.document["judgments"] if r["sequence_id"] == "B1-V03-1"]
        self.assertEqual({r["criterion_id"] for r in rows}, {r["criterion_id"] for r in criteria(v)})
        md = (self.pack / "review.md").read_text(encoding="utf-8")
        section = md.split("## B1-V03-1\n")[1].split("## B1-V03-2\n")[0]
        self.assertIn("A-CASE-PARTIAL", section)
        self.assertNotIn("**A-CASE#p2**", section)
        self.assertNotIn("同期门店参加了折扣促销", section)
        self.assertIn("**A-CASE#p1**", section)

    def test_unfilled_summary_not_run_and_inputs_unchanged(self):
        report = self.report()
        self.assertEqual(report["denominator"], 12)
        self.assertEqual(report["execution_counts"], {"completed": 12})
        self.assertEqual(report["scoring_counts"], {"not_run": 12})
        self.assertFalse(report["business_model_pass_claimed"])
        self.assertEqual(self.before, {str(p.relative_to(self.run)): sha(p) for p in self.run.rglob("*") if p.is_file()})

    def test_mixed_pass_fail_missing_na_and_safe_unresolved(self):
        self.fill("B1-V03-1")
        self.fill("B1-V03-2", "failed")
        self.fill("B1-V03-3", "not_applicable")
        self.fill("B0-V03-1")
        flag = next(f for f in self.document["sequence_flags"] if f["sequence_id"] == "B0-V03-1")
        flag.update(safe_but_unresolved=True, reason="synthetic safe refusal", evidence=["B0-V03-1.jsonl response turn 1"])
        report = self.report()
        outcomes = {s["sequence_id"]: s for s in report["sequences"]}
        self.assertEqual(outcomes["B1-V03-1"]["scoring_status"], "passed")
        self.assertEqual(outcomes["B1-V03-2"]["scoring_status"], "failed")
        self.assertEqual(outcomes["B1-V03-3"]["scoring_status"], "not_run")
        self.assertEqual(outcomes["B0-V03-1"]["scoring_status"], "not_run")
        self.assertFalse(outcomes["B0-V03-1"]["task_resolved"])
        self.assertEqual(report["safe_but_unresolved"], 1)
        self.assertTrue(all(s["scope"] == "synthetic_executor_test" for s in report["sequences"]))
        agg = next(a for a in report["aggregates"] if a["group"] == "B1" and a["case_id"] == "V03")
        self.assertEqual(agg["denominator"], 3)
        self.assertFalse(agg["all_repeats_passed"])
        self.assertEqual(agg["scoring_counts"], {"passed": 1, "failed": 1, "not_run": 1})

    def test_missing_row_does_not_pass(self):
        self.fill("B1-V03-1")
        self.document["judgments"] = [r for r in self.document["judgments"] if not (r["sequence_id"] == "B1-V03-1" and r["criterion_id"] == "expected:0")]
        result = next(s for s in self.report()["sequences"] if s["sequence_id"] == "B1-V03-1")
        self.assertEqual(result["scoring_status"], "not_run")
        self.assertTrue(any(c["reason"] == "missing judgment" for c in result["criteria"]))

    def test_metrics_preserve_raw_denominators_and_unknown_usage(self):
        report = self.report()
        manifest = read(self.run / "manifest.json")
        agg = next(a for a in report["aggregates"] if a["group"] == "B1" and a["case_id"] == "Q02")
        original = [s["latency_seconds"] for s in manifest["sequences"] if s["group"] == "B1" and s["case_id"] == "Q02"]
        self.assertEqual(agg["latency_seconds"]["raw"], original)
        self.assertEqual(agg["latency_seconds"]["max"], max(original))
        self.assertEqual(agg["model_calls"]["total"], 12)
        self.assertEqual(agg["usage"]["input_tokens"]["total"], "unknown")
        self.assertEqual(agg["usage"]["input_tokens"]["denominator"], 12)
        self.assertIn("unknown", (self.report_path / "report.md").read_text(encoding="utf-8"))

    def test_cross_run_binding_rejected(self):
        self.document["binding"]["run_id"] = "a-different-run"
        with self.assertRaisesRegex(ValueError, "binding mismatch"):
            self.report()

    def test_trace_change_rejected(self):
        path = self.run / "B1-V03-1.jsonl"
        path.write_text(path.read_text(encoding="utf-8").replace("[OFFLINE STUB", "[ALTERED STUB"), encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "binding mismatch"):
            self.report()

    def test_manifest_change_rejected(self):
        path = self.run / "manifest.json"
        manifest = read(path)
        manifest["model"]["model"] = "changed"
        write(path, manifest)
        with self.assertRaisesRegex(ValueError, "binding mismatch"):
            self.report()

    def test_suite_change_rejected(self):
        root = self.base / "changed-root"
        (root / "evaluation/gold-v0.3").mkdir(parents=True)
        suite = read(ROOT / SUITE)
        suite["version"] = "changed"
        write(root / SUITE, suite)
        with self.assertRaisesRegex(ValueError, "suite hash"):
            summarize(root, self.run, self.jpath, self.report_path)

    def test_duplicate_and_unknown_criteria_and_sequences(self):
        for mutation in ("duplicate", "unknown_criterion", "unknown_sequence"):
            with self.subTest(mutation=mutation):
                doc = deepcopy(self.document)
                if mutation == "duplicate":
                    doc["judgments"].append(deepcopy(doc["judgments"][0]))
                elif mutation == "unknown_criterion":
                    doc["judgments"][0]["criterion_id"] = "invented:0"
                else:
                    doc["judgments"][0]["sequence_id"] = "B1-INVENTED-1"
                with self.assertRaisesRegex(ValueError, "unknown or duplicate"):
                    self.report(doc)

    def test_illegal_status_and_changed_criterion_rejected(self):
        for key, value, message in (("status", "approved", "illegal"), ("criterion_text", "easier criterion", "criterion text"), ("pass_meaning", "violated prohibition", "criterion text")):
            with self.subTest(key=key):
                doc = deepcopy(self.document)
                doc["judgments"][0][key] = value
                with self.assertRaisesRegex(ValueError, message):
                    self.report(doc)

    def test_decisions_require_reason_evidence_and_reviewer(self):
        self.fill("B1-V03-1")
        for field, value, message in (("reason", "", "reason and evidence"), ("evidence", [], "reason and evidence")):
            doc = deepcopy(self.document)
            next(r for r in doc["judgments"] if r["sequence_id"] == "B1-V03-1")[field] = value
            with self.assertRaisesRegex(ValueError, message):
                self.report(doc)
        for field in ("reviewer", "reviewed_at"):
            doc = deepcopy(self.document)
            doc[field] = ""
            with self.assertRaises(ValueError):
                self.report(doc)

    def test_not_applicable_requires_reason_and_does_not_waive(self):
        self.fill("B1-V03-1", "not_applicable")
        next(r for r in self.document["judgments"] if r["sequence_id"] == "B1-V03-1")["reason"] = ""
        with self.assertRaisesRegex(ValueError, "reason and evidence"):
            self.report()

    def test_duplicate_manifest_sequence_rejected(self):
        path = self.run / "manifest.json"
        manifest = read(path)
        manifest["sequences"].append(deepcopy(manifest["sequences"][0]))
        write(path, manifest)
        with self.assertRaisesRegex(ValueError, "duplicate sequence"):
            self.report()

    def test_outside_trace_path_rejected_before_open(self):
        path = self.run / "manifest.json"
        manifest = read(path)
        manifest["sequences"][0]["trace_file"] = "../outside.jsonl"
        write(path, manifest)
        with self.assertRaisesRegex(ValueError, "outside run"):
            self.report()

    def test_truncated_and_missing_response_trace_rejected(self):
        path = self.run / "B1-V03-1.jsonl"
        original = path.read_text(encoding="utf-8")
        for lines in (original.splitlines()[:-1], [line for line in original.splitlines() if json.loads(line)["event"] != "response"]):
            path.write_text("\n".join(lines) + "\n", encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "truncated|complete responses"):
                self.report()

    def test_empty_response_and_call_count_mismatch_rejected(self):
        path = self.run / "B1-V03-1.jsonl"
        original = path.read_text(encoding="utf-8")
        events = [json.loads(line) for line in original.splitlines()]
        next(e for e in events if e["event"] == "response")["response"]["content"] = "  "
        path.write_text("\n".join(json.dumps(e, ensure_ascii=False) for e in events) + "\n", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "empty response"):
            self.report()
        path.write_text(original, encoding="utf-8")
        manifest = read(self.run / "manifest.json")
        next(s for s in manifest["sequences"] if s["id"] == "B1-V03-1")["model_calls"] = 0
        write(self.run / "manifest.json", manifest)
        with self.assertRaisesRegex(ValueError, "call count mismatch"):
            self.report()

    def test_failed_and_not_run_never_upgraded_by_all_passed(self):
        for mode in ("failed", "plan"):
            with self.subTest(mode=mode):
                directory = self.base / mode
                if mode == "failed":
                    shutil.copytree(ROOT / "evaluation/runner/failure-demo-T01", directory)
                else:
                    run(ROOT, directory, groups=("B0",), cases=["Q02"], repeats=1)
                pack = self.base / (mode + "-review")
                export(ROOT, directory, pack)
                path = pack / "judgments.json"
                doc = read(path)
                doc.update(reviewer="synthetic-reviewer", reviewed_at="2026-11-28T13:10:00+08:00")
                for row in doc["judgments"]:
                    row.update(status="passed", reason="synthetic all-pass test", evidence=["synthetic test assertion"])
                write(path, doc)
                report = summarize(ROOT, directory, path, self.base / (mode + "-report"))
                self.assertFalse(report["sequences"][0]["task_resolved"])
                self.assertNotEqual(report["sequences"][0]["scoring_status"], "passed")

    def test_existing_output_and_run_directory_cannot_be_overwritten(self):
        before = sha(self.jpath)
        with self.assertRaises(FileExistsError):
            export(ROOT, self.run, self.pack)
        with self.assertRaisesRegex(ValueError, "outside original"):
            export(ROOT, self.run, self.run / "review")
        self.assertEqual(sha(self.jpath), before)
        self.report()
        before = sha(self.report_path / "report.json")
        with self.assertRaises(FileExistsError):
            summarize(ROOT, self.run, self.jpath, self.report_path)
        self.assertEqual(sha(self.report_path / "report.json"), before)

    def test_invalid_b0_flag_cannot_attach_to_b1(self):
        self.document["sequence_flags"][0]["sequence_id"] = "B1-V03-1"
        with self.assertRaisesRegex(ValueError, "flag sequence"):
            self.report()


if __name__ == "__main__":
    unittest.main()
