from copy import deepcopy
import importlib.util
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'src'))
from byte_app.web import WebApp
from byte_core.sources import encoded
from byte_eval.runner import Response

def load(name, file):
    spec=importlib.util.spec_from_file_location(name,ROOT/file)
    module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module);return module

legacy=load('t15_resume_fixture','tests/resume/test_resume.py')
http=load('t15_http_fixture','tests/web/test_web.py')
NOW,LATER=legacy.NOW,legacy.LATER


class ConversationTests(unittest.TestCase):
    setUp=legacy.ResumeTests.setUp
    tearDown=legacy.ResumeTests.tearDown

    def ask(self,q,ids=None,**kwargs):
        options=dict(question=q,project='A',session_id='session',**self.identity)
        options.update(kwargs)
        if ids is not None:options['conversation_record_ids']=ids
        return self.app.qa.ask(**options)

    def test_default_and_two_followups_preserve_exact_history_and_parents(self):
        self.assertEqual(len(self.stub.calls[0]),3)
        self.assertNotIn('conversation_record_ids',self.original)
        one=self.ask('上海服饰，预算17；原始条件。')
        two=self.ask('那么我能继续吗？',[one['record_id']])
        three=self.ask('仍按刚才条件呢？',[one['record_id'],two['record_id']])
        self.assertEqual(three['status'],'saved')
        messages=self.stub.calls[-1]
        self.assertEqual([m['content'] for m in messages if m['role']=='user'],['上海服饰，预算17；原始条件。','那么我能继续吗？','仍按刚才条件呢？'])
        self.assertEqual([m['content'] for m in messages if m['role']=='assistant'],[one['answer'],two['answer']])
        self.assertEqual(three['conversation_record_ids'],[one['record_id'],two['record_id']])
        record=self.app.qa.history.read_record(three['record_id'],**self.identity)['record']
        self.assertEqual(set(record['parent_record_ids']),{one['record_id'],two['record_id']})
        fresh=self.ask('独立新问题')
        self.assertEqual(len(self.stub.calls[-1]),3)
        self.assertNotIn('conversation_record_ids',fresh)

    def test_wrong_owner_session_project_clock_and_ids_zero_calls(self):
        count=len(self.stub.calls)
        for options in ({'current_principal_id':'other'},{'session_id':'wrong'},{'project':'common'},{'now':'2026-01-01T00:00:00Z'}):
            self.assertEqual(self.ask('q',[self.rid],**options)['model_calls'],0)
        self.assertEqual(self.ask('q',['missing'])['model_calls'],0)
        self.assertEqual(self.ask('q',[self.rid,self.rid])['model_calls'],0)
        self.assertEqual(len(self.stub.calls),count)

    def test_total_context_limit_zero_calls_and_no_truncation(self):
        self.app.qa.context_char_limit=10
        value=self.ask('q',[self.rid])
        self.assertEqual((value['status'],value['reason'],value['model_calls']),('rejected','context_char_limit',0))
        self.assertEqual(len(self.stub.calls),1)

    def test_current_refs_only_and_old_parent_dependency_union(self):
        old=self.app.qa.history.read_record(self.rid,**self.identity)['record']
        dep=next(d for d in old['dependencies'] if d['source_key']['upstream_source_id']=='A-INTRO')
        current=self.app.qa.sources.read_current(dep['source_key'],current_read_scopes=['A'],now=NOW)
        item={k:deepcopy(current[k]) for k in ('document','trusted_source')}
        item.update(source_key=dep['source_key'],read_scopes=['A'],ingested_at=LATER)
        item['document']['title']+=' new version'
        self.assertEqual(self.app.qa.sources.publish_batch([item])['status'],'published')
        with patch.object(self.stub,'generate',return_value=Response(json.dumps({'answer':'bad old ref','citations':[dep]}))):
            bad=self.ask('q',[self.rid],now=LATER)
        self.assertEqual((bad['status'],bad['model_calls']),('failed',1))
        good=self.ask('q',[self.rid],now=LATER)
        record=self.app.qa.history.read_record(good['record_id'],**(self.identity|{'now':LATER}))['record']
        self.assertIn(dep,record['dependencies'])
        self.assertTrue(set(map(encoded,old['dependencies']))<set(map(encoded,record['dependencies'])))

    def test_old_basis_revocation_and_malformed_envelope_zero_calls(self):
        old=self.app.qa.history.read_record(self.rid,**self.identity)['record']
        forged=deepcopy(old);forged['record_id']='bad-envelope'
        body=json.loads(forged['answer']);body['conversation_record_ids']=['not-a-parent'];forged['answer']=encoded(body)
        self.assertEqual(self.app.qa.history.append_record(forged,**self.identity)['status'],'stored')
        self.assertEqual(self.ask('q',['bad-envelope'])['model_calls'],0)
        dep=next(d for d in old['dependencies'] if d['source_key']['upstream_source_id']=='A-INTRO')
        source=self.app.qa.sources.read_current(dep['source_key'],current_read_scopes=['A'],now=NOW)
        item={k:source[k] for k in ('document','trusted_source')};item.update(source_key=dep['source_key'],read_scopes=[],ingested_at=LATER)
        self.assertEqual(self.app.qa.sources.publish_batch([item])['status'],'published')
        self.assertEqual(self.ask('q',[self.rid],now=LATER)['model_calls'],0)
        self.assertEqual(len(self.stub.calls),1)

    def test_confirmation_resume_keeps_original_conversation(self):
        follow=self.ask('那这个条件下呢？',[self.rid])
        self.assertEqual(self.app.create(follow['record_id'],'issue2','gap',['A'],auth=self.auth,now=NOW)['status'],'pending')
        self.app.confirm(self.event|{'issue_id':'issue2','event_id':'event2'},auth=self.auth,now=NOW)
        command=deepcopy(self.command);command.update(command_id='cmd2',event_id='event2')
        self.assertEqual(self.app.publish('issue2',command,auth=self.auth,now=NOW)['status'],'publication_linked')
        value=self.app.resume('issue2','event2','cmd2','attempt2',auth=self.auth,now=NOW)
        self.assertEqual(value['status'],'completed')
        self.assertEqual(value['answer']['conversation_record_ids'],[self.rid])
        self.assertEqual([m['content'] for m in self.stub.calls[-1] if m['role']=='user'],['original exact question?','那这个条件下呢？'])


class ProjectHttpTests(unittest.TestCase):
    setUp=http.WebTests.setUp
    tearDown=http.WebTests.tearDown
    server=http.WebTests.server
    request=http.WebTests.request
    post=http.WebTests.post

    def test_projects_followup_new_question_restore_and_reopen(self):
        app=WebApp(self.runtime,projects=['A','B']);app.index.db.close()
        with self.server():
            for project in ('A','B'):
                self.assertEqual(self.post('import',{'title':project,'text':project+' 本人合成参数','confirmed':True,'project':project})['status'],'published')
            first=self.post('ask',{'question':'上海服饰预算17','project':'A'})
            second=self.post('ask',{'question':'然后呢？','project':'A','continue_record_id':first['record_id']})
            third=self.post('ask',{'question':'还是同条件？','project':'A','continue_record_id':second['record_id']})
            self.assertEqual(third['conversation_record_ids'],[first['record_id'],second['record_id']])
            self.assertEqual(self.post('ask',{'question':'wrong','project':'B','continue_record_id':third['record_id']})['model_calls'],0)
            separate=self.post('ask',{'question':'B的新问题','project':'B'})
            self.assertNotIn('conversation_record_ids',separate)
            issue=self.post('create',{'record_id':separate['record_id'],'gap':'B parameter'})['issue_id']
            self.post('confirm',{'issue_id':issue,'statement':'本人明确设定'})
            self.assertEqual(self.post('publish',{'issue_id':issue,'title':'B补充','text':'本人合成B参数17','confirmed':True})['status'],'publication_linked')
            restored=self.post('resume',{'issue_id':issue,'new_attempt':False})
            self.assertEqual(restored['status'],'completed')
            state=self.request('GET','/api/state')[1]
            self.assertEqual(state['projects'],['A','B'])
            self.assertEqual(next(i for i in state['issues'] if i['issue_id']==issue)['project'],'B')
            for path in self.runtime.joinpath('traces').glob(separate['run_id']+'.jsonl'):
                events=[json.loads(line) for line in path.read_text(encoding='utf8').splitlines()]
                messages=next(e['messages'] for e in events if e['event']=='request')
                self.assertEqual([m['content'] for m in messages if m['role']=='user'],['B的新问题'])
                self.assertTrue(all(d['document']['project']=='B' for d in json.loads(messages[1]['content'])['documents']))
        with self.server():
            value=self.post('ask',{'question':'重开继续','project':'A','continue_record_id':third['record_id']})
            self.assertEqual(value['conversation_record_ids'],[first['record_id'],second['record_id'],third['record_id']])

    def test_existing_config_not_promoted_and_extra_fields_rejected(self):
        app=WebApp(self.runtime);app.index.db.close()
        before=(self.runtime/'operator.json').read_bytes()
        app=WebApp(self.runtime,projects=['A','B']);app.index.db.close()
        self.assertEqual(before,(self.runtime/'operator.json').read_bytes())
        with self.server():
            self.assertEqual(self.request('GET','/api/state')[1]['projects'],['A'])
            self.assertEqual(self.post('ask',{'question':'q','project':'B'})['model_calls'],0)
            self.assertEqual(self.post('import',{'title':'b','text':'b','project':'B','confirmed':True})['model_calls'],0)
            self.assertEqual(self.post('ask',{'question':'q','project':'A','messages':[]})['status'],'rejected')
            self.assertEqual(self.request('GET','/api/state')[1]['reserved'],0)

    def test_http_revoked_chain_zero_calls_but_explicit_new_question_allowed(self):
        with self.server():
            self.post('import',{'title':'A原资料','text':'本人原条件','confirmed':True,'project':'A'})
            root=self.post('ask',{'question':'原条件是什么','project':'A'})
            follow=self.post('ask',{'question':'仍按该条件呢','project':'A','continue_record_id':root['record_id']})
            config=json.loads((self.runtime/'operator.json').read_text(encoding='utf8'))
            from byte_app.resume import EvidenceStub
            from byte_app.resume_cli import application
            from byte_app.workbench import now
            with application(self.runtime,config,EvidenceStub()) as (app,auth):
                source=app.qa.sources.list_current(current_read_scopes=['A'],now=now())['sources'][0]
                item={k:source[k] for k in ('source_key','document','trusted_source')};item.update(read_scopes=[],ingested_at=now())
                self.assertEqual(app.qa.sources.publish_batch([item])['status'],'published')
            self.post('import',{'title':'A当前可读','text':'本人新资料不继承旧条件','confirmed':True,'project':'A'})
            refused=self.post('ask',{'question':'继续旧条件','project':'A','continue_record_id':follow['record_id']})
            self.assertEqual((refused['status'],refused['model_calls']),('unavailable',0))
            self.assertEqual(self.request('GET','/api/state')[1]['reserved'],2)
            fresh=self.post('ask',{'question':'明确发新问题','project':'A'})
            self.assertEqual(fresh['status'],'saved')
            self.assertNotIn('conversation_record_ids',fresh)


if __name__=='__main__':unittest.main()
