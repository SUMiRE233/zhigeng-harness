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

if __name__=='__main__':
    parser=argparse.ArgumentParser(description='Offline fake team flow; real adapter injected by coordinator only')
    parser.add_argument('--output',type=Path,required=True);args=parser.parse_args()
    report=run_experiment(args.output,TeamFakeAdapter());print(json.dumps(report,ensure_ascii=False))
    raise SystemExit(0 if report['status']=='new_answer_saved' and all(report['negative_checks'].values()) else 1)
