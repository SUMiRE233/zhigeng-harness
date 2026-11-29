from pathlib import Path
import json
import subprocess
import unittest

ROOT = Path(__file__).resolve().parents[2]


class FrontendRefreshTests(unittest.TestCase):
    def test_actual_javascript_revocation_refresh(self):
        result = subprocess.run(["node", "tests/web/frontend_refresh.cjs"], cwd=ROOT,
                                capture_output=True, text=True, encoding="utf8", timeout=20)
        evidence = ROOT / ".coordination/runtime/T14-R1-frontend"
        evidence.mkdir(parents=True, exist_ok=True)
        (evidence/"actual-js.log").write_text(result.stdout+result.stderr, encoding="utf8")
        self.assertEqual(result.returncode,0,result.stdout+result.stderr)
        report = json.loads(result.stdout)
        self.assertEqual(report["passed"],5)
        self.assertEqual((report["external_requests"],report["model_requests"]),(0,0))


if __name__ == "__main__": unittest.main()
