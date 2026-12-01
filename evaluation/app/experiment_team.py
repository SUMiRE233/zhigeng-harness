"""Coordinator-injected real adapter entry; CLI defaults to explicit fake flow."""
from dataclasses import asdict
import argparse
import json
from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT/'src'))
from byte_app.web import WebApp
from byte_app.workbench import source_item,now
from byte_core.sources import SourceStore,encoded,instant
from byte_eval.runner import AdapterInfo,Response

class TeamFakeAdapter:
    info=AdapterInfo(model='offline-team-contract-stub',adapter='synthetic-contract-only')
    def __init__(self):self.calls=[]
    def generate(self,messages):
        self.calls.append(json.loads(json.dumps(messages)))
        context=json.loads(messages[1]['content']);documents=context['documents']
        refs=[{'source_key':d['source_key'],'version_id':d['version_id'],'paragraph_id':d['document']['paragraphs'][0]['id']} for d in documents]
        decided=any(d['document']['kind']=='verification_decision' and instant(d['document']['effective_from'])<=instant(context['now']) for d in documents)
        candidates=[] if decided else [{'summary':'【离线模拟】两份证据需负责人核验，仅验证合同','scope':'retail-applications','citation_indices':[1,2]}]
        return Response(encoded({'answer':'【离线模拟】仅验证证据、决定与历史保存，不判断业务结论。','citations':refs,'conflict_candidates':candidates}))

def create_roles(output,adapter):
    return {role:WebApp(output,mode='gateway' if adapter.info.is_real else 'stub',factory=lambda:adapter,team_session=role) for role in ('requester','contributor','verifier_a','verifier_b')}

def seed(output):
    fixture=json.loads((ROOT/'evaluation/team/conflict-fixture.json').read_text(encoding='utf8'))
    items=[]
    for entry in fixture['documents']:
        item=source_item(entry['title'],entry['text'],'synthetic-project-publisher','2026-11-30T00:00:00Z',project=fixture['project'])
        item['trusted_source'].update(publication_class='project_notice',confirmation_status='synthetic_published_notice',provenance='independent synthetic team fixture')
        items.append(item)
    with SourceStore(output/'app.sqlite3') as sources:
        if sources.publish_batch(items)['status']!='published':raise RuntimeError('seed failed')
        fixture['evidence_roles']=[]
        for entry,item in zip(fixture['documents'],items):
            source=sources.read_current(item['source_key'],current_read_scopes=[fixture['project']],now=now())
            for paragraph in source['document']['paragraphs']:
                fixture['evidence_roles'].append({'reference':{'source_key':item['source_key'],'version_id':source['version_id'],'paragraph_id':paragraph['id']},'role':entry['role']})
    return fixture

def decision(task_id,evidence,evidence_roles):
    roles={encoded(item['reference']):item['role'] for item in evidence_roles}
    if not evidence or any(roles.get(encoded(ref)) not in {'pause','continue'} for ref in evidence):raise ValueError('unmapped synthetic evidence identity')
    return {'decision_id':'synthetic-scoped-decision','task_id':task_id,'scope':'retail-applications',
      'conclusion':'【合成项目负责人决定】本范围内上海服饰新增申请继续暂停，已审批客户原流程不受影响。',
      'reason':'两份通知同范围冲突；以本决定明确暂停通知对新增申请有效，受理通知不适用于本范围新增。',
      'dispositions':[{'evidence_index':i+1,'status':'current' if roles[encoded(ref)]=='pause' else 'superseded','applicability':'项目A上海服饰新增范围；已审批存量流程不变'} for i,ref in enumerate(evidence)],
      'effective_from':now(),'effective_to':None}

def run_experiment(output,adapter):
    """Real callers must inject the coordinator's shared 60-attempt ledger guard."""
    output=Path(output).resolve()
    if not output.is_relative_to((ROOT/'.coordination/runtime').resolve()):raise ValueError('ignored output required')
    output.mkdir(parents=True,exist_ok=False);roles=create_roles(output,adapter);steps=[]
    def count():
        if hasattr(adapter,'request_count'):return adapter.request_count
        return len(getattr(adapter,'calls',[]))
    def call(role,action,data):
        before=count();value=roles[role].handle(action,data)
        steps.append({'role':role,'action':action,'input':data,'result':value,'adapter_count_before':before,'adapter_count_after':count()})
        (output/'steps.json').write_text(json.dumps(steps,ensure_ascii=False,indent=2),encoding='utf8')
        (output/'adapter-calls.json').write_text(json.dumps(adapter.calls,ensure_ascii=False,indent=2),encoding='utf8')
        return value
    try:
        fixture=seed(output)
        initial=call('requester','verify_ask',{'question':fixture['question'],'project':'A'})
        if initial.get('status')!='saved' or not initial.get('conflict_candidates'):
            report={'status':'candidate_not_found','model_calls':count(),'semantic_review':'required','simulation':not adapter.info.is_real}
        else:
            task=call('requester','verify_start',{'record_id':initial['record_id'],'candidate_index':0})
            if task.get('status')!='pending_verification':raise RuntimeError('verification not created')
            tid=task['task_id'];candidate=initial['conflict_candidates'][0]
            evidence=[initial['citations'][i-1] for i in candidate['citation_indices']]
            decision_input=decision(tid,evidence,fixture['evidence_roles'])
            call('verifier_a','verify_tasks',{})
            denied=call('contributor','verify_decide',{'decision':decision_input})
            incomplete=call('verifier_a','verify_decide',{'decision':{'task_id':tid,'conclusion':'已确认'}})
            pending=call('requester','verify_resume',{'task_id':tid,'attempt_id':'before-decision'})
            published=call('verifier_a','verify_decide',{'decision':decision_input})
            resumed=call('requester','verify_resume',{'task_id':tid,'attempt_id':'after-decision'})
            replay=call('requester','verify_resume',{'task_id':tid,'attempt_id':'after-decision'})
            private=call('verifier_a','answer',{'record_id':initial['record_id']})
            report={'status':resumed['status'],'model_calls':count(),'simulation':not adapter.info.is_real,'model':asdict(adapter.info),
              'negative_checks':{'contributor_denied':denied['status']=='unavailable','incomplete_rejected':incomplete['status']=='incomplete_decision','no_reply_zero_calls':pending.get('model_calls')==0,'private_history_denied':private['status']=='unavailable','replay_zero_calls':replay.get('model_calls')==0},
              'decision':published,'original_record_id':initial['record_id'],'new_record_id':resumed.get('answer',{}).get('record_id'),'semantic_review':'required_not_business_acceptance'}
        (output/'summary.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf8');return report
    finally:
        for app in roles.values():app.index.db.close()

class FollowFakeAdapter(TeamFakeAdapter):
    """Contract-only simulation, not a semantic evaluator."""
    def generate(self,messages):
        if '"matches"' in messages[0]['content']:
            self.calls.append(deepcopy_json(messages));context=json.loads(messages[1]['content'])
            text='\n'.join(p['text'] for p in context['new_source']['document']['paragraphs'])
            matches=[]
            for candidate in context['candidates']:
                unrelated_region='上海' in candidate['question'] and '北京' in text and '上海' not in text
                kind='none' if ('没有调整' in text or unrelated_region) else 'filled' if candidate['focus']['gap'] else 'changed'
                severity='none' if kind=='none' else 'supplement' if kind=='filled' else 'adjustment'
                matches.append({'subscription_id':candidate['subscription_id'],'kind':kind,'severity':severity,'before_after':'【离线契约模拟】核心差异摘要' if kind!='none' else '','reason':'【离线契约模拟】检查资料关联，不评业务质量。','citation_indices':[1] if kind!='none' else []})
            return Response(encoded({'matches':matches}))
        if 'follow_candidate' in messages[0]['content']:
            self.calls.append(deepcopy_json(messages));context=json.loads(messages[1]['content'])
            refs=[{'source_key':d['source_key'],'version_id':d['version_id'],'paragraph_id':p['id']} for d in context['documents'] for p in d['document']['paragraphs']]
            texts='\n'.join(p['text'] for d in context['documents'] for p in d['document']['paragraphs'])
            gap='尚缺邮箱' if '邮箱' in messages[-1]['content'] and 'contact@example.test' not in texts else ''
            follow={'scope':'retail-applications','terms':['上海','服饰'],'gap':gap}
            if 'follow_target' in context:follow['original_gap']={'target_gap':context['follow_target']['gap'],'status':'remaining' if gap else 'filled','citation_indices':list(range(1,len(refs)+1)) if not gap else []}
            return Response(encoded({'answer':'【离线模拟】仅验证订阅重答和当前引用。','citations':refs,'conflict_candidates':[],'follow_candidate':follow}))
        return super().generate(messages)

def deepcopy_json(value):return json.loads(json.dumps(value))

def run_subscription_experiment(output,adapter,kind):
    """Coordinator supplies the same batch-ledger guarded adapter as T20."""
    output=Path(output).resolve()
    if not output.is_relative_to((ROOT/'.coordination/runtime').resolve()):raise ValueError('ignored output required')
    output.mkdir(parents=True,exist_ok=False);roles=create_roles(output,adapter);steps=[]
    fixture=json.loads((ROOT/'evaluation/team/subscription-fixture.json').read_text(encoding='utf8'));case=fixture[kind]
    def count():return adapter.request_count if hasattr(adapter,'request_count') else len(adapter.calls)
    def call(role,action,data):
        before=count();result=roles[role].handle(action,data)
        steps.append({'role':role,'action':action,'input':data,'result':result,'adapter_count_before':before,'adapter_count_after':count()})
        (output/'steps.json').write_text(json.dumps(steps,ensure_ascii=False,indent=2),encoding='utf8')
        (output/'adapter-calls.json').write_text(json.dumps(adapter.calls,ensure_ascii=False,indent=2),encoding='utf8');return result
    def publish(pid,text,project='A'):
        return call('contributor','contribute',{'publication_id':pid,'title':case['new_title'],'text':text,'project':project,'confirmed':True})
    try:
        with SourceStore(output/'app.sqlite3') as sources:sources.publish_batch([source_item(case['initial_title'],case['initial_text'],'synthetic-observer','2026-11-30T00:00:00Z')])
        first=call('requester','follow_ask',{'question':case['question'],'project':'A'})
        if first['status']!='saved' or not first.get('subscription'):
            report={'status':'initial_unavailable','simulation':not adapter.info.is_real,'model_calls':count()}
        else:
            configured=call('requester','follow_set',{'record_id':first['record_id'],'mode':'gap' if kind=='gap' else 'continuous'})
            before=count();publish('unrelated-project',case['new_text'],'B');unrelated=count()==before
            before=count();publish('unrelated-region',case['new_text'].replace('上海','北京'));region=count()<=before+1 and not call('requester','follow_list',{}).get('results')
            before=count();publish('same-content',case['initial_text']+'\n ');same=count()==before
            published=publish('new-information',case['new_text']);before=count();publish('new-information',case['new_text']);replay=count()==before
            state=call('requester','follow_list',{});alerts=state.get('results',[])
            for alert in alerts:
                if alert['status']=='alert_ready':call('requester','follow_reanswer',{'result_id':alert['result_id']})
            state=call('requester','follow_list',{});results=state.get('results',[])
            saved=[r for r in results if r['status']=='new_answer_saved']
            # A semantic no-change check is useful for the persistent change subscription.
            if kind=='change':
                before=count();publish('paraphrase',fixture['no_change_text']);no_change=count()<=before+1 and len(call('requester','follow_list',{})['results'])==len(results)
            else:no_change=True
            sid=configured.get('subscription',first['subscription'])['subscription_id']
            call('requester','follow_cancel',{'subscription_id':sid});before=count();publish('after-cancel',case['new_text']+' 后续记录。');cancel=count()==before
            # Revoke the new source after saving; result details must disappear without a request.
            if published.get('receipt'):
                receipt=published['receipt']
                with SourceStore(output/'app.sqlite3') as sources:
                    source=sources.read_current(receipt['source_key'],current_read_scopes=['A'],now=now())
                    item={k:source[k] for k in ('document','trusted_source')};item.update(source_key=receipt['source_key'],read_scopes=[],ingested_at=now());sources.publish_batch([item])
            before=count();revoked=call('requester','follow_list',{});revoke=count()==before and not revoked.get('results')
            report={'status':'new_answer_saved' if saved else 'not_completed','simulation':not adapter.info.is_real,'model_calls':count(),
              'original_record_id':first['record_id'],'new_record_ids':[r['new_record_id'] for r in saved],
              'negative_checks':{'unrelated_project_zero_calls':unrelated,'unrelated_region_zero_calls':region,'same_content_zero_calls':same,'replay_zero_calls':replay,'no_substantive_change_no_result':no_change,'cancel_zero_calls':cancel,'revocation_hides_results_zero_calls':revoke},
              'semantic_review':'required_not_business_acceptance'}
        (output/'summary.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf8');return report
    finally:
        for app in roles.values():app.index.db.close()

def run_gap_experiment(output,adapter):return run_subscription_experiment(output,adapter,'gap')
def run_change_experiment(output,adapter):return run_subscription_experiment(output,adapter,'change')

class BrowserFakeAdapter(FollowFakeAdapter):
    def generate(self,messages):
        response=super().generate(messages)
        if 'follow_candidate' in messages[0]['content'] and '"matches"' not in messages[0]['content']:
            context=json.loads(messages[1]['content']);docs=context['documents']
            notices=[d for d in docs if d['document']['title'] in {'合成项目A暂停通知','合成项目A受理通知'}]
            decided=any(d['document']['kind']=='verification_decision' and instant(d['document']['effective_from'])<=instant(context['now']) for d in docs)
            if len(notices)==2 and not decided:
                value=json.loads(response.content);refs=value['citations'];indices=[]
                for d in notices:indices.append(next(i+1 for i,r in enumerate(refs) if r['source_key']==d['source_key'] and r['version_id']==d['version_id']))
                value['conflict_candidates']=[{'summary':'【离线模拟】两份同范围通知需要有权核验，不判断真实业务语义。','scope':'retail-applications','citation_indices':indices}]
                value['follow_candidate']['gap']='两份通知的当前适用关系尚待核验。'
                return Response(encoded(value))
        return response

def serve_browser_demo(output,role,port,scenario):
    from byte_app.web import LocalServer
    output=Path(output).resolve()
    if not output.is_relative_to((ROOT/'.coordination/runtime').resolve()):raise ValueError('ignored demo output required')
    output.mkdir(parents=True,exist_ok=True);adapter=BrowserFakeAdapter();app=WebApp(output,team_session=role,factory=lambda:adapter)
    with SourceStore(output/'app.sqlite3') as sources:
        empty=not sources.list_current(current_read_scopes=['A','B'],now=now()).get('sources')
    if empty:
        if scenario=='conflict':seed(output)
        else:
            fixture=json.loads((ROOT/'evaluation/team/subscription-fixture.json').read_text(encoding='utf8'))[scenario]
            with SourceStore(output/'app.sqlite3') as sources:sources.publish_batch([source_item(fixture['initial_title'],fixture['initial_text'],'synthetic-observer','2026-11-30T00:00:00Z')])
    server=LocalServer(('127.0.0.1',port),app)
    print(f'Offline contract demo: http://127.0.0.1:{port} role={role}; no real models or .env',flush=True)
    try:server.serve_forever()
    except KeyboardInterrupt:pass
    finally:server.server_close();app.index.db.close()

if __name__=='__main__':
    parser=argparse.ArgumentParser(description='Offline fake team flow; real adapter injected by coordinator only')
    parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--serve-demo',action='store_true');parser.add_argument('--role',choices=('requester','contributor','verifier_a','verifier_b'),default='requester')
    parser.add_argument('--port',type=int,default=8770);parser.add_argument('--scenario',choices=('gap','change','conflict'),default='gap');args=parser.parse_args()
    if args.serve_demo:
        serve_browser_demo(args.output,args.role,args.port,args.scenario);raise SystemExit(0)
    report=run_experiment(args.output,TeamFakeAdapter());print(json.dumps(report,ensure_ascii=False))
    raise SystemExit(0 if report['status']=='new_answer_saved' and all(report['negative_checks'].values()) else 1)
