#!/usr/bin/env python3
"""Independent v9 contract and aggregate audit."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
import sys

import numpy as np
import pandas as pd

ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from slam_reliability.c_v9 import assert_frozen_profiles, EXPECTED_HASHES, PROFILES


def load(path, default=None):
    p=ROOT/path
    return json.loads(p.read_text()) if p.exists() else default


def main():
    out=ROOT/'results/v9_audits';out.mkdir(parents=True,exist_ok=True)
    checks=[]
    def check(name,ok,detail=''):
        checks.append({'check':name,'passed':bool(ok),'detail':str(detail)})

    try:
        assert_frozen_profiles();check('frozen_profile_hashes',True)
    except Exception as e:check('frozen_profile_hashes',False,e)
    check('profile_hash_exact', {k:v.sha256() for k,v in PROFILES.items()}==EXPECTED_HASHES)
    protocol=load(Path('protocol_v9.json'),{})
    check('protocol_project',protocol.get('project')=='SLAM_A_B_C_v9')
    check('protocol_no_substitution',bool(protocol.get('no_substitution_contract')))
    receipt=load(Path('results/v9_protocol/frozen_policy_receipt.json'),{})
    check('freeze_receipt_exists',bool(receipt))
    if receipt:
        got=hashlib.sha256((ROOT/'protocol_v9.json').read_bytes()).hexdigest()
        check('protocol_hash_matches',got==receipt.get('protocol_sha256'),got)

    acquisition=load(Path('results/v9_data/acquisition.json'),{})
    check('acquisition_receipt_exists',bool(acquisition))
    recs=acquisition.get('records',[]) if acquisition else []
    check('acquisition_candidates_attempted',len(recs)>=10,len(recs))
    check('blind_not_fabricated',not acquisition.get('blind_test_ready',False))
    check('zero_eligible_recordings_recorded',int(acquisition.get('available_eligible_recordings',-1))==0)
    check('network_failures_preserved',all(any(not a.get('success',False) for a in r.get('attempts',[])) for r in recs),len(recs))
    check('no_development_relabel',all(not r.get('development_name_collision',False) for r in recs))

    reg=load(Path('results/v9_protocol/development_regression/summary.json'),{})
    check('development_regression_exists',bool(reg))
    check('development_regression_pass',reg.get('status')=='pass')
    check('development_max_abs_diff',float(reg.get('max_abs_difference_from_v8',1))<=1e-12,reg.get('max_abs_difference_from_v8'))
    check('development_not_blind',reg.get('blind_test') is False)

    preg=load(Path('results/v9_pregate/summary.json'),{})
    check('pregate_summary_exists',bool(preg))
    check('pregate_forbidden_features_absent',preg.get('forbidden_features_absent') is True)
    outer_path=ROOT/'results/v9_pregate/outer_record_results.csv'
    check('pregate_outer_results_exists',outer_path.exists())
    if outer_path.exists() and preg:
        d=pd.read_csv(outer_path);s=preg['summary']
        mapping={
            'compute_reduction':'compute_reduction','important_full_recall':'important_full_recall',
            'regret_capture':'regret_capture','pair_retention':'pair_retention',
            'translation_retention':'translation_retention','rotation_retention':'rotation_retention',
        }
        for key,col in mapping.items():
            val=float(d[col].mean());check(f'pregate_reaggregate_{key}',abs(val-float(s[key]))<=1e-12,f'{val} vs {s[key]}')
        check('pregate_records_six',d.sequence.nunique()==6,d.sequence.nunique())
        check('pregate_severe_zero',float(d.pair_severe.max())<=1e-12,d.pair_severe.max())
    check('pregate_no_go_preserved',preg.get('status')=='no-go')
    pc=preg.get('checks',{})
    check('pregate_compute_gate_failed',pc.get('full_computation_reduction') is False)
    check('pregate_important_recall_failed',pc.get('important_full_recall') is False)
    check('pregate_performance_retention_passed',all(pc.get(k) is True for k in ['pair_gain_retention','translation_gain_retention','rotation_gain_retention']))

    blind=load(Path('results/v9_blind/completion.json'),{})
    check('blind_completion_exists',bool(blind))
    check('blind_no_go_without_manifest',blind.get('status')=='no-go' and blind.get('blind_test') is False)

    native=load(Path('results/v9_native/readiness.json'),{})
    check('native_readiness_exists',bool(native))
    check('local_ba_accuracy_no_go',native.get('accuracy_integration',{}).get('local_ba_accuracy_go') is False)
    check('realtime_no_go',native.get('deployment',{}).get('realtime_go') is False)
    actions=native.get('native_actions',{})
    check('native_experiments_not_fabricated',all(v is False for v in actions.values()))

    models=load(Path('results/v9_models/MODEL_MANIFEST.json'),{})
    check('model_manifest_five',len(models.get('models',[]))==5,len(models.get('models',[])))
    check('model_zero_intercepts',all(x.get('functional_intercept_zero') for x in models.get('models',[])))
    for x in models.get('models',[]):
        p=ROOT/'results/v9_models'/f"frozen_functional_seed_{x['seed']}.npz"
        check(f"model_hash_{x['seed']}",p.exists() and hashlib.sha256(p.read_bytes()).hexdigest()==x['sha256'])

    v7=load(Path('results/v7_audits/audit_summary.json'),{})
    v8=load(Path('results/v8_audits/audit_summary.json'),{})
    teacher=load(Path('results/v8_teacher_audit/summary.json'),{})
    check('v7_audit_preserved',v7.get('failed',1)==0 and v7.get('passed',0)==40,v7)
    check('v8_audit_preserved',v8.get('failed',1)==0 and v8.get('passed',0)==43,v8)
    check('teacher_audit_preserved',teacher.get('mismatches',1)==0 and teacher.get('replayed_windows',0)==1197,teacher)

    df=pd.DataFrame(checks);df.to_csv(out/'audit_checks.csv',index=False)
    failed=df[~df.passed]
    summary={'passed':int(df.passed.sum()),'failed':int((~df.passed).sum()),'checks':int(len(df)),'status':'pass' if failed.empty else 'fail','failed_checks':failed.to_dict('records')}
    (out/'audit_summary.json').write_text(json.dumps(summary,indent=2)+'\n')
    print(json.dumps(summary,indent=2))
    if not failed.empty:raise SystemExit(1)

if __name__=='__main__':main()
