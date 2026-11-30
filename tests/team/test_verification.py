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
        self.temp=tempfile.TemporaryDirectory(dir=root);self.path=Path(self.temp.name);self.adapter=exp.TeamFakeAdapter();self.roles=exp.create_roles(self.path,self.adapter);self.fixture=exp.seed(self.path)
    def tearDown(self):
        for app in self.roles.values():app.index.db.close()
        self.temp.cleanup()
    def call(self,role,action,data):
        body=json.dumps(data).encode();raw=(f'POST /api/{action} HTTP/1.0\r\nHost: 127.0.0.1:8765\r\nOrigin: http://127.0.0.1:8765\r\nX-Byte-Token: local-test\r\nContent-Type: application/json\r\nContent-Length: {len(body)}\r\n\r\n').encode()+body
        connection=Connection(raw);Handler(connection,('127.0.0.1',1),SimpleNamespace(server_port=8765,app=self.roles[role],token='local-test'))
        header,value=bytes(connection.output).split(b'\r\n\r\n',1);self.assertIn(b'200',header.splitlines()[0]);return json.loads(value)
    def begin(self):
        first=self.call('requester','verify_ask',{'question':self.fixture['question'],'project':'A'});self.assertEqual(first['status'],'saved')
        task=self.call('requester','verify_start',{'record_id':first['record_id'],'candidate_index':0});self.assertEqual(task['status'],'pending_verification');return first,task['task_id']
    def test_independent_scoped_verifier_no_history_owner_bypass(self):
        original,tid=self.begin()
        tasks=self.call('verifier_a','verify_tasks',{})['tasks'];self.assertEqual(tasks[0]['task_id'],tid);self.assertEqual(len(tasks[0]['evidence']),2)
        self.assertEqual(self.call('verifier_b','verify_tasks',{})['tasks'],[])
        self.assertEqual(self.call('contributor','verify_tasks',{})['tasks'],[])
        self.assertEqual(self.call('verifier_a','answer',{'record_id':original['record_id']})['status'],'unavailable')
        self.assertEqual(self.call('contributor','verify_decide',{'decision':exp.decision(tid)})['status'],'unavailable')
        self.assertEqual(self.call('contributor','verify_decide',{'decision':exp.decision(tid),'principal':'team-verifier-A'})['status'],'rejected')
        self.assertEqual(len(self.adapter.calls),1)
    def test_one_submit_source_history_parent_and_replay(self):
        original,tid=self.begin();data=exp.decision(tid)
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
        data=exp.decision(tid);data['effective_from']='2027-01-01T00:00:00Z'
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
        self.assertEqual(self.call('verifier_a','verify_decide',{'decision':exp.decision(tid)})['status'],'unavailable');self.assertEqual(len(self.adapter.calls),1)
    def test_revoked_decision_and_failed_generation_not_resolved(self):
        original,tid=self.begin();published=self.call('verifier_a','verify_decide',{'decision':exp.decision(tid)})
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

if __name__=='__main__':unittest.main()
