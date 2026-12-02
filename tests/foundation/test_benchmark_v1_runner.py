import json
from pathlib import Path
import sys
import unittest
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "evaluation/benchmark_v1"))

import run_benchmark as rb


class BenchmarkV1RunnerTests(unittest.TestCase):
    def test_real_gateway_blocked_without_explicit_allow_real(self):
        with self.assertRaises(PermissionError):
            rb.execute_benchmark(mode="gateway", allow_real=False, run_name="blocked-" + uuid4().hex[:8])
        code = rb.main(["--adapter", "gateway"])
        self.assertEqual(code, 2)

    def test_offline_stub_executes_all_10_cases_and_aligns_c10_snapshot(self):
        tag = "unit-stub-" + uuid4().hex[:8]
        manifest = rb.execute_benchmark(mode="stub", allow_real=False, max_calls=35, run_name=tag)
        self.assertFalse(manifest["is_real"])
        self.assertEqual(manifest["suite_version"], "1.1.0")
        self.assertEqual(manifest["baseline_calls"], 12)
        self.assertLessEqual(manifest["byte_calls"], 18)
        self.assertLessEqual(manifest["total_calls"], 30)

        out_dir = Path(manifest["output_dir"])
        baseline = json.loads((out_dir / "baseline_results.json").read_text(encoding="utf8"))
        byte_res = json.loads((out_dir / "byte_results.json").read_text(encoding="utf8"))

        self.assertEqual(set(baseline.keys()), {f"C{i:02d}" for i in range(1, 11)})
        self.assertEqual(set(byte_res.keys()), {f"C{i:02d}" for i in range(1, 11)})

        # C06 passive noise immunity: 0 alerts pushed to passive user vs keyword baseline false trigger
        self.assertTrue(baseline["C06"]["keyword_triggered_alert"])
        self.assertEqual(byte_res["C06"]["alerts_pushed_to_passive_user"], [])

        # C05 regional freeze: keyword baseline misses (False), byte triggers breaking & saves reanswer
        self.assertFalse(baseline["C05"]["keyword_triggered_alert"])
        self.assertEqual(byte_res["C05"]["alerts"][0]["severity"], "breaking")
        self.assertEqual(byte_res["C05"]["reanswer"]["status"], "new_answer_saved")

        # C08 & C09: 0-extra-call semantic merge + 0-call provisional reply + closed re-knock guard
        self.assertEqual(byte_res["C08"]["knock_2"]["status"], "merged_existing_knock")
        self.assertEqual(byte_res["C08"]["knock_2"]["knock"]["waiter_count"], 2)
        self.assertEqual(byte_res["C09"]["provisional_model_calls"], 0)
        self.assertEqual(byte_res["C09"]["reanswer"]["status"], "new_answer_saved")
        self.assertEqual(byte_res["C09"]["reknock_guard"]["status"], "already_resolved")

        # C10: Both tracks share identical 17:00 timestamp and byte surfaces both in-flight items
        self.assertEqual(baseline["C10"]["now"], "2026-12-02T17:00:00+08:00")
        in_flight = byte_res["C10"]["handover_view"]["in_flight"]
        self.assertEqual({item["item_type"] for item in in_flight}, {"conflict", "knock"})

    def test_canonicalize_ref_handles_namespace_drift_but_rejects_forged_versions(self):
        from byte_app.qa import QuestionAnswerApp
        from byte_core.sources import encoded

        supplied = [
            {"source_key": {"namespace": "v03-fixture", "upstream_source_id": "A-PLAN"}, "version_id": "ver-plan-1", "paragraph_id": "A-PLAN#p1"},
            {"source_key": {"namespace": "v11-messy-seed", "upstream_source_id": "A-MISFILED-B"}, "version_id": "ver-mis-2", "paragraph_id": "A-MISFILED-B#p1"},
        ]
        allowed = {encoded(r) for r in supplied}
        drifted = {"source_key": {"namespace": "v03-fixture", "upstream_source_id": "A-MISFILED-B"}, "version_id": "ver-mis-2", "paragraph_id": "A-MISFILED-B#p1"}
        resolved = QuestionAnswerApp._canonicalize_ref(drifted, allowed)
        self.assertEqual(resolved, supplied[1])

        forged = {"source_key": {"namespace": "v11-messy-seed", "upstream_source_id": "A-MISFILED-B"}, "version_id": "forged-ver", "paragraph_id": "A-MISFILED-B#p1"}
        with self.assertRaises(ValueError):
            QuestionAnswerApp._canonicalize_ref(forged, allowed)

    def test_partial_byte_only_retest_subset(self):
        tag = "unit-partial-" + uuid4().hex[:8]
        manifest = rb.execute_benchmark(mode="stub", allow_real=False, max_calls=10, run_name=tag, byte_only=True, cases=["C01", "C03", "C05"])
        self.assertEqual(manifest["baseline_calls"], 0)
        self.assertEqual(manifest["byte_calls"], 6)
        out_dir = Path(manifest["output_dir"])
        byte_res = json.loads((out_dir / "byte_results.json").read_text(encoding="utf8"))
        self.assertEqual(set(byte_res.keys()), {"C01", "C03", "C05"})
        self.assertEqual(byte_res["C01"]["status"], "saved")
        self.assertEqual(byte_res["C03"]["status"], "saved")
        self.assertEqual(byte_res["C05"]["reanswer"]["status"], "new_answer_saved")


if __name__ == "__main__":
    unittest.main()
