from copy import deepcopy
from datetime import timedelta
import importlib.util
import json
from pathlib import Path
import sys,tempfile,unittest
from unittest.mock import patch
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT/'src'))
from byte_core.sources import SourceStore,instant,encoded
from byte_eval.runner import Response
from byte_app.web import WebApp
spec=importlib.util.spec_from_file_location('follow_experiment',ROOT/'evaluation/app/experiment_team.py');exp=importlib.util.module_from_spec(spec);spec.loader.exec_module(exp)

class SubscriptionTests(unittest.TestCase):
    def setUp(self):
        root=ROOT/'.coordination/runtime';root.mkdir(exist_ok=True,parents=True)
        self.temp=tempfile.TemporaryDirectory(dir=root);self.path=Path(self.temp.name)
        self.adapter=exp.FollowFakeAdapter();self.roles=exp.create_roles(self.path,self.adapter)
        self.fixture=json.loads((ROOT/'evaluation/team/subscription-fixture.json').read_text(encoding='utf8'))
        case=self.fixture['gap']
        with SourceStore(self.path/'app.sqlite3') as s:s.publish_batch([exp.source_item(case['initial_title'],case['initial_text'],'synthetic-observer','2026-11-30T00:00:00Z')])
    def tearDown(self):
        for app in self.roles.values():app.index.db.close()
        self.temp.cleanup()
    def call(self,role,action,data):return self.roles[role].handle(action,data)
    def begin(self,mode='gap'):
        value=self.call('requester','follow_ask',{'question':self.fixture['gap']['question'],'project':'A'})
        self.assertEqual(value['status'],'saved')
        configured=self.call('requester','follow_set',{'record_id':value['record_id'],'mode':mode})
        self.assertEqual(configured['status'],'active');return value,configured['subscription']
    def publish(self,pid='new',text=None,project='A'):
        return self.call('contributor','contribute',{'publication_id':pid,'title':'Synthetic independent source','text':text or self.fixture['gap']['new_text'],'project':project,'confirmed':True})
    def reanswer_latest(self):
        rid=self.state()['results'][0]['result_id']
        return self.call('requester','follow_reanswer',{'result_id':rid})
    def state(self):return self.call('requester','follow_list',{})
    def revoke(self,receipt):
        with SourceStore(self.path/'app.sqlite3') as s:
            source=s.read_current(receipt['source_key'],current_read_scopes=['A','B'],now=exp.now())
            item={k:source[k] for k in ('document','trusted_source')};item.update(source_key=receipt['source_key'],read_scopes=[],ingested_at=exp.now());s.publish_batch([item])
    def test_default_seven_days_and_independent_gap_completion(self):
        first,sub=self.begin()
        self.assertEqual(instant(first['subscription']['expires_at'])-instant(first['subscription']['created_at']),timedelta(days=7))
        published=self.publish();self.assertEqual(published['status'],'published');self.assertEqual(published['model_calls'],1)
        alert=self.state()['results'][0];self.assertEqual(alert['status'],'alert_ready');self.assertTrue(alert['unread'])
        reanswered=self.reanswer_latest();self.assertEqual(reanswered['status'],'new_answer_saved');self.assertEqual(reanswered['model_calls'],1)
        state=self.state();self.assertEqual(state['subscriptions'][0]['status'],'completed')
        result=state['results'][0];self.assertEqual(result['status'],'new_answer_saved');self.assertTrue(result['unread'])
        self.assertEqual(result['original_record_id'],first['record_id']);self.assertNotEqual(result['new_record_id'],first['record_id'])
        self.assertTrue(any(r['source_key']==published['receipt']['source_key'] for r in result['answer']['citations']))
        self.assertEqual(self.call('contributor','answer',{'record_id':first['record_id']})['status'],'unavailable')
        self.assertEqual(self.call('contributor','follow_list',{})['results'],[])
        self.assertEqual(self.call('contributor','follow_cancel',{'subscription_id':sub['subscription_id']})['status'],'unavailable')
        before=len(self.adapter.calls);self.assertTrue(self.publish()['replayed']);self.assertEqual(len(self.adapter.calls),before)
        self.roles['requester'].index.db.close();self.roles['requester']=WebApp(self.path,team_session='requester',factory=lambda:self.adapter)
        self.assertEqual(self.state()['results'][0]['new_record_id'],result['new_record_id']);self.assertEqual(len(self.adapter.calls),before)
    def test_default_recent_not_only_explicit_subscription_and_normal_import(self):
        # Ask a resolved question (no gap) -> passive 'recent' 7-day safety net wakes on adjustment/breaking via normal import!
        first=self.call('requester','ask',{'question':'上海服饰试点当前状态是什么？','project':'A'})
        self.assertEqual(first['subscription']['mode'],'recent')
        self.assertEqual(self.call('contributor','import',{'title':'source','text':self.fixture['change']['new_text'],'project':'A','confirmed':True})['status'],'published')
        self.assertEqual(self.state()['results'][0]['status'],'alert_ready')
        self.assertEqual(self.reanswer_latest()['status'],'new_answer_saved')
    def test_unrelated_duplicate_no_substantive_change(self):
        _,sub=self.begin('continuous');self.assertIsNone(sub['expires_at']);before=len(self.adapter.calls)
        self.publish('other-project',project='B')
        self.publish('format-only',text=self.fixture['gap']['initial_text']+'\n ')
        self.assertEqual(len(self.adapter.calls),before);self.assertEqual(self.state()['results'],[])
        # E2: unrelated region goes through semantic check (not fragile literal veto) and yields 0 alerts
        region_res=self.publish('other-region',text=self.fixture['gap']['new_text'].replace('上海','北京'))
        self.assertEqual(region_res['model_calls'],1);self.assertEqual(self.state()['results'],[])
        result=self.publish('no-change',text=self.fixture['no_change_text']);self.assertEqual(result['model_calls'],1)
        self.assertEqual(self.state()['results'],[])
    def test_cancel_expiry_and_explicit_extension(self):
        first,sub=self.begin();end=(instant(exp.now())+timedelta(days=20)).isoformat()
        extended=self.call('requester','follow_set',{'record_id':first['record_id'],'mode':'change','expires_at':end})
        self.assertEqual(extended['subscription']['expires_at'],end)
        with patch('byte_app.web.now',return_value=(instant(end)+timedelta(seconds=1)).isoformat()):
            self.assertEqual(self.publish('expired')['model_calls'],0);self.assertEqual(self.state()['subscriptions'][0]['status'],'expired')
        self.assertEqual(self.call('requester','follow_cancel',{'subscription_id':sub['subscription_id']})['status'],'cancelled')
        self.assertEqual(self.publish('cancelled')['model_calls'],0)
    def test_owner_and_source_revocation_blocks_calls_and_detail(self):
        first,sub=self.begin();published=self.publish();self.assertTrue(self.state()['results'])
        self.revoke(published['receipt']);before=len(self.adapter.calls);self.assertEqual(self.state()['results'],[]);self.assertEqual(len(self.adapter.calls),before)
        config_path=self.path/'operator.json';config=json.loads(config_path.read_text(encoding='utf8'));config['team_authorizations']={'requester':{'active':False}};config_path.write_text(json.dumps(config),encoding='utf8')
        self.assertEqual(self.publish('owner-revoked')['model_calls'],0)
        self.assertEqual(self.call('requester','follow_list',{})['status'],'unavailable')
    def test_semantic_failure_persists_unknown_no_retries(self):
        self.begin()
        with patch.object(self.adapter,'generate',side_effect=RuntimeError('fake matching failure')):published=self.publish()
        self.assertEqual(published['model_calls'],1);self.assertEqual(self.state()['results'][0]['status'],'result_unknown')
        before=len(self.adapter.calls);self.assertEqual(self.publish()['model_calls'],0);self.assertEqual(len(self.adapter.calls),before)
    def test_conflict_and_unresolved_reanswer_never_completed(self):
        _,sub=self.begin();generate=self.adapter.generate
        def conflict(messages):
            value=json.loads(generate(messages).content)
            if 'matches' in value:
                for match in value['matches']:match['kind']='conflict';match['severity']='breaking'
            return Response(encoded(value))
        with patch.object(self.adapter,'generate',side_effect=conflict):published=self.publish()
        self.assertEqual(published['model_calls'],1);self.assertEqual(self.state()['results'][0]['status'],'pending_verification');self.assertEqual(self.state()['subscriptions'][0]['status'],'active')
    def test_saved_unresolved_reanswer_is_not_a_completed_gap(self):
        first,sub=self.begin();generate=self.adapter.generate
        def unresolved(messages):
            value=json.loads(generate(messages).content)
            if 'follow_candidate' in value:
                value['conflict_candidates']=[{'summary':'Still conflicting','scope':'retail-applications','citation_indices':[1,2],'status':'unresolved','resolution_citation_indices':[]}]
            return Response(encoded(value))
        published=self.publish();self.assertEqual(published['model_calls'],1)
        with patch.object(self.adapter,'generate',side_effect=unresolved):
            reans=self.reanswer_latest()
        self.assertEqual(reans['model_calls'],1);self.assertEqual(self.state()['results'][0]['status'],'conflict_unresolved');self.assertEqual(self.state()['subscriptions'][0]['status'],'active')
    def test_generation_failure_and_remaining_gap_keep_subscription_active(self):
        self.begin()
        published=self.publish();self.assertEqual(published['model_calls'],1)
        with patch.object(self.adapter,'generate',side_effect=RuntimeError('fake answer failure')):
            reans=self.reanswer_latest()
        self.assertEqual(reans['model_calls'],1);self.assertEqual(self.state()['results'][0]['status'],'generation_failed');self.assertEqual(self.state()['subscriptions'][0]['status'],'active')
        before=len(self.adapter.calls);self.assertEqual(self.reanswer_latest()['model_calls'],0);self.assertEqual(len(self.adapter.calls),before)
    def test_publication_budget_is_bounded_not_all_history_regenerated(self):
        for _ in range(12):self.begin('continuous')
        before=len(self.adapter.calls);published=self.publish()
        # E4: single batch check evaluates BATCH_LIMIT=10 in 1 call with 0 blocking re-answers!
        self.assertEqual(published['model_calls'],1)
        self.assertEqual(len(self.adapter.calls)-before,1)
        self.assertEqual(len(self.state()['results']),10)
        with SourceStore(self.path/'app.sqlite3') as s:
            events=[json.loads(row[0]) for row in s.connection.execute('SELECT payload FROM app_follow_events')]
        self.assertEqual(len(events[0]['deferred_subscription_ids']),2)
    def test_formal_conflict_requires_real_decision_even_if_match_claims_filled(self):
        generate=self.adapter.generate
        def original_conflict(messages):
            value=json.loads(generate(messages).content)
            if 'follow_candidate' in value:value['conflict_candidates']=[{'summary':'Needs scoped decision','scope':'retail-applications','citation_indices':[1,2]}]
            return Response(encoded(value))
        extra=exp.source_item('Second original evidence',self.fixture['gap']['initial_text']+' Additional original evidence.','synthetic-observer','2026-11-30T00:00:00Z')
        with SourceStore(self.path/'app.sqlite3') as s:s.publish_batch([extra])
        with patch.object(self.adapter,'generate',side_effect=original_conflict):self.begin()
        published=self.publish();self.assertEqual(published['model_calls'],1)
        self.assertEqual(self.state()['results'][0]['status'],'pending_verification')
    def test_actual_http_follow_and_ordinary_publication(self):
        from io import BytesIO
        from types import SimpleNamespace
        from byte_app.web import Handler
        class Connection:
            def __init__(self,raw):self.raw=BytesIO(raw);self.output=bytearray()
            def makefile(self,*args):return self.raw
            def sendall(self,value):self.output.extend(value)
        def http(role,action,data):
            body=json.dumps(data).encode()
            headers=f'POST /api/{action} HTTP/1.0\r\nHost: 127.0.0.1:8765\r\nOrigin: http://127.0.0.1:8765\r\nX-Byte-Token: test\r\nContent-Type: application/json\r\nContent-Length: {len(body)}\r\n\r\n'
            connection=Connection(headers.encode()+body);Handler(connection,('127.0.0.1',1),SimpleNamespace(server_port=8765,app=self.roles[role],token='test'))
            header,result=bytes(connection.output).split(b'\r\n\r\n',1);self.assertIn(b'200',header.splitlines()[0]);return json.loads(result)
        self.call=http;self.begin();self.publish()
        self.assertEqual(self.state()['results'][0]['status'],'alert_ready')
        self.assertEqual(self.reanswer_latest()['status'],'new_answer_saved')

    def test_numeric_punctuation_change_is_not_deduplicated(self):
        from byte_app.subscriptions import normalized
        for before,after in [('1.5','15'),('+1','-1'),('1:5','15'),('1-5','15'),('5%','5')]:
            self.assertNotEqual(normalized(before),normalized(after))
        old_text='上海服饰费用为1.5元'
        with SourceStore(self.path/'app.sqlite3') as s:s.publish_batch([exp.source_item('Synthetic fee observation',old_text,'synthetic-observer','2026-11-30T00:00:00Z')])
        first=self.call('requester','follow_ask',{'question':'上海服饰费用是多少？','project':'A'})
        self.call('requester','follow_set',{'record_id':first['record_id'],'mode':'continuous'})
        before=len(self.adapter.calls);self.publish('whitespace-only',text=old_text+'\n  ');self.assertEqual(len(self.adapter.calls),before)
        changed=self.publish('decimal-change',text='上海服饰费用为15元')
        self.assertEqual(changed['model_calls'],1);self.assertEqual(len(self.adapter.calls),before+1)
        self.assertEqual(self.reanswer_latest()['status'],'new_answer_saved')

    def test_original_gap_filled_with_unrequested_advice_retained(self):
        self.begin();generate=self.adapter.generate
        def advice(messages):
            value=json.loads(generate(messages).content)
            if 'follow_candidate' in value:
                value['answer']='The requested mailbox is contact@example.test; delivery testing is an optional next step.'
                value['follow_candidate']['gap']='Optional delivery verification has not been performed.'
            return Response(encoded(value))
        published=self.publish();self.assertEqual(published['model_calls'],1)
        with patch.object(self.adapter,'generate',side_effect=advice):
            self.reanswer_latest()
        state=self.state();self.assertEqual(state['subscriptions'][0]['status'],'completed')
        result=state['results'][0];self.assertEqual(result['status'],'new_answer_saved')
        self.assertIn('Optional',result['answer']['follow_candidate']['gap'])
        self.assertEqual(result['answer']['follow_candidate']['original_gap']['target_gap'],state['subscriptions'][0]['focus']['gap'])

    def test_required_original_gap_remains_even_when_new_gap_is_empty(self):
        generate=self.adapter.generate
        def required_initial(messages):
            value=json.loads(generate(messages).content)
            if 'follow_candidate' in value:value['follow_candidate']['gap']='The mailbox AND a verified delivery result are required.'
            return Response(encoded(value))
        with patch.object(self.adapter,'generate',side_effect=required_initial):
            first=self.call('requester','follow_ask',{'question':'上海服饰接收邮箱及实际投递验证结果是什么？','project':'A'})
        self.call('requester','follow_set',{'record_id':first['record_id'],'mode':'gap'})
        def remains(messages):
            value=json.loads(generate(messages).content)
            if 'follow_candidate' in value:
                value['follow_candidate']['gap']=''
                value['follow_candidate']['original_gap'].update(status='remaining',citation_indices=[])
            return Response(encoded(value))
        self.publish()
        with patch.object(self.adapter,'generate',side_effect=remains):
            self.reanswer_latest()
        state=self.state();self.assertEqual(state['subscriptions'][0]['status'],'active');self.assertEqual(state['results'][0]['status'],'gap_incomplete')

    def test_gap_completion_needs_original_target_and_new_source_binding(self):
        self.begin();generate=self.adapter.generate
        def wrong_binding(messages):
            value=json.loads(generate(messages).content)
            if 'follow_candidate' in value:
                context=json.loads(messages[1]['content'])
                old_ids={d['version_id'] for d in context['documents'] if d['trusted_source']['publisher_id']=='synthetic-observer'}
                value['follow_candidate']['original_gap']['citation_indices']=[i+1 for i,r in enumerate(value['citations']) if r['version_id'] in old_ids]
            return Response(encoded(value))
        self.publish()
        with patch.object(self.adapter,'generate',side_effect=wrong_binding):
            self.reanswer_latest()
        self.assertEqual(self.state()['results'][0]['status'],'gap_incomplete');self.assertEqual(self.state()['subscriptions'][0]['status'],'active')
        def wrong_target(messages):
            value=json.loads(generate(messages).content)
            if 'follow_candidate' in value:value['follow_candidate']['original_gap']['target_gap']='an invented target'
            return Response(encoded(value))
        self.publish('wrong-target',text=self.fixture['gap']['new_text']+' New observation.')
        with patch.object(self.adapter,'generate',side_effect=wrong_target):
            self.reanswer_latest()
        self.assertEqual(self.state()['results'][0]['status'],'generation_failed')
    def test_gap_and_change_experiment_entry_points(self):
        for kind in ['gap','change']:
            report=getattr(exp,'run_'+kind+'_experiment')(self.path/kind,exp.FollowFakeAdapter())
            self.assertEqual(report['status'],'new_answer_saved');self.assertTrue(all(report['negative_checks'].values()))

if __name__=='__main__':unittest.main()
