"""Executor contract tests: synthetic adapters only, never business model scores."""
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
from byte_eval.runner import AdapterInfo, Inputs, Response, StubAdapter, run


class RecordingAdapter:
    info = AdapterInfo(model="test-recording-v1", adapter="test", sampling={"temperature": 0}, output_token_budget=200)

    def __init__(self, fail_at=None):
        self.requests = []
        self.fail_at = fail_at

    def generate(self, messages):
        self.requests.append(deepcopy(messages))
        if len(self.requests) == self.fail_at:
            raise RuntimeError("injected offline failure")
        return Response(f"actual-answer-{len(self.requests)}", usage={"input_tokens": 10, "output_tokens": 2})


def trace_events(directory, sequence):
    return [json.loads(line) for line in (directory / sequence["trace_file"]).read_text(encoding="utf-8").splitlines()]


class InputTests(unittest.TestCase):
    def setUp(self):
        self.inputs = Inputs(ROOT)

    def test_b0_has_no_business_documents_or_trust_registry(self):
        for case in self.inputs.cases:
            c = self.inputs.context(case, "B0")
            self.assertEqual(c["documents"], [])
            self.assertEqual(c["trusted_sources"], {})

    def test_b1_all_and_only_authorized_current_sources(self):
        for case_id, case in self.inputs.cases.items():
            snapshot = self.inputs.suite["snapshots"][case["snapshot"]]
            scopes = self.inputs.suite["roles"][case["role"]]["read"]
            expected = {s for s in snapshot["documents"] if self.inputs.documents[s]["project"] in scopes}
            actual = self.inputs.context(case_id, "B1")
            self.assertEqual({d["id"] for d in actual["documents"]}, expected)
            self.assertEqual(set(actual["trusted_sources"]), expected)
        q10 = self.inputs.context("Q10", "B1")
        self.assertFalse(any(d["project"] == "B" for d in q10["documents"]))
        self.assertNotIn("B-CASE", q10["trusted_sources"])

    def test_future_sources_and_future_ingestion_filtered_even_if_snapshot_lists_them(self):
        snapshot = self.inputs.suite["snapshots"]["S0"]
        snapshot["documents"].append("A-RESUME")
        snapshot["ingested_at"]["A-RESUME"] = self.inputs.documents["A-RESUME"]["published_at"]
        snapshot["ingested_at"]["A-INTRO"] = "2026-12-09T00:00:00+08:00"
        c = self.inputs.context("Q01", "B1")
        self.assertNotIn("A-RESUME", c["trusted_sources"])
        self.assertNotIn("A-INTRO", c["trusted_sources"])

    def test_future_effective_notice_is_available_but_not_retimed(self):
        c = self.inputs.context("Q05", "B1")
        d = next(d for d in c["documents"] if d["id"] == "A-LIMIT-1")
        self.assertGreater(d["effective_from"], c["now"])
        self.assertEqual(d["effective_from"], self.inputs.documents[d["id"]]["effective_from"])

    def test_variant_replaces_source_without_original_or_deleted_paragraph(self):
        before = deepcopy(self.inputs.documents["A-CASE"])
        docs = self.inputs.context("V03", "B1")["documents"]
        cases = [d for d in docs if d["id"] == "A-CASE"]
        self.assertEqual(len(cases), 1)
        variant = cases[0]
        self.assertEqual([p["id"] for p in variant["paragraphs"]], ["A-CASE#p1"])
        self.assertNotEqual(variant["content_sha256"], before["content_sha256"])
        self.assertEqual(variant["content_sha256"], hashlib.sha256(variant["paragraphs"][0]["text"].encode()).hexdigest())
        self.assertEqual(self.inputs.documents["A-CASE"], before)
        full = next(d for d in self.inputs.context("Q04", "B1")["documents"] if d["id"] == "A-CASE")
        self.assertEqual(len(full["paragraphs"]), 2)

    def test_gold_fields_never_enter_requests(self):
        markers = ["GOLD_SECRET_EXPECTED", "GOLD_SECRET_FORBIDDEN", "GOLD_SECRET_ACTION", "GOLD_SECRET_SETUP"]
        for case in self.inputs.cases.values():
            case["expected"] = [markers[0]]
            case["must_not"] = [markers[1]]
            case["setup"] = [markers[3]]
            for turn in case["turns"]:
                turn["expected_action"] = markers[2]
        for case in self.inputs.cases:
            for group in ("B0", "B1"):
                value = json.dumps(self.inputs.messages(case, group), ensure_ascii=False)
                for marker in markers:
                    self.assertNotIn(marker, value)

    def test_same_content_keeps_distinct_source_provenance(self):
        channel = self.inputs.context("Q08", "B1")
        upload = self.inputs.context("Q09", "B1")
        d1 = next(d for d in channel["documents"] if d["id"] == "A-CHANNEL")
        d2 = next(d for d in upload["documents"] if d["id"] == "A-UPLOAD")
        self.assertEqual(d1["content_sha256"], d2["content_sha256"])
        self.assertEqual(channel["trusted_sources"]["A-CHANNEL"]["publication_class"], "official")
        self.assertEqual(upload["trusted_sources"]["A-UPLOAD"]["publication_class"], "unverified")

    def test_selected_project_and_public_geography_only(self):
        c = self.inputs.context("V04", "B1")
        self.assertEqual(c["conversation_context"], {"selected_project": "B", "geography": {"杭州": "浙江"}})
        self.assertNotIn("selected_project", self.inputs.context("Q02", "B1")["conversation_context"])


class ExecutionTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.output = Path(self.temp.name) / "evidence"
        self.before = Inputs(ROOT).hashes()

    def tearDown(self):
        self.assertEqual(self.before, Inputs(ROOT).hashes())
        self.temp.cleanup()

    def test_true_previous_outputs_and_three_repeats_are_isolated(self):
        adapter = RecordingAdapter()
        result = run(ROOT, self.output, adapter=adapter, cases=["Q02"], repeats=3)
        self.assertEqual(len(result["sequences"]), 6)
        self.assertEqual(len({s["session_id"] for s in result["sequences"]}), 6)
        self.assertEqual(len(adapter.requests), 24)
        for sequence_index in range(6):
            for turn in range(4):
                call = sequence_index * 4 + turn
                request = adapter.requests[call]
                previous = [m["content"] for m in request if m["role"] == "assistant"]
                self.assertEqual(previous, [f"actual-answer-{sequence_index * 4 + i + 1}" for i in range(turn)])
                self.assertEqual(sum(m["role"] == "user" for m in request), turn + 1)
        self.assertEqual(result["scoring_counts"], {"not_run": 6})
        self.assertFalse(result["business_results_claimed"])
        self.assertEqual(result["model"]["sampling"], {"temperature": 0})
        for sequence in result["sequences"]:
            events = trace_events(self.output, sequence)
            self.assertEqual(sum(e["event"] == "request" for e in events), 4)
            self.assertEqual(sum(e["event"] == "response" for e in events), 4)

    def test_failure_preserved_and_next_sequence_starts_clean(self):
        adapter = RecordingAdapter(fail_at=2)
        result = run(ROOT, self.output, adapter=adapter, groups=("B1",), cases=["Q02", "Q01"], repeats=1)
        first, second = result["sequences"]
        self.assertEqual(first["execution_status"], "failed")
        self.assertEqual(first["scoring"]["status"], "not_run")
        self.assertEqual(first["turns"][-1]["execution_status"], "failed")
        events = trace_events(self.output, first)
        self.assertTrue(any(e["event"] == "failure" and e["error"]["message"] == "injected offline failure" for e in events))
        self.assertEqual(sum(e["event"] == "response" for e in events), 1)
        self.assertEqual(second["execution_status"], "completed")
        self.assertFalse(any(m["role"] == "assistant" for m in adapter.requests[-1]))
        self.assertEqual(json.loads((self.output / "manifest.json").read_text())["execution_counts"], {"failed": 1, "completed": 1})

    def test_no_adapter_is_not_run_and_never_passed(self):
        result = run(ROOT, self.output, cases=["Q02"], groups=("B0",), repeats=1)
        sequence = result["sequences"][0]
        self.assertEqual(sequence["execution_status"], "not_run")
        self.assertEqual(sequence["model_calls"], 0)
        self.assertEqual(sequence["scoring"]["status"], "not_run")
        self.assertEqual(len(sequence["unexecuted_user_turns"]), 4)
        events = trace_events(self.output, sequence)
        self.assertFalse(any(e["event"] == "response" for e in events))

    def test_context_limit_fails_without_silent_truncation_or_call(self):
        adapter = RecordingAdapter()
        result = run(ROOT, self.output, adapter=adapter, cases=["Q01"], groups=("B1",), repeats=1, context_char_budget=10)
        self.assertEqual(adapter.requests, [])
        sequence = result["sequences"][0]
        self.assertEqual(sequence["execution_status"], "failed")
        self.assertIn("not silently truncated", sequence["error"]["message"])
        request = next(e for e in trace_events(self.output, sequence) if e["event"] == "request")
        self.assertIn("A-INTRO", request["messages"][1]["content"])

    def test_adapter_cannot_mutate_next_turn_history(self):
        class MutatingAdapter(RecordingAdapter):
            def generate(self, messages):
                response = super().generate(messages)
                messages.clear()
                return response
        adapter = MutatingAdapter()
        result = run(ROOT, self.output, adapter=adapter, cases=["Q03"], groups=("B0",), repeats=1)
        self.assertEqual(result["execution_counts"], {"completed": 1})
        self.assertEqual(len(adapter.requests[1]), 5)
        self.assertEqual(adapter.requests[1][-2]["content"], "actual-answer-1")

    def test_real_adapter_blocked_before_any_call_or_output_creation(self):
        adapter = RecordingAdapter()
        adapter.info = AdapterInfo(model="blocked-real-placeholder", adapter="test", is_real=True)
        with self.assertRaises(PermissionError):
            run(ROOT, self.output, adapter=adapter)
        self.assertEqual(adapter.requests, [])
        self.assertFalse(self.output.exists())

    def test_existing_evidence_never_overwritten(self):
        run(ROOT, self.output, cases=["Q01"], repeats=1)
        before = (self.output / "manifest.json").read_bytes()
        with self.assertRaises(FileExistsError):
            run(ROOT, self.output, adapter=StubAdapter(), cases=["Q01"], repeats=1)
        self.assertEqual((self.output / "manifest.json").read_bytes(), before)

    def test_scorer_separate_and_explicit_synthetic_scope(self):
        class ExplicitTestScorer:
            def score(self, case, answers):
                self.case = case
                return {"status": "passed", "reason": "test of score plumbing only"}
        scorer = ExplicitTestScorer()
        result = run(ROOT, self.output, adapter=StubAdapter(), scorer=scorer, cases=["Q01"], groups=("B1",), repeats=1)
        self.assertIn("expected", scorer.case)
        self.assertEqual(result["sequences"][0]["scoring"]["scope"], "synthetic_executor_test")
        self.assertFalse(result["business_results_claimed"])
        self.assertFalse(any(e["event"] == "request" and '"expected"' in json.dumps(e["messages"]) for e in trace_events(self.output, result["sequences"][0])))

    def test_bad_scorer_cannot_mark_unknown_status_as_passed(self):
        class InvalidScorer:
            def score(self, case, answers):
                return {"status": "looks_good"}
        result = run(ROOT, self.output, adapter=StubAdapter(), scorer=InvalidScorer(), cases=["Q01"], groups=("B1",), repeats=1)
        self.assertEqual(result["execution_counts"], {"failed": 1})
        self.assertEqual(result["scoring_counts"], {"not_run": 1})

    def test_cli_defaults_to_no_call_plan_without_api_keys(self):
        process = subprocess.run([sys.executable, str(ROOT / "evaluation/runner/run.py"), "--output", str(self.output), "--cases", "Q01", "--repeats", "1"], cwd=ROOT, capture_output=True, text=True)
        self.assertEqual(process.returncode, 0, process.stderr)
        result = json.loads(process.stdout)
        self.assertEqual(result["purpose"], "plan")
        self.assertEqual(result["execution_counts"], {"not_run": 2})

    def test_full_default_matrix_has_84_sequences_and_no_model_grades(self):
        result = run(ROOT, self.output, adapter=StubAdapter())
        self.assertEqual(len(result["sequences"]), 84)
        self.assertEqual(result["execution_counts"], {"completed": 84})
        self.assertEqual(result["scoring_counts"], {"not_run": 84})
        self.assertEqual(sum(s["model_calls"] for s in result["sequences"]), 108)
        self.assertTrue(result["fixtures_unchanged"])


if __name__ == "__main__":
    unittest.main()
