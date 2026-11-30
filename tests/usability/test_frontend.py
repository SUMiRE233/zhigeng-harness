from pathlib import Path
import subprocess
import unittest
ROOT=Path(__file__).resolve().parents[2]
class ResourceFrontendTests(unittest.TestCase):
    def test_actual_resource_buttons_and_estimate(self):
        result=subprocess.run(['node','tests/usability/frontend_resources.cjs'],cwd=ROOT,capture_output=True,text=True,encoding='utf8',timeout=20)
        target=ROOT/'.coordination/runtime/T16-frontend';target.mkdir(parents=True,exist_ok=True)
        (target/'actual-js.log').write_text(result.stdout+result.stderr,encoding='utf8')
        self.assertEqual(result.returncode,0,result.stdout+result.stderr)

    def test_delayed_estimate_never_repaints_changed_input(self):
        result=subprocess.run(['node','tests/usability/frontend_estimate_race.cjs'],cwd=ROOT,capture_output=True,text=True,encoding='utf8',timeout=20)
        target=ROOT/'.coordination/runtime/T16-R1-frontend';target.mkdir(parents=True,exist_ok=True)
        (target/'delayed-estimate.log').write_text(result.stdout+result.stderr,encoding='utf8')
        self.assertEqual(result.returncode,0,result.stdout+result.stderr)

    def test_explicit_linked_citation_interaction(self):
        result=subprocess.run(['node','tests/usability/frontend_linked.cjs'],cwd=ROOT,capture_output=True,text=True,encoding='utf8',timeout=20)
        target=ROOT/'.coordination/runtime/T17-frontend';target.mkdir(parents=True,exist_ok=True)
        (target/'linked-citations.log').write_text(result.stdout+result.stderr,encoding='utf8')
        self.assertEqual(result.returncode,0,result.stdout+result.stderr)
