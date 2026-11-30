"""Scoped verification projections; never relaxes personal history ownership."""
from copy import deepcopy
import hashlib
import json
from uuid import uuid4
from byte_core.sources import encoded,instant

ACCOUNTS={
 'requester':{'principal':'team-requester','role':'requester','projects':['A','B'],'decision_scopes':[]},
 'contributor':{'principal':'team-contributor','role':'contributor','projects':['A','B'],'decision_scopes':[]},
 'verifier_a':{'principal':'team-verifier-A','role':'verifier','projects':['A'],'decision_scopes':['retail-applications']},
 'verifier_b':{'principal':'team-verifier-B','role':'verifier','projects':['B'],'decision_scopes':['retail-applications']}}

def session_config(config,session):
    if session not in ACCOUNTS:raise ValueError('unknown trusted session')
    result=deepcopy(config);policies={}
    for key,base in ACCOUNTS.items():
        grant={**deepcopy(base),'active':True,'valid_from':'2026-01-01T00:00:00Z','valid_to':None}
        override=config.get('team_authorizations',{}).get(key,{})
        if set(override)-{'active','projects','decision_scopes','valid_from','valid_to'}:raise ValueError('invalid local policy')
        grant.update(deepcopy(override));policies[grant['principal']]=grant
        if not isinstance(grant['projects'],list) or not set(grant['projects'])<={'A','B'}:raise ValueError('invalid projects')
        result['principals'][grant['principal']]={
          'confirmation':{'active':grant['active'],'read_scopes':grant['projects']+['common'],'confirmation_scopes':[], 'valid_from':grant['valid_from'],'valid_to':grant['valid_to'],'revision':'team-local-v1'},
          'publication':{'active':False,'projects':[],'namespaces':['synthetic-team'],'read_scopes':grant['projects']+['common'],'grantable_read_scopes':[], 'valid_from':grant['valid_from'],'valid_to':grant['valid_to'],'revision':'team-local-v1'}}
    result['operator']=ACCOUNTS[session]['principal']
    return result,policies

class TeamVerification:
    def __init__(self,app,policies):
        self.app,self.policies,self.db=app,policies,app.db
        self.db.executescript('''CREATE TABLE IF NOT EXISTS team_verifications(id TEXT PRIMARY KEY,payload TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS team_decisions(id TEXT PRIMARY KEY,task_id TEXT UNIQUE NOT NULL,payload TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS team_attempts(id TEXT PRIMARY KEY,payload TEXT NOT NULL);''')
    def policy(self,principal,now):
        p=self.policies.get(principal)
        return p if p and p['active'] and instant(p['valid_from'])<=instant(now) and (p['valid_to'] is None or instant(now)<instant(p['valid_to'])) else None
    def read(self,identifier,principal,now):
        row=self.db.execute('SELECT payload FROM team_verifications WHERE id=?',(identifier,)).fetchone()
        if not row:return None
        task=json.loads(row[0]);actor=self.policy(principal,now);owner=self.policy(task['owner'],now)
        if not actor or not owner or instant(task['created_at'])>instant(now):return None
        if principal!=task['owner'] and not(actor['role']=='verifier' and task['scope'] in actor['decision_scopes']):return None
        for grant in (actor,owner):
            scopes=grant['projects']+['common']
            if not set(task['required_scopes']).issubset(scopes):return None
            for ref in task['dependencies']:
                if self.app.qa.sources.read_paragraph(ref['source_key'],ref['version_id'],ref['paragraph_id'],current_read_scopes=scopes,now=now)['status']!='available':return None
        return task
    def start(self,record_id,index,auth,now):
        identity=self.app.identity(auth,now);principal=auth['principal_id']
        if not identity:return {'status':'unavailable'}
        record=self.app.qa.history.read_record(record_id,**identity);visible=self.app.qa.read_history(record_id,**identity)
        if record['status']!='available' or visible['status']!='available':return {'status':'unavailable'}
        candidates=visible.get('conflict_candidates',[])
        if type(index) is not int or not 0<=index<len(candidates):return {'status':'rejected'}
        candidate=candidates[index];refs=[visible['citations'][i-1] for i in candidate['citation_indices']]
        if candidate.get('status','unresolved')!='unresolved':return {'status':'rejected','model_calls':0}
        if not any(p['role']=='verifier' and visible['project'] in p['projects'] and candidate['scope'] in p['decision_scopes'] and self.policy(p['principal'],now) for p in self.policies.values()):return {'status':'scope_unassigned','model_calls':0}
        task={'task_id':uuid4().hex,'owner':principal,'record_id':record_id,'project':visible['project'],'question':visible['question'],
              'scope':candidate['scope'],'candidate':deepcopy(candidate),'evidence':refs,'dependencies':record['record']['dependencies'],
              'required_scopes':record['record']['required_scopes'],'created_at':now}
        self.db.execute('INSERT INTO team_verifications VALUES (?,?)',(task['task_id'],encoded(task)))
        return {'status':'pending_verification','task_id':task['task_id'],'model_calls':0}
    def tasks(self,auth,now):
        visible=[]
        for row in self.db.execute('SELECT id FROM team_verifications'):
            task=self.read(row[0],auth['principal_id'],now)
            if task:
                sources=[{'reference':ref,'source':self.app.qa.sources.read_paragraph(ref['source_key'],ref['version_id'],ref['paragraph_id'],current_read_scopes=self.policies[auth['principal_id']]['projects']+['common'],now=now)} for ref in task['evidence']]
                visible.append({'task_id':task['task_id'],'project':task['project'],'scope':task['scope'],'question':task['question'],'candidate':task['candidate'],'evidence':sources,'state':'pending_verification'})
        return {'status':'available','tasks':visible,'model_calls':0}
    def decide(self,data,auth,now):
        fields={'decision_id','task_id','scope','conclusion','reason','dispositions','effective_from','effective_to'}
        if not isinstance(data,dict) or set(data)!=fields:return {'status':'incomplete_decision','model_calls':0}
        principal=auth['principal_id'];task=self.read(data['task_id'],principal,now);grant=self.policy(principal,now)
        if not task or not grant or grant['role']!='verifier' or task['scope'] not in grant['decision_scopes']:return {'status':'unavailable','model_calls':0}
        if data['scope']!=task['scope'] or not all(isinstance(data[k],str) and data[k].strip() for k in ('decision_id','conclusion','reason')):return {'status':'incomplete_decision','model_calls':0}
        dispositions=data['dispositions']
        if not isinstance(dispositions,list) or len(dispositions)!=len(task['evidence']):return {'status':'incomplete_decision','model_calls':0}
        for i,item in enumerate(dispositions):
            if (not isinstance(item,dict) or set(item)!={'evidence_index','status','applicability'} or type(item['evidence_index']) is not int or item['evidence_index']!=i+1 or item['status'] not in {'current','limited','superseded'} or not isinstance(item['applicability'],str) or not item['applicability'].strip()):return {'status':'incomplete_decision','model_calls':0}
        try:
            start=instant(data['effective_from']);end=instant(data['effective_to']) if data['effective_to'] is not None else None
            if end is not None and end<=start:raise ValueError()
        except Exception:return {'status':'incomplete_decision','model_calls':0}
        binding={'decision':deepcopy(data),'principal':principal}
        old=self.db.execute('SELECT payload FROM team_decisions WHERE id=? OR task_id=?',(data['decision_id'],task['task_id'])).fetchall()
        if old:
            matches=[json.loads(row[0]) for row in old]
            # Do not expose even a collision until every matched record is readable.
            for saved in matches:
                if instant(saved['recorded_at'])>instant(now) or not self.read(saved['task_id'],principal,now):return {'status':'unavailable','model_calls':0}
                if saved.get('receipt'):
                    source=self.app.qa.sources.read_current(saved['receipt']['source_key'],current_read_scopes=grant['projects']+['common'],now=now)
                    if source['status']!='available' or source['version_id']!=saved['receipt']['version_id']:return {'status':'unavailable','model_calls':0}
            if len(matches)!=1 or matches[0]['binding']!=binding:return {'status':'conflict','model_calls':0}
            saved=matches[0]
            return {'status':saved['status'],'decision_id':data['decision_id'],'model_calls':0}
        body=encoded({'type':'authorized_project_verification_decision','project':task['project'],'scope':task['scope'],**binding,'evidence':task['evidence'],'not_business_completion':True})
        identifier=data['decision_id'];document={'id':identifier,'title':'项目核验负责人决定','project':task['project'],'kind':'verification_decision','published_at':now,'effective_from':data['effective_from'],'logical_source_id':identifier,'paragraphs':[{'id':identifier+'#decision','text':body}],'content_sha256':hashlib.sha256(body.encode()).hexdigest()}
        item={'source_key':{'namespace':'synthetic-team-decision','upstream_source_id':identifier},'document':document,'read_scopes':[task['project']], 'ingested_at':now,
              'trusted_source':{'issuer_authenticated':True,'publication_class':'authorized_project_decision','publisher_id':principal,'authorized_scope':[task['project']],'provenance':'trusted independent local verifier session','confirmation_status':'scoped_verification_decision'}}
        saved={'binding':binding,'task_id':task['task_id'],'recorded_at':now,'status':'publication_incomplete','receipt':None}
        self.db.execute('INSERT INTO team_decisions VALUES (?,?,?)',(identifier,task['task_id'],encoded(saved)))
        receipt=self.app.qa.sources.publish_new_once(item,'team-decision:'+identifier,hashlib.sha256(encoded(binding).encode()).hexdigest())
        if receipt['status']=='published':
            saved['receipt']=receipt
            if self.read(task['task_id'],principal,now):saved['status']='decision_published'
        self.db.execute('UPDATE team_decisions SET payload=? WHERE id=?',(encoded(saved),identifier))
        return {'status':saved['status'],'decision_id':identifier,'receipt':receipt if saved['receipt'] else None,'applicability':'future' if start>instant(now) else 'expired' if end and instant(now)>=end else 'current','model_calls':0}
    def ready_decision(self,task,principal,now):
        row=self.db.execute('SELECT payload FROM team_decisions WHERE task_id=?',(task['task_id'],)).fetchone()
        if not row:return None
        saved=json.loads(row[0]);data=saved['binding']['decision'];grant=self.policy(saved['binding']['principal'],now)
        if saved['status']!='decision_published' or not grant or grant['role']!='verifier' or task['scope'] not in grant['decision_scopes'] or task['project'] not in grant['projects'] or instant(saved['recorded_at'])>instant(now):return None
        if instant(data['effective_from'])>instant(now) or (data['effective_to'] and instant(now)>=instant(data['effective_to'])):return None
        receipt=saved['receipt'];source=self.app.qa.sources.read_current(receipt['source_key'],current_read_scopes=self.policies[principal]['projects']+['common'],now=now)
        return saved if source['status']=='available' and source['version_id']==receipt['version_id'] else None
    def resume(self,task_id,attempt_id,auth,now):
        principal=auth['principal_id'];task=self.read(task_id,principal,now)
        if not task or task['owner']!=principal:return {'status':'unavailable','model_calls':0}
        decision=self.ready_decision(task,principal,now)
        if not decision:return {'status':'not_ready','model_calls':0}
        identity=self.app.identity(auth,now);record=self.app.qa.history.read_record(task['record_id'],**identity);visible=self.app.qa.read_history(task['record_id'],**identity)
        if record['status']!='available' or visible['status']!='available':return {'status':'unavailable','model_calls':0}
        if not isinstance(attempt_id,str) or not attempt_id.strip():return {'status':'rejected','model_calls':0}
        row=self.db.execute('SELECT payload FROM team_attempts WHERE id=?',(attempt_id,)).fetchone()
        if row:
            old=json.loads(row[0])
            if old['task_id']!=task_id or old['owner']!=principal or instant(old['created_at'])>instant(now):return {'status':'unavailable','model_calls':0}
            result={'status':old['status'],'attempt_id':attempt_id,'model_calls':0,'original_model_calls':old['model_calls']}
            if old['status']=='new_answer_saved':
                answer=self.app.qa.read_history(old['new_record_id'],**identity)
                if answer['status']!='available':return {'status':'unavailable','model_calls':0}
                result.update(answer=answer,original_record_id=task['record_id'],decision_source=decision['receipt'])
            return result
        state={'task_id':task_id,'owner':principal,'created_at':now,'status':'result_unknown','model_calls':'unknown'}
        self.db.execute('INSERT INTO team_attempts VALUES (?,?)',(attempt_id,encoded(state)))
        options={k:visible[k] for k in ('answer_mode','conversation_record_ids') if k in visible}
        answer=self.app.qa.ask(record['record']['question'],visible['project'],record['record']['session_id'],parent_record_ids=[task['record_id']],**options,**identity)
        state.update(status='incomplete',model_calls=answer['model_calls'],new_record_id=answer.get('record_id'))
        receipt=decision['receipt']
        if answer['status']=='saved' and self.read(task_id,principal,now) and self.ready_decision(task,principal,now) and any(r['source_key']==receipt['source_key'] and r['version_id']==receipt['version_id'] for r in answer['citations']):
            unresolved=False
            for candidate in answer.get('conflict_candidates',[]):
                resolution_refs=[answer['citations'][i-1] for i in candidate.get('resolution_citation_indices',[])]
                if (candidate.get('status','unresolved')!='resolved_historical'
                    or candidate['scope']!=task['scope']
                    or not any(r['source_key']==receipt['source_key'] and r['version_id']==receipt['version_id'] for r in resolution_refs)):
                    unresolved=True
            state['status']='conflict_unresolved' if unresolved else 'new_answer_saved'
        self.db.execute('UPDATE team_attempts SET payload=? WHERE id=?',(encoded(state),attempt_id))
        result=self.resume(task_id,attempt_id,auth,now);result['model_calls']=answer['model_calls'];return result
    def handle(self,action,data,auth,now):
        fields={'verify_ask':{'question','project'},'verify_start':{'record_id','candidate_index'},'verify_tasks':set(),'verify_decide':{'decision'},'verify_resume':{'task_id','attempt_id'}}
        if action not in fields or not isinstance(data,dict) or set(data)!=fields[action]:return {'status':'rejected','model_calls':0}
        if not self.policy(auth['principal_id'],now):return {'status':'unavailable','model_calls':0}
        if action=='verify_ask':
            identity=self.app.identity(auth,now)
            if not identity:return {'status':'unavailable','model_calls':0}
            return self.app.qa.ask(data['question'],data['project'],uuid4().hex,answer_mode='verification',**identity)
        if action=='verify_start':return self.start(data['record_id'],data['candidate_index'],auth,now)
        if action=='verify_tasks':return self.tasks(auth,now)
        if action=='verify_decide':return self.decide(data['decision'],auth,now)
        return self.resume(data['task_id'],data['attempt_id'],auth,now)
