"""Offline metadata plan only: never constructs an adapter or executes a run."""
import json
from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'src'))
from byte_eval.runner import Inputs

def plan():
    inputs=Inputs(ROOT)
    cases=[{'id':c['id'],'turns':len(c['turns'])} for c in inputs.cases.values()]
    groups=['B0','B1','H'];repeats=3
    return {'status':'not_run','groups':groups,'repeats':repeats,'business_cases':cases,
            'business_sequences':len(cases)*len(groups)*repeats,
            'generation_requests_if_one_per_turn':sum(c['turns'] for c in cases)*len(groups)*repeats,
            'core_workflows':[{'id':c['id'],'status':'blocked','extra_model_requests':'unknown'} for c in inputs.suite['workflow_checks'] if c['id'].startswith('C')],
            'request_upper_bound':'unknown: workflow branches and H adapter not implemented',
            'group_status':{'B0':'not_run_existing_runner','B1':'not_run_existing_runner','H':'blocked_full_H_workflow_adapter_missing'},
            'missing':['automatic_relation_discovery_C01_C04','responsible_person_authorization_and_completeness_C02_C03','complete_branch_replay_C05','full_three_repeat_business_judgments'],
            'network_requests':0,'approval_note':'metadata plan only; full evaluation and Stage deferred; no expected answers in business inputs'}

if __name__=='__main__':print(json.dumps(plan(),ensure_ascii=False,indent=2))
