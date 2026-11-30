from copy import deepcopy
from io import BytesIO
import importlib.util
import json
from pathlib import Path
from types import SimpleNamespace
import sys
import tempfile
import unittest
from unittest.mock import Mock

ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT/'src'))
from byte_app.web import WebApp, Handler
from byte_app.workbench import Index
from byte_app.resume import EvidenceStub
from byte_app.gateway import GatewayAdapter
from byte_core.sources import encoded

def load(file):
    spec=importlib.util.spec_from_file_location('t16_fixture',ROOT/file)
    mod=importlib.util.module_from_spec(spec);spec.loader.exec_module(mod);return mod
legacy=load('tests/resume/test_resume.py')

class AssemblyTests(unittest.TestCase):
    setUp=legacy.ResumeTests.setUp
    tearDown=legacy.ResumeTests.tearDown
    def test_estimate_exact_complete_input_without_side_effects(self):
        count=len(self.stub.calls);changes=self.app.qa.sources.connection.total_changes
        files=list(self.runtime.joinpath('traces').iterdir())
        options=self.identity|{'conversation_record_ids':[self.rid]}
        estimated=self.app.qa.estimate('保留原条件，继续？','A','session',**options)
        self.assertEqual(estimated['status'],'ready')
        self.assertEqual((len(self.stub.calls),self.app.qa.sources.connection.total_changes),(count,changes))
        self.assertEqual(files,list(self.runtime.joinpath('traces').iterdir()))
        value=self.app.qa.ask('保留原条件，继续？','A','session',**options)
        self.assertEqual(value['status'],'saved')
        self.assertEqual(estimated['character_count'],len(encoded(self.stub.calls[-1])))
        self.assertIn('original exact question?',encoded(self.stub.calls[-1]))
    def test_estimate_limit_and_revocation_recheck_zero_calls(self):
        self.app.qa.context_char_limit=5
        estimate=self.app.qa.estimate('q','A','session',**self.identity)
        self.assertEqual((estimate['status'],estimate['reason']),('rejected','context_char_limit'))
        self.app.qa.context_char_limit=200000
        self.assertEqual(self.app.qa.estimate('q','common','session',conversation_record_ids=[self.rid],**self.identity)['status'],'unavailable')
        source=self.app.qa.sources.list_current(current_read_scopes=['A'],now=legacy.NOW)['sources'][0]
        item={k:source[k] for k in ('source_key','document','trusted_source')};item.update(read_scopes=[],ingested_at=legacy.LATER)
        self.app.qa.sources.publish_batch([item])
        value=self.app.qa.estimate('q','A','session',conversation_record_ids=[self.rid],**(self.identity|{'now':legacy.LATER}))
        self.assertEqual(value['status'],'unavailable');self.assertNotIn('messages',value)
        self.assertEqual(len(self.stub.calls),1)

class FakeConnection:
    def __init__(self,request):self.input=BytesIO(request);self.output=bytearray()
    def makefile(self,*args):return self.input
    def sendall(self,data):self.output.extend(data)

class ResourceHttpTests(unittest.TestCase):
    def setUp(self):
        base=ROOT/'.coordination/runtime';base.mkdir(parents=True,exist_ok=True)
        self.temp=tempfile.TemporaryDirectory(dir=base);self.path=Path(self.temp.name)/'app'
        self.factory=Mock(side_effect=EvidenceStub)
        self.app=WebApp(self.path,mode='gateway',factory=self.factory)
        self.server=SimpleNamespace(app=self.app,server_port=8765,token='fake-csrf')
    def tearDown(self):self.app.index.db.close();self.temp.cleanup()
    def request(self,action,data=None):
        method='GET' if action=='state' else 'POST'
        body=json.dumps(data).encode() if method=='POST' else b''
        raw=(f'{method} /api/{action} HTTP/1.0\r\nHost: 127.0.0.1:8765\r\nOrigin: http://127.0.0.1:8765\r\nX-Byte-Token: fake-csrf\r\nContent-Type: application/json\r\nContent-Length: {len(body)}\r\n\r\n').encode()+body
        connection=FakeConnection(raw);Handler(connection,('127.0.0.1',12345),self.server)
        header,payload=bytes(connection.output).split(b'\r\n\r\n',1)
        self.assertIn(b'200',header.splitlines()[0]);return json.loads(payload)
    def prepare(self):
        self.request('import',{'title':'个人合成','text':'本人参数未确定','confirmed':True})
        return self.request('ask',{'question':'参数是多少'})
    def test_estimate_via_actual_http_handler_no_reservation_or_history(self):
        self.request('import',{'title':'个人合成','text':'本人参数未确定','confirmed':True})
        before=self.app.index.count('gateway')
        value=self.request('estimate',{'question':'q','project':'A'})
        self.assertEqual(value['status'],'ready');self.assertGreater(value['character_count'],0)
        self.assertEqual(self.app.index.count('gateway'),before);self.factory.assert_not_called()
        self.assertEqual(self.request('state')['records'],[])
        self.assertEqual(value['feedback']['outbound'],'not_attempted')
    def test_exhausted_blocks_new_but_reads_completed_restore(self):
        original=self.prepare()
        issue=self.request('create',{'record_id':original['record_id'],'gap':'本人设定'})['issue_id']
        self.request('confirm',{'issue_id':issue,'statement':'明确设为17'})
        self.request('publish',{'issue_id':issue,'title':'补充','text':'本人合成17','confirmed':True})
        completed=self.request('resume',{'issue_id':issue,'new_attempt':False});self.assertEqual(completed['status'],'completed')
        self.app.index.db.executemany("INSERT INTO calls VALUES (?,'gateway','unknown')",[("quota-seed-"+str(i),) for i in range(997)])
        state=self.request('state');self.assertEqual(state['budget']['remaining'],0)
        before=self.app.adapter.adapter.calls
        denied=self.request('ask',{'question':'新请求'})
        self.assertEqual(denied['reason'],'workspace_request_limit')
        self.assertEqual((denied['model_calls'],denied['feedback']['reservation_created'],denied['feedback']['outbound']),(0,False,'not_attempted'))
        replay=self.request('resume',{'issue_id':issue,'new_attempt':False})
        self.assertEqual((replay['status'],replay['model_calls']),('completed',0))
        self.assertEqual(self.request('answer',{'record_id':original['record_id']})['status'],'available')
        self.assertEqual(self.request('citation',{'record_id':original['record_id'],'index':0})['status'],'available')
        self.assertEqual(self.request('compare',{'issue_id':issue})['status'],'available')
        self.assertEqual(self.app.adapter.adapter.calls,before)
        self.assertEqual(self.app.index.count('gateway'),999)
    def test_invalid_no_material_and_configuration_failure_safe(self):
        missing=self.request('ask',{'question':'q'})
        self.assertEqual(missing['feedback']['reason'],'no_project_material')
        invalid=self.request('ask',{'question':''})
        self.assertEqual(invalid['feedback']['reason'],'invalid_input')
        self.request('import',{'title':'s','text':'合成','confirmed':True})
        from byte_app.gateway import GatewayError
        self.app.adapter.factory=Mock(side_effect=GatewayError('invalid_gateway_configuration'))
        value=self.request('ask',{'question':'q'})
        self.assertEqual(value['model_calls'],1)
        self.assertEqual(value['feedback']['reason'],'invalid_gateway_configuration')
        self.assertEqual((value['feedback']['reservation_created'],value['feedback']['outbound']),(True,'not_attempted'))
    def test_transport_attempt_is_not_provider_receipt(self):
        env=Path(self.temp.name)/'fake.env';env.write_text('OPENAI_API_KEY=fake-secret\nOPENAI_BASE_URL=https://invalid.example/v1\n',encoding='utf8')
        class Opener:
            def open(self,*args,**kwargs):raise TimeoutError('fake-secret MUST NOT APPEAR')
        self.app.adapter.factory=lambda:GatewayAdapter(env_file=env,model='gpt-6.1-sol',reasoning_effort='low',max_completion_tokens=1024,timeout=1,opener=Opener())
        value=self.prepare()
        self.assertEqual(value['feedback']['reason'],'gateway_transport_error')
        self.assertEqual((value['feedback']['outbound'],value['feedback']['provider_received']),('attempted','unknown'))
        self.assertNotIn('fake-secret',json.dumps(value));self.assertNotIn('MUST NOT',json.dumps(value))

if __name__=='__main__':unittest.main()
