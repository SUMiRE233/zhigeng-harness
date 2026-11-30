from copy import deepcopy
from io import BytesIO
import importlib.util
import json
from pathlib import Path
from types import SimpleNamespace
import sys,tempfile,unittest
from unittest.mock import patch
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT/'src'))
from byte_app.web import Handler
from byte_core.sources import SourceStore
spec=importlib.util.spec_from_file_location('t20_experiment',ROOT/'evaluation/app/experiment_team.py');exp=importlib.util.module_from_spec(spec);spec.loader.exec_module(exp)

class Connection:
    def __init__(self,raw):self.raw=BytesIO(raw);self.output=bytearray()
    def makefile(self,*args):return self.raw
    def sendall(self,value):self.output.extend(value)

class TeamTests(unittest.TestCase):
    def setUp(self):
        root=ROOT/'.coordination/runtime';root.mkdir(parents=True,exist_ok=True)
        self.temp=tempfile.TemporaryDirectory(dir=root);self.path=Path(self.temp.name);self.adapter=exp.TeamFakeAdapter();self.roles=exp.create_roles(self.path,self.adapter);self.fixture=exp.seed(self.path);self.task_evidence={}
    def tearDown(self):
        for app in self.roles.values():app.index.db.close()
        self.temp.cleanup()
    def call(self,role,action,data):
        body=json.dumps(data).encode();raw=(f'POST /api/{action} HTTP/1.0\r\nHost: 127.0.0.1:8765\r\nOrigin: http://127.0.0.1:8765\r\nX-Byte-Token: local-test\r\nContent-Type: application/json\r\nContent-Length: {len(body)}\r\n\r\n').encode()+body
        connection=Connection(raw);Handler(connection,('127.0.0.1',1),SimpleNamespace(server_port=8765,app=self.roles[role],token='local-test'))
        header,value=bytes(connection.output).split(b'\r\n\r\n',1);self.assertIn(b'200',header.splitlines()[0]);return json.loads(value)
    def decision(self,tid):
        return exp.decision(tid,self.task_evidence[tid],self.fixture['evidence_roles'])
    def begin(self,project='A'):
        first=self.call('requester','verify_ask',{'question':self.fixture['question'],'project':project});self.assertEqual(first['status'],'saved')
        task=self.call('requester','verify_start',{'record_id':first['record_id'],'candidate_index':0});self.assertEqual(task['status'],'pending_verification');self.task_evidence[task['task_id']]=[first['citations'][i-1] for i in first['conflict_candidates'][0]['citation_indices']];return first,task['task_id']
    def test_independent_scoped_verifier_no_history_owner_bypass(self):
        original,tid=self.begin()
        tasks=self.call('verifier_a','verify_tasks',{})['tasks'];self.assertEqual(tasks[0]['task_id'],tid);self.assertEqual(len(tasks[0]['evidence']),2)
        self.assertEqual(self.call('verifier_b','verify_tasks',{})['tasks'],[])
        self.assertEqual(self.call('contributor','verify_tasks',{})['tasks'],[])
        self.assertEqual(self.call('verifier_a','answer',{'record_id':original['record_id']})['status'],'unavailable')
        self.assertEqual(self.call('contributor','verify_decide',{'decision':self.decision(tid)})['status'],'unavailable')
        self.assertEqual(self.call('contributor','verify_decide',{'decision':self.decision(tid),'principal':'team-verifier-A'})['status'],'rejected')
        self.assertEqual(len(self.adapter.calls),1)
    def test_one_submit_source_history_parent_and_replay(self):
        original,tid=self.begin();data=self.decision(tid)
        published=self.call('verifier_a','verify_decide',{'decision':data});self.assertEqual(published['status'],'decision_published')
        self.assertEqual(self.call('verifier_a','verify_decide',{'decision':data})['status'],'decision_published')
        value=self.call('requester','verify_resume',{'task_id':tid,'attempt_id':'attempt'});self.assertEqual(value['status'],'new_answer_saved')
        self.assertTrue(any(r['version_id']==published['receipt']['version_id'] for r in value['answer']['citations']))
        replay=self.call('requester','verify_resume',{'task_id':tid,'attempt_id':'attempt'});self.assertEqual(replay['model_calls'],0)
        self.assertEqual(len(self.adapter.calls),2)
        self.assertEqual(self.call('requester','answer',{'record_id':original['record_id']})['answer'],original['answer'])
        record=self.roles['requester'].index.db.execute('SELECT COUNT(*) FROM calls').fetchone()[0];self.assertEqual(record,2)
        with SourceStore(self.path/'app.sqlite3') as sources:
            current=sources.read_current(published['receipt']['source_key'],current_read_scopes=['A'],now=exp.now())
            self.assertEqual(current['trusted_source']['publisher_id'],'team-verifier-A');self.assertEqual(current['trusted_source']['publication_class'],'authorized_project_decision')
    def test_no_reply_incomplete_and_future_zero_generation(self):
        original,tid=self.begin()
        self.assertEqual(self.call('requester','verify_resume',{'task_id':tid,'attempt_id':'pending'})['status'],'not_ready')
        self.assertEqual(self.call('verifier_a','verify_decide',{'decision':{'task_id':tid,'conclusion':'已确认'}})['status'],'incomplete_decision')
        data=self.decision(tid);data['effective_from']='2027-01-01T00:00:00Z'
        value=self.call('verifier_a','verify_decide',{'decision':data});self.assertEqual(value['applicability'],'future')
        self.assertEqual(self.call('requester','verify_resume',{'task_id':tid,'attempt_id':'future'})['model_calls'],0)
        self.assertEqual(len(self.adapter.calls),1)
        with patch('byte_app.web.now',return_value='2027-01-02T00:00:00Z'):
            self.assertEqual(self.call('requester','verify_resume',{'task_id':tid,'attempt_id':'effective'})['status'],'new_answer_saved')
    def test_revoked_original_or_requester_hides_projection(self):
        original,tid=self.begin()
        config_path=self.path/'operator.json';config=json.loads(config_path.read_text(encoding='utf8'));config['team_authorizations']={'requester':{'active':False}};config_path.write_text(json.dumps(config),encoding='utf8')
        self.assertEqual(self.call('verifier_a','verify_tasks',{})['tasks'],[])
        config['team_authorizations']={};config_path.write_text(json.dumps(config),encoding='utf8')
        with SourceStore(self.path/'app.sqlite3') as sources:
            source=sources.list_current(current_read_scopes=['A'],now=exp.now())['sources'][0]
            item={k:source[k] for k in ('source_key','document','trusted_source')};item.update(read_scopes=[],ingested_at=exp.now());sources.publish_batch([item])
        self.assertEqual(self.call('verifier_a','verify_tasks',{})['tasks'],[])
        self.assertEqual(self.call('verifier_a','verify_decide',{'decision':self.decision(tid)})['status'],'unavailable');self.assertEqual(len(self.adapter.calls),1)
    def test_revoked_decision_and_failed_generation_not_resolved(self):
        original,tid=self.begin();published=self.call('verifier_a','verify_decide',{'decision':self.decision(tid)})
        with patch.object(self.adapter,'generate',side_effect=RuntimeError('fake failure')):
            failed=self.call('requester','verify_resume',{'task_id':tid,'attempt_id':'failed'})
        self.assertEqual((failed['status'],failed['model_calls']),('incomplete',1))
        self.assertEqual(self.call('requester','verify_resume',{'task_id':tid,'attempt_id':'failed'})['model_calls'],0)
        with SourceStore(self.path/'app.sqlite3') as sources:
            source=sources.read_current(published['receipt']['source_key'],current_read_scopes=['A'],now=exp.now());item={k:source[k] for k in ('document','trusted_source')};item.update(source_key=published['receipt']['source_key'],read_scopes=[],ingested_at=exp.now());sources.publish_batch([item])
        self.assertEqual(self.call('requester','verify_resume',{'task_id':tid,'attempt_id':'new'})['status'],'not_ready')
    def test_conflict_contract_invalid_binding_rejected(self):
        from byte_eval.runner import Response
        with patch.object(self.adapter,'generate',return_value=Response(json.dumps({'answer':'bad','citations':[],'conflict_candidates':[{'summary':'bad','scope':'retail-applications','citation_indices':[1,2]}]}))):
            result=self.call('requester','verify_ask',{'question':'q','project':'A'})
        self.assertEqual(result['status'],'failed');self.assertNotIn('conflict_candidates',result)

    def test_decision_collision_checks_other_project_before_binding(self):
        original,tid_a=self.begin()
        with SourceStore(self.path/'app.sqlite3') as sources:
            items=[exp.source_item(entry['title'],entry['text'],'synthetic-project-publisher','2026-11-30T00:00:00Z',project='B') for entry in self.fixture['documents']]
            self.assertEqual(sources.publish_batch(items)['status'],'published')
        _,tid_b=self.begin('B')
        data=self.decision(tid_a);data['task_id']=tid_b;data['decision_id']='reserved-B'
        published=self.call('verifier_b','verify_decide',{'decision':data});self.assertEqual(published['status'],'decision_published')
        collision=self.decision(tid_a);collision['decision_id']='reserved-B'
        self.assertEqual(self.call('verifier_a','verify_decide',{'decision':collision})['status'],'unavailable')
        self.assertEqual(self.call('verifier_b','verify_decide',{'decision':data})['status'],'decision_published')
        changed=deepcopy(data);changed['reason']='different'
        self.assertEqual(self.call('verifier_b','verify_decide',{'decision':changed})['status'],'conflict')
        self.assertEqual(len(self.adapter.calls),2)

    def test_decision_collision_revoked_source_task_and_future_record(self):
        _,tid=self.begin();data=self.decision(tid)
        published=self.call('verifier_a','verify_decide',{'decision':data});self.assertEqual(published['status'],'decision_published')
        changed=deepcopy(data);changed['reason']='different'
        with SourceStore(self.path/'app.sqlite3') as sources:
            db=sources.connection
            row=db.execute('SELECT payload FROM team_decisions WHERE id=?',(data['decision_id'],)).fetchone();saved=json.loads(row[0])
            future=deepcopy(saved);future['recorded_at']='2099-01-01T00:00:00Z'
            db.execute('UPDATE team_decisions SET payload=? WHERE id=?',(json.dumps(future),data['decision_id']))
        self.assertEqual(self.call('verifier_a','verify_decide',{'decision':changed})['status'],'unavailable')
        with SourceStore(self.path/'app.sqlite3') as sources:
            sources.connection.execute('UPDATE team_decisions SET payload=? WHERE id=?',(row[0],data['decision_id']))
        config_path=self.path/'operator.json';config=json.loads(config_path.read_text(encoding='utf8'));config['team_authorizations']={'requester':{'active':False}};config_path.write_text(json.dumps(config),encoding='utf8')
        self.assertEqual(self.call('verifier_a','verify_decide',{'decision':changed})['status'],'unavailable')
        config['team_authorizations']={};config_path.write_text(json.dumps(config),encoding='utf8')
        with SourceStore(self.path/'app.sqlite3') as sources:
            source=sources.read_current(published['receipt']['source_key'],current_read_scopes=['A'],now=exp.now())
            item={k:source[k] for k in ('document','trusted_source')};item.update(source_key=published['receipt']['source_key'],read_scopes=[],ingested_at=exp.now());sources.publish_batch([item])
        self.assertEqual(self.call('verifier_a','verify_decide',{'decision':changed})['status'],'unavailable')
        self.assertEqual(len(self.adapter.calls),1)

    def test_resolved_history_and_genuine_unresolved_are_distinct(self):
        from byte_eval.runner import Response
        original,tid=self.begin();published=self.call('verifier_a','verify_decide',{'decision':self.decision(tid)})
        generate=self.adapter.generate
        def response(status,bind=True):
            def make(messages):
                value=json.loads(generate(messages).content)
                indices=[i+1 for i,r in enumerate(value['citations']) if r['source_key']==published['receipt']['source_key']]
                original_indices=[value['citations'].index(r)+1 for r in self.task_evidence[tid]]
                value['conflict_candidates']=[{'summary':'Historical contradiction retained with original evidence; current applicability follows the decision.','scope':'retail-applications','citation_indices':original_indices,'status':'unresolved' if status in {'legacy','mixed'} else status,'resolution_citation_indices':indices if status=='resolved_historical' and bind else []}]
                if status=='resolved_historical' and not bind:value['conflict_candidates'][0]['resolution_citation_indices']=[original_indices[0]]
                if status=='legacy':
                    value['conflict_candidates'][0].pop('status');value['conflict_candidates'][0].pop('resolution_citation_indices')
                if status=='mixed':
                    historical=deepcopy(value['conflict_candidates'][0]);historical.update(status='resolved_historical',resolution_citation_indices=indices)
                    value['conflict_candidates'].insert(0,historical)
                if status=='wrong_scope':value['conflict_candidates'][0].update(status='resolved_historical',scope='other-scope',resolution_citation_indices=indices)
                return Response(json.dumps(value))
            return make
        with patch.object(self.adapter,'generate',side_effect=response('resolved_historical')):
            resolved=self.call('requester','verify_resume',{'task_id':tid,'attempt_id':'historical'})
        self.assertEqual(resolved['status'],'new_answer_saved')
        retained=resolved['answer']['conflict_candidates'][0];self.assertEqual(retained['status'],'resolved_historical');self.assertIn('Historical',retained['summary'])
        reread=self.call('requester','answer',{'record_id':resolved['answer']['record_id']});self.assertEqual(reread['conflict_candidates'],resolved['answer']['conflict_candidates'])
        self.assertEqual(self.call('requester','verify_start',{'record_id':resolved['answer']['record_id'],'candidate_index':0})['status'],'rejected')
        for attempt,status,bind in [('unresolved','unresolved',True),('unbound-resolution','resolved_historical',False),('legacy','legacy',True),('mixed','mixed',True),('wrong-scope','wrong_scope',True)]:
            with patch.object(self.adapter,'generate',side_effect=response(status,bind)):
                result=self.call('requester','verify_resume',{'task_id':tid,'attempt_id':attempt})
            self.assertEqual(result['status'],'conflict_unresolved')
        self.assertEqual(self.call('requester','answer',{'record_id':original['record_id']})['conflict_candidates'],original['conflict_candidates'])

    def test_experiment_dispositions_follow_exact_identity_not_order(self):
        refs=[entry['reference'] for entry in self.fixture['evidence_roles']]
        for evidence in [refs,list(reversed(refs))]:
            data=exp.decision('task',evidence,self.fixture['evidence_roles'])
            for ref,disposition in zip(evidence,data['dispositions']):
                role=next(entry['role'] for entry in self.fixture['evidence_roles'] if entry['reference']==ref)
                self.assertEqual(disposition['status'],'current' if role=='pause' else 'superseded')
        for field in ['source_key','version_id','paragraph_id']:
            altered=deepcopy(refs)
            if field=='source_key':altered[0][field]['upstream_source_id']='unknown'
            else:altered[0][field]='unknown'
            with self.assertRaises(ValueError):exp.decision('task',altered,self.fixture['evidence_roles'])

    def test_resolution_contract_rejects_missing_or_invalid_binding(self):
        from byte_app.qa import QuestionAnswerApp
        from byte_core.sources import encoded
        from byte_eval.runner import Response
        refs=[e['reference'] for e in self.fixture['evidence_roles']]
        candidate={'summary':'conflicting evidence','scope':'retail-applications','citation_indices':[1,2]}
        for status,indices in [('resolved_historical',[]),('resolved_historical',[3]),('unresolved',[1]),('unknown',[])]:
            value={'answer':'answer','citations':refs,'conflict_candidates':[{**candidate,'status':status,'resolution_citation_indices':indices}]}
            with self.assertRaises(ValueError):QuestionAnswerApp._verification_response(Response(encoded(value)),{encoded(r) for r in refs})

    def test_experiment_swapped_citations_uses_actual_application(self):
        from byte_eval.runner import Response
        class ReverseAdapter(exp.TeamFakeAdapter):
            def generate(self,messages):
                value=json.loads(super().generate(messages).content)
                value['citations'].reverse()
                return Response(json.dumps(value))
        for name,adapter in [('normal-order',exp.TeamFakeAdapter()),('reverse-order',ReverseAdapter())]:
            output=self.path/name;report=exp.run_experiment(output,adapter)
            self.assertEqual(report['status'],'new_answer_saved');self.assertEqual(report['model_calls'],2)
            steps=json.loads((output/'steps.json').read_text(encoding='utf8'))
            initial=next(s['result'] for s in steps if s['action']=='verify_ask')
            submitted=next(s['input']['decision'] for s in steps if s['action']=='verify_decide' and s['role']=='verifier_a' and 'dispositions' in s['input']['decision'])
            context=json.loads(adapter.calls[0][1]['content'])
            for disposition in submitted['dispositions']:
                candidate=initial['conflict_candidates'][0]
                ref=initial['citations'][candidate['citation_indices'][disposition['evidence_index']-1]-1]
                source=next(d for d in context['documents'] if d['source_key']==ref['source_key'] and d['version_id']==ref['version_id'])
                role=next(e['role'] for e in self.fixture['documents'] if e['title']==source['document']['title'])
                self.assertEqual(disposition['status'],'current' if role=='pause' else 'superseded')

if __name__=='__main__':unittest.main()
