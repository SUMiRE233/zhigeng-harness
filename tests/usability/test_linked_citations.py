from copy import deepcopy
import importlib.util
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT/'src'))
from byte_core.sources import encoded
from byte_eval.runner import Response

def load(name,file):
    spec=importlib.util.spec_from_file_location(name,ROOT/file);mod=importlib.util.module_from_spec(spec);spec.loader.exec_module(mod);return mod
legacy=load('t17_resume_fixture','tests/resume/test_resume.py')
resource=load('t17_http_fixture','tests/usability/test_resources.py')

class LinkedCitationTests(unittest.TestCase):
    setUp=legacy.ResumeTests.setUp
    tearDown=legacy.ResumeTests.tearDown
    def ask(self,**kwargs):return self.app.qa.ask('原样问题','A','session',answer_mode='linked',**self.identity,**kwargs)
    def output(self,messages):
        docs=json.loads(messages[1]['content'])['documents'];doc=docs[0]
        refs=[{'source_key':doc['source_key'],'version_id':doc['version_id'],'paragraph_id':p['id']} for p in doc['document']['paragraphs']]
        return {'blocks':[{'kind':'conclusion','text':'**结论原文** <img src=x onerror=bad()>','citation_indices':[1,3]},
                          {'kind':'condition','text':'条件原文','citation_indices':[2,1]}], 'citations':[refs[0],refs[0],refs[1]]}
    def test_explicit_blocks_multirefs_repeated_refs_and_old_record_unchanged(self):
        before=self.app.qa.history.read_record(self.rid,**self.identity)['record']
        with patch.object(self.stub,'generate',side_effect=lambda messages:Response(encoded(self.output(messages)))):
            value=self.ask()
        self.assertEqual(value['status'],'saved');self.assertEqual(value['answer_mode'],'linked')
        self.assertEqual(value['answer'],'**结论原文** <img src=x onerror=bad()>\n\n条件原文')
        self.assertEqual(value['citations'][0],value['citations'][1]);self.assertEqual(len(value['citations']),3)
        self.assertEqual(value['blocks'][0]['citation_indices'],[1,3])
        self.assertEqual(self.app.qa.open_citation(value['record_id'],1,**self.identity)['reference'],value['citations'][1])
        self.assertEqual(before,self.app.qa.history.read_record(self.rid,**self.identity)['record'])
        self.assertNotIn('blocks',self.app.qa.read_history(self.rid,**self.identity))
    def test_broken_structure_and_unauthorized_refs_fail_without_mapping(self):
        prepared=self.app.qa.assemble('q','A','session',answer_mode='linked',**self.identity)
        good=self.output(prepared['messages']);cases=[]
        for indices in ([0],[4],[True],[],['1']):
            value=deepcopy(good);value['blocks'][0]['citation_indices']=indices;cases.append(value)
        value=deepcopy(good);value['citations'][0]['version_id']='not-authorized';cases.append(value)
        value=deepcopy(good);value['answer']='duplicated body';cases.append(value)
        value=deepcopy(good);value['blocks'][0]['kind']='html';cases.append(value)
        for body in cases:
            with patch.object(self.stub,'generate',return_value=Response(encoded(body))): result=self.ask()
            self.assertEqual((result['status'],result['model_calls']),('failed',1));self.assertNotIn('blocks',result)
    def test_mode_prompt_estimate_exact_and_default_unchanged(self):
        old=self.app.qa.assemble('q','A','session',**self.identity)
        new=self.app.qa.assemble('q','A','session',answer_mode='linked',**self.identity)
        self.assertNotEqual(old['messages'][0],new['messages'][0])
        self.assertNotIn('"blocks"',old['messages'][0]['content'])
        estimate=self.app.qa.estimate('q','A','session',answer_mode='linked',**self.identity)
        result=self.app.qa.ask('q','A','session',answer_mode='linked',**self.identity)
        self.assertEqual(result['status'],'saved');self.assertEqual(estimate['character_count'],len(encoded(self.stub.calls[-1])))
    def test_damaged_saved_mapping_is_unavailable_not_repaired(self):
        result=self.ask();record=self.app.qa.history.read_record(result['record_id'],**self.identity)['record']
        changed=deepcopy(record);changed['record_id']='damaged';body=json.loads(changed['answer']);body['answer']='different original body';changed['answer']=encoded(body)
        self.assertEqual(self.app.qa.history.append_record(changed,**self.identity)['status'],'stored')
        self.assertEqual(self.app.qa.read_history('damaged',**self.identity),{'status':'unavailable'})

class LinkedHttpTests(unittest.TestCase):
    setUp=resource.ResourceHttpTests.setUp
    tearDown=resource.ResourceHttpTests.tearDown
    request=resource.ResourceHttpTests.request
    def test_explicit_http_mode_followup_estimate_restore_preserve_context(self):
        self.request('import',{'title':'本人合成','text':'原条件，等待本人补充','confirmed':True})
        count=self.app.index.count('gateway')
        estimated=self.request('estimate',{'question':'原条件？','answer_mode':'linked'})
        self.assertEqual(estimated['status'],'ready');self.assertEqual(self.app.index.count('gateway'),count)
        first=self.request('ask',{'question':'原条件？','project':'A','answer_mode':'linked'})
        self.assertEqual(first['answer_mode'],'linked')
        second=self.request('ask',{'question':'这个条件下呢？','project':'A','continue_record_id':first['record_id']})
        self.assertEqual(second['answer_mode'],'linked');self.assertEqual(second['conversation_record_ids'],[first['record_id']])
        issue=self.request('create',{'record_id':second['record_id'],'gap':'等本人输入'})['issue_id']
        self.request('confirm',{'issue_id':issue,'statement':'本人合成设定17'})
        self.request('publish',{'issue_id':issue,'title':'补充','text':'本人合成17','confirmed':True})
        restored=self.request('resume',{'issue_id':issue,'new_attempt':False})
        self.assertEqual(restored['status'],'completed');self.assertEqual(restored['answer']['answer_mode'],'linked')
        self.assertEqual(restored['answer']['conversation_record_ids'],[first['record_id']])
        messages=self.app.adapter.adapter.calls[-1]
        self.assertIn('"blocks"',messages[0]['content'])
        self.assertEqual([m['content'] for m in messages if m['role']=='user'],['原条件？','这个条件下呢？'])
        self.assertEqual(self.request('resume',{'issue_id':issue,'new_attempt':False})['model_calls'],0)
        old=self.request('ask',{'question':'旧HTTP格式'})
        self.assertNotIn('answer_mode',old);self.assertNotIn('blocks',old)
        self.assertEqual(self.request('ask',{'question':'bad','answer_mode':'guessed'})['model_calls'],0)

if __name__=='__main__':unittest.main()
