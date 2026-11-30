from pathlib import Path
import re
import subprocess
import unittest
ROOT=Path(__file__).resolve().parents[2]
class WorkflowUiTests(unittest.TestCase):
    def test_actual_workflow_events(self):
        result=subprocess.run(['node','tests/usability/frontend_workflow.cjs'],cwd=ROOT,capture_output=True,text=True,encoding='utf8',timeout=20)
        target=ROOT/'.coordination/runtime/T18-frontend';target.mkdir(parents=True,exist_ok=True)
        (target/'workflow.log').write_text(result.stdout+result.stderr,encoding='utf8')
        self.assertEqual(result.returncode,0,result.stdout+result.stderr)
    def test_unicode_hidden_and_original_control_ids(self):
        page=(ROOT/'src/byte_app/static/index.html').read_text(encoding='utf8')
        script=(ROOT/'src/byte_app/static/app.js').read_text(encoding='utf8')
        guide=(ROOT/'docs/USER-GUIDE.md').read_text(encoding='utf8')
        self.assertIn('本人知识工作台',page);self.assertGreater(len(re.findall(r'[\u4e00-\u9fff]',page)),300)
        for value in (page,script,guide):self.assertIsNone(re.search(r'\?{3,}',value))
        css=(ROOT/'src/byte_app/static/style.css').read_text(encoding='utf8')
        self.assertRegex(css,r'\[hidden\]\s*\{\s*display\s*:\s*none\s*!important')
        self.assertIn('max-width:440px',css)
        for control in ['import-title','import-text','import-preview','import-cancel','import-confirm','question','ask','continue-ask','estimate-new','estimate-follow','input-estimate','projects','records','issues','view','answer','citation','citation-close','gap','create','statement','confirm','publish-title','publish-text','publish-preview','publish-cancel','publish-confirm','resume','retry','compare','old-answer','new-answer']:
            self.assertIn('id="'+control+'"',page)
