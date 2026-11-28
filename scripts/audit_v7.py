#!/usr/bin/env python3
from __future__ import annotations
import hashlib,json,sys
from pathlib import Path
import numpy as np
import pandas as pd
ROOT=Path(__file__).resolve().parents[1]
checks=[]
def check(name,cond,detail=''):
 checks.append({'name':name,'passed':bool(cond),'detail':str(detail)})
 if not cond: print('FAIL',name,detail)

# Pair cache
pc=json.loads((ROOT/'results/v7_pair_cache/completion.json').read_text());check('pair_cache_records',len(pc['records'])==6,pc);check('pair_cache_methods',pc['methods']==['baseline','half','full'])
for tag in pc['records']:
 a=np.load(ROOT/f'results/v7_pair_cache/{tag}.npz');n=len(a['pair_ids']);check(f'{tag}_pose_shapes',a['baseline'].shape==(3,2,n,4,4) and a['half'].shape==a['baseline'].shape and a['full'].shape==a['baseline'].shape);check(f'{tag}_refs',a['references'].shape==(n,4,4))
# Trajectory
tr=json.loads((ROOT/'results/v7_trajectory/completion.json').read_text());check('trajectory_groups',tr['trajectory_run_groups']==tr['expected_run_groups']==216,tr);check('trajectory_duplicates',tr['duplicate_frame_rows']==0);check('trajectory_sequences',tr['sequence_count']==6)
F=pd.read_csv(ROOT/'results/v7_trajectory/trajectory_frames.csv');check('trajectory_frame_unique',not F.duplicated().any(),F.duplicated().sum());check('trajectory_frame_all_sequences',F.sequence.nunique()==6,F.sequence.unique())
R=pd.read_csv(ROOT/'results/v7_trajectory/trajectory_summary_runs.csv');check('trajectory_run_rows',len(R)==216,len(R));check('trajectory_run_unique',not R.duplicated(['sequence','label_seed','sampler_seed','method']).any())
# Teacher
te=json.loads((ROOT/'results/v7_teacher/completion.json').read_text());check('teacher_canonical',te['canonical_seed']==11 and te['canonical_sampler']==101,te);D=pd.read_csv(ROOT/'results/v7_teacher/all_teacher.csv');check('teacher_horizons',set(D.horizon)=={3,5,10},set(D.horizon));check('teacher_mode_lengths',(D.teacher_modes.str.len()==D.horizon).all());check('teacher_modes_valid',set(''.join(D.teacher_modes.unique()))<={'H','F'})
# Pregate
pg=json.loads((ROOT/'results/v7_pregate/completion.json').read_text());check('pregate_no_future',all('remaining_episode' not in x and 'reference' not in x and 'groundtruth' not in x for x in pg['features']),pg['features']);P=pd.read_csv(ROOT/'results/v7_pregate/policy_results.csv');check('pregate_records',P.sequence.nunique()==6);check('pregate_finite',np.isfinite(P[['pair_gain','translation_drift_reduction','rotation_drift_reduction']]).all().all())
# B
bc=json.loads((ROOT/'results/v7_b/completion.json').read_text());check('b_future_removed',bc['removed_future_feature']=='x_remaining_episode_fraction');check('b_feature_absent','x_remaining_episode_fraction' not in bc['features']);B=pd.read_csv(ROOT/'results/v7_b/whole_route_loro.csv');check('b_records',B.heldout.nunique()==6);check('b_no_failure_increase',(B.delta_failure_seconds<=1e-12).all())
# Mode scheduler
M=pd.read_csv(ROOT/'results/v7_mode_scheduler/run_results.csv');check('mode_scheduler_runs',len(M)==144,len(M));check('mode_scheduler_records',M.heldout.nunique()==6);check('mode_scheduler_finite',np.isfinite(M[['pair_gain','translation_drift_reduction','rotation_drift_reduction']]).all().all())
# A audit
A=pd.read_csv(ROOT/'results/v7_a/record_selector_results.csv');check('a_records',A.heldout.nunique()==6);check('a_rules',set(A.rule)=={'mean','worst','reliability','fixed_half','fixed_balanced','fixed_gain'},set(A.rule))
# Protocol + external attempt
proto=json.loads((ROOT/'protocol_v7.json').read_text());check('protocol_not_blind',proto['scope']['blind_test'] is False);ext=json.loads((ROOT/'results/v7_audits/external_data_attempt.json').read_text());check('external_block_recorded',ext['result']=='blocked')
# Hash new sources
sources=['slam_reliability/c_v7.py','experiments/run_v7_pair_cache.py','experiments/run_v7_trajectory.py','experiments/run_v7_teacher.py','experiments/run_v7_pregate.py','experiments/run_b_v7_policy_eval.py','experiments/run_b_v7_mode_scheduler.py','experiments/run_a_v7_audit.py','tests/test_c_v7.py','tests/test_v7_artifacts.py','protocol_v7.json']
hashes={p:hashlib.sha256((ROOT/p).read_bytes()).hexdigest() for p in sources};(ROOT/'results/v7_audits/source_hashes.json').write_text(json.dumps(hashes,indent=2)+'\n');check('source_hash_count',len(hashes)==len(sources))
out=pd.DataFrame(checks);out.to_csv(ROOT/'results/v7_audits/audit_checks.csv',index=False);summary={'checks':len(out),'passed':int(out.passed.sum()),'failed':int((~out.passed).sum()),'hashes':len(hashes)};(ROOT/'results/v7_audits/audit_summary.json').write_text(json.dumps(summary,indent=2)+'\n');print(json.dumps(summary));sys.exit(1 if summary['failed'] else 0)
