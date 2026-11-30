import importlib.util
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT/'src'))
from byte_app.gateway import GatewayAdapter,GatewayError,REQUEST_LIMIT
from byte_app.web import WebApp
from byte_app.resume import EvidenceStub

spec=importlib.util.spec_from_file_location('t19_resource_fixture',ROOT/'tests/usability/test_resources.py')
resource=importlib.util.module_from_spec(spec);spec.loader.exec_module(resource)

class RequestLimitTests(unittest.TestCase):
    setUp=resource.ResourceHttpTests.setUp
    tearDown=resource.ResourceHttpTests.tearDown
    request=resource.ResourceHttpTests.request
    def test_existing_six_remaining_993_seventh_boundary_and_reopen(self):
        self.app.index.db.executemany("INSERT INTO calls VALUES (?,'gateway','unknown')",[("existing-"+str(i),) for i in range(6)])
        original=[tuple(row) for row in self.app.index.db.execute('SELECT * FROM calls ORDER BY rowid')]
        state=self.request('state')
        self.assertEqual((state['budget']['limit'],state['budget']['reserved'],state['budget']['remaining']),(999,6,993))
        self.request('import',{'title':'local synthetic','text':'personal synthetic source','confirmed':True})
        self.app.adapter.factory=None
        with patch('byte_app.gateway.GatewayAdapter',return_value=EvidenceStub()) as construct:
            seventh=self.request('ask',{'question':'seventh'})
        self.assertEqual(seventh['status'],'saved')
        self.assertEqual(construct.call_args.kwargs['max_requests'],999)
        self.assertEqual((construct.call_args.kwargs['max_completion_tokens'],construct.call_args.kwargs['timeout']),(1024,60))
        self.assertEqual(original,[tuple(row) for row in self.app.index.db.execute('SELECT * FROM calls ORDER BY rowid LIMIT 6')])
        self.app.index.db.close();self.app=WebApp(self.path,mode='gateway',factory=self.factory);self.server.app=self.app
        self.assertEqual(self.request('state')['budget']['remaining'],992)
        self.app.index.db.executemany("INSERT INTO calls VALUES (?,'gateway','unknown')",[("boundary-"+str(i),) for i in range(991)])
        self.assertEqual(self.app.index.count('gateway'),998)
        self.assertEqual(self.request('ask',{'question':'999th'})['status'],'saved')
        denied=self.request('ask',{'question':'1000th'})
        self.assertEqual((denied['reason'],denied['model_calls']),('workspace_request_limit',0))
        self.assertFalse(denied['feedback']['reservation_created']);self.assertEqual(denied['feedback']['outbound'],'not_attempted')
        self.assertIn('999',denied['feedback']['summary'])
        self.app.index.db.close();self.app=WebApp(self.path,mode='gateway',factory=self.factory);self.server.app=self.app
        self.assertEqual((self.request('state')['budget']['reserved'],self.request('state')['budget']['remaining']),(999,0))
    def test_gateway_accepts_999_seventh_and_999_then_rejects_1000(self):
        self.assertEqual(REQUEST_LIMIT,999)
        env=Path(self.temp.name)/'fake.env';env.write_text('OPENAI_API_KEY=fake-only\nOPENAI_BASE_URL=https://gateway.invalid/v1\n',encoding='utf8')
        class Reply:
            def __enter__(self):return self
            def __exit__(self,*args):pass
            def getcode(self):return 200
            def read(self,limit):return json.dumps({'choices':[{'finish_reason':'stop','message':{'content':'synthetic'}}]}).encode()[:limit]
        class Opener:
            def __init__(self):self.calls=0
            def open(self,*args,**kwargs):self.calls+=1;return Reply()
        opener=Opener();adapter=GatewayAdapter(env_file=env,model='gpt-6.1-sol',reasoning_effort='low',max_completion_tokens=1024,timeout=1,max_requests=999,opener=opener)
        adapter._count=6;adapter.generate([]);self.assertEqual(adapter.request_count,7)
        adapter._count=998;adapter.generate([]);self.assertEqual(adapter.request_count,999)
        with self.assertRaisesRegex(GatewayError,'gateway_request_limit'):adapter.generate([])
        self.assertEqual(opener.calls,2)
        with self.assertRaises(GatewayError):GatewayAdapter(env_file=env,model='gpt-6.1-sol',reasoning_effort='low',max_completion_tokens=1024,timeout=1,max_requests=1000,opener=opener)
