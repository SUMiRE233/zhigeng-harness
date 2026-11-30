from pathlib import Path
import re
import subprocess
import unittest
ROOT=Path(__file__).resolve().parents[2]
class WorkflowUiTests(unittest.TestCase):
    def test_old_issue_isolation_and_shared_comparison_references(self):
        result=subprocess.run(['node','tests/usability/frontend_issue_isolation.cjs'],cwd=ROOT,capture_output=True,text=True,encoding='utf8',timeout=20)
        target=ROOT/'.coordination/runtime/T18-R1-R2';target.mkdir(parents=True,exist_ok=True)
        (target/'actual-js.log').write_text(result.stdout+result.stderr,encoding='utf8')
        self.assertEqual(result.returncode,0,result.stdout+result.stderr)
        from html.parser import HTMLParser
        class Parents(HTMLParser):
            def __init__(self):super().__init__();self.stack=[];self.citations=[]
            def handle_starttag(self,tag,attrs):
                attrs=dict(attrs)
                if attrs.get('id') in {'citation','citation-close'}:self.citations.append([a for _,a in self.stack])
                if tag not in {'input','meta','link','br','hr'}:self.stack.append((tag,attrs.get('id')))
            def handle_endtag(self,tag):
                for i in range(len(self.stack)-1,-1,-1):
                    if self.stack[i][0]==tag:self.stack=self.stack[:i];break
        parser=Parents();parser.feed((ROOT/'src/byte_app/static/index.html').read_text(encoding='utf8'))
        self.assertEqual(len(parser.citations),2)
        for ancestors in parser.citations:
            self.assertIn('shared-citation',ancestors)
            self.assertFalse(any(item and item.startswith('panel-') for item in ancestors))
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
