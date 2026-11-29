import json
from pathlib import Path
import subprocess
import unittest
ROOT=Path(__file__).resolve().parents[2]
class ProjectFrontendTests(unittest.TestCase):
    def test_actual_project_and_followup_handlers(self):
        result=subprocess.run(['node','tests/conversation/frontend_projects.cjs'],cwd=ROOT,capture_output=True,text=True,encoding='utf8',timeout=20)
        folder=ROOT/'.coordination/runtime/T15-frontend';folder.mkdir(parents=True,exist_ok=True)
        (folder/'actual-js.log').write_text(result.stdout+result.stderr,encoding='utf8')
        self.assertEqual(result.returncode,0,result.stdout+result.stderr)
        self.assertEqual(json.loads(result.stdout)['passed'],2)
