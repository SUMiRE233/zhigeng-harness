"""Reviewer regressions: byte-preserving EOL compatibility and failed-call usage."""
import hashlib
import json
from pathlib import Path
import shutil
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
from byte_eval.review import SUITE, export, match_recorded_sha, read, sha, summarize
from byte_eval.runner import AdapterInfo, Response, run


def eol(path, style):
    raw = path.read_bytes().replace(b"\r\n", b"\n")
    path.write_bytes(raw if style == "lf" else raw.replace(b"\n", b"\r\n"))


def hashes(directory):
    return {str(p.relative_to(directory)): sha(p) for p in directory.rglob("*") if p.is_file()}


class ReworkTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.base = Path(self.temp.name)
        self.directory = self.base / "run"
        shutil.copytree(ROOT / "evaluation/runner/demo-T01", self.directory)

    def tearDown(self):
        self.temp.cleanup()

    def test_exact_then_lf_crlf_only_no_whitespace_or_json_normalization(self):
        path = self.base / "bytes.json"
        original = b'{\r\n  "value": 1\r\n}\r\n'
        path.write_bytes(original)
        recorded = sha(path)
        self.assertEqual(match_recorded_sha(path, recorded, "test")["match_method"], "exact_bytes")
        eol(path, "lf")
        before = path.read_bytes()
        audit = match_recorded_sha(path, recorded, "test")
        self.assertEqual(audit["match_method"], "uniform_crlf")
        self.assertEqual(audit["actual_sha256"], hashlib.sha256(before).hexdigest())
        self.assertEqual(audit["recorded_sha256"], recorded)
        self.assertEqual(path.read_bytes(), before)
        path.write_bytes(before + b" ")
        with self.assertRaises(ValueError):
            match_recorded_sha(path, recorded, "test")
        path.write_bytes(b'{"value":1}\n')
        with self.assertRaises(ValueError):
            match_recorded_sha(path, recorded, "test")

    def test_roundtrip_all_bindings_old_and_new_judgments_without_input_writes(self):
        root = self.base / "root"
        suite_path = root / SUITE
        suite_path.parent.mkdir(parents=True)
        shutil.copyfile(ROOT / SUITE, suite_path)
        eol(suite_path, "crlf")
        for path in self.directory.iterdir():
            eol(path, "crlf")
        old_pack = self.base / "old-review"
        export(root, self.directory, old_pack)
        old_path = old_pack / "judgments.json"
        old_binding = read(old_path)["binding"]
        for path in self.directory.iterdir():
            eol(path, "lf")
        eol(suite_path, "lf")
        before_run, before_suite, before_judgments = hashes(self.directory), sha(suite_path), sha(old_path)
        new_pack = self.base / "new-review"
        export(root, self.directory, new_pack)
        old_report = summarize(root, self.directory, old_path, self.base / "old-report")
        self.assertEqual(old_report["original_judgments_binding"], old_binding)
        audits = old_report["hash_compatibility_audit"]
        self.assertTrue(any(a["artifact"].startswith("suite hash") and a["match_method"] == "uniform_crlf" for a in audits))
        self.assertTrue(any("manifest binding" in a["artifact"] and a["match_method"] == "uniform_crlf" for a in audits))
        self.assertEqual(sum("trace binding" in a["artifact"] and a["match_method"] == "uniform_crlf" for a in audits), 12)
        new_path = new_pack / "judgments.json"
        new_report = summarize(root, self.directory, new_path, self.base / "new-report")
        self.assertEqual(new_report["scoring_counts"], {"not_run": 12})
        self.assertEqual(hashes(self.directory), before_run)
        self.assertEqual(sha(suite_path), before_suite)
        self.assertEqual(sha(old_path), before_judgments)
        # Reverse conversion: the new LF binding must remain acceptable on CRLF.
        for path in self.directory.iterdir():
            eol(path, "crlf")
        eol(suite_path, "crlf")
        reverse_before = hashes(self.directory)
        reverse = summarize(root, self.directory, new_path, self.base / "reverse-report")
        self.assertTrue(any("manifest binding" in a["artifact"] and a["match_method"] == "uniform_lf" for a in reverse["hash_compatibility_audit"]))
        self.assertEqual(hashes(self.directory), reverse_before)

    def test_existing_committed_judgments_accepted_after_lf_checkout(self):
        root = self.base / "checkout"
        path = root / SUITE
        path.parent.mkdir(parents=True)
        shutil.copyfile(ROOT / SUITE, path)
        eol(path, "lf")
        for artifact in self.directory.iterdir():
            eol(artifact, "lf")
        judgments = ROOT / "evaluation/runner/review-T02/judgments.json"
        before = sha(judgments)
        result = summarize(root, self.directory, judgments, self.base / "committed-report")
        self.assertEqual(result["scoring_counts"], {"not_run": 12})
        self.assertEqual(sha(judgments), before)

    def test_non_eol_manifest_trace_and_suite_edits_rejected_after_conversion(self):
        pack = self.base / "review"
        export(ROOT, self.directory, pack)
        original = {p: p.read_bytes() for p in self.directory.iterdir()}
        for name in ("manifest.json", "B1-V03-1.jsonl"):
            path = self.directory / name
            eol(path, "lf")
            raw = path.read_bytes()
            # Whitespace-only but not a line-ending conversion: valid JSON/JSONL.
            path.write_bytes(raw.rstrip(b"\n") + b" \n")
            with self.subTest(name=name), self.assertRaisesRegex(ValueError, "binding mismatch"):
                summarize(ROOT, self.directory, pack / "judgments.json", self.base / (name + "-report"))
            path.write_bytes(original[path])
        root = self.base / "changed-suite-root"
        path = root / SUITE
        path.parent.mkdir(parents=True)
        raw = (ROOT / SUITE).read_bytes().replace(b"\r\n", b"\n")
        path.write_bytes(raw.rstrip(b"\n") + b" \n")
        with self.assertRaisesRegex(ValueError, "suite hash"):
            summarize(root, self.directory, pack / "judgments.json", self.base / "suite-report")

    def test_failed_second_call_has_unknown_token_slot_at_both_levels(self):
        class FailingAdapter:
            info = AdapterInfo(model="synthetic-usage-failure", adapter="local-test")
            def __init__(self): self.calls = 0
            def generate(self, messages):
                self.calls += 1
                if self.calls == 2:
                    raise RuntimeError("synthetic second-call failure")
                return Response("synthetic first response", usage={"input_tokens": 10, "output_tokens": 2})
        directory = self.base / "usage-failure"
        run(ROOT, directory, adapter=FailingAdapter(), groups=("B1",), cases=["Q02"], repeats=1)
        pack = self.base / "usage-review"
        export(ROOT, directory, pack)
        report = summarize(ROOT, directory, pack / "judgments.json", self.base / "usage-report")
        sequence = report["sequences"][0]
        self.assertEqual(sequence["model_calls"], 2)
        for entry in (sequence, report["aggregates"][0]):
            for key, known in (("input_tokens", 10), ("output_tokens", 2)):
                usage = entry["usage"][key]
                self.assertEqual(usage["raw"], [known, "unknown"])
                self.assertEqual(usage["denominator"], 2)
                self.assertEqual(usage["known_count"], 1)
                self.assertEqual(usage["total"], "unknown")

    def test_plan_and_pre_call_budget_failure_do_not_invent_usage_calls(self):
        class NeverCalled:
            info = AdapterInfo(model="synthetic-never-called", adapter="local-test")
            def generate(self, messages):
                raise AssertionError("must not be called")
        for name, adapter, budget in (("plan", None, 200000), ("budget", NeverCalled(), 1)):
            directory = self.base / name
            run(ROOT, directory, adapter=adapter, groups=("B1",), cases=["Q02"], repeats=1, context_char_budget=budget)
            pack = self.base / (name + "-review")
            export(ROOT, directory, pack)
            report = summarize(ROOT, directory, pack / "judgments.json", self.base / (name + "-report"))
            for entry in (report["sequences"][0], report["aggregates"][0]):
                self.assertEqual(entry["usage"]["input_tokens"]["denominator"], 0)
                self.assertEqual(entry["usage"]["input_tokens"]["raw"], [])
                self.assertEqual(entry["usage"]["input_tokens"]["total"], "unknown")


if __name__ == "__main__":
    unittest.main()
