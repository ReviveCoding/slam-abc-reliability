#!/usr/bin/env python3
from __future__ import annotations
import json,hashlib
from pathlib import Path
import numpy as np
import pandas as pd
ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/'results'/'v6_audits';OUT.mkdir(parents=True,exist_ok=True)
checks=[]
def check(name,cond,detail=None):checks.append({'check':name,'passed':bool(cond),'detail':detail})

def close(a,b,tol=1e-10):return np.isfinite(a) and np.isfinite(b) and abs(a-b)<=tol*max(1,abs(a),abs(b))
# C development
raw=pd.read_csv(ROOT/'results'/'v6_c_development'/'all_rows.csv');pair=pd.read_csv(ROOT/'results'/'v6_c_development'/'pair_metrics.csv');s=pd.read_csv(ROOT/'results'/'v6_c_development'/'summary.csv')
check('c_dev_rows',len(raw)==5184,len(raw));check('c_dev_pairs_48',pair['pair'].nunique()==48,pair['pair'].nunique())
for _,r in s.iterrows():
 g=pair[(pair.sequence==r.sequence)&(pair.method==r.method)]
 check(f'c_dev_gain_{r.method}',close(float(g.pair_gain.sum()/max(g.pair_base.sum(),1e-30)),float(r.loss_reduction_fraction)),float(r.loss_reduction_fraction))
 check(f'c_dev_harm_{r.method}',close(float((g.pair_gain<-1e-12).mean()),float(r.pair_harm_fraction)),float(r.pair_harm_fraction))
# C scale
raw=pd.read_csv(ROOT/'results'/'v6_c_scale'/'all_rows.csv');pair=pd.read_csv(ROOT/'results'/'v6_c_scale'/'pair_metrics.csv');s=pd.read_csv(ROOT/'results'/'v6_c_scale'/'summary.csv')
check('c_scale_records',set(s.sequence)=={'desk2','room','plant','fr1_teddy','fr2_xyz','fr2_desk'},sorted(s.sequence.unique()))
for _,r in s.iterrows():
 g=pair[(pair.sequence==r.sequence)&(pair.method==r.method)]
 check(f'c_scale_gain_{r.sequence}_{r.method}',close(float(g.pair_gain.sum()/max(g.pair_base.sum(),1e-30)),float(r.loss_reduction_fraction)),r.loss_reduction_fraction)
 check(f'c_scale_severe_{r.sequence}_{r.method}',close(float((g.pair_gain<-.001).mean()),float(r.pair_severe_fraction)),r.pair_severe_fraction)
# trajectory summary
tr=pd.read_csv(ROOT/'results'/'v6_c_trajectory'/'trajectory_summary_runs.csv');ts=pd.read_csv(ROOT/'results'/'v6_c_trajectory'/'trajectory_summary.csv')
check('trajectory_runs',len(tr)==180,len(tr));check('trajectory_methods',tr.method.nunique()==5,tr.method.nunique())
for _,r in ts.iterrows():
 g=tr[(tr.sequence==r.sequence)&(tr.method==r.method)]
 check(f'traj_t_{r.sequence}_{r.method}',close(float(g.translation_rmse_m.mean()),float(r.translation_rmse_m)),r.translation_rmse_m)
 check(f'traj_r_{r.sequence}_{r.method}',close(float(g.rotation_rmse_deg.mean()),float(r.rotation_rmse_deg)),r.rotation_rmse_deg)
# A
ar=pd.read_csv(ROOT/'results'/'v6_a'/'loro_results.csv');asum=pd.read_csv(ROOT/'results'/'v6_a'/'summary.csv')
check('a_loro_rows',len(ar)==36,len(ar));check('a_records',ar.heldout.nunique()==6,ar.heldout.nunique())
for _,r in asum.iterrows():
 g=ar[ar.rule==r.rule]
 check(f'a_mean_{r.rule}',close(float(g.gain_fraction.mean()),float(r.record_mean_gain)),r.record_mean_gain)
 check(f'a_worst_{r.rule}',close(float(g.gain_fraction.min()),float(r.worst_record_gain)),r.worst_record_gain)
# B labels and policy
D=pd.read_csv(ROOT/'results'/'v6_b'/'combined_labels.csv');BS=pd.read_csv(ROOT/'results'/'v6_b'/'summary.csv');WR=pd.read_csv(ROOT/'results'/'v6_b'/'whole_route_loro.csv');WS=pd.read_csv(ROOT/'results'/'v6_b'/'whole_route_summary.csv')
check('b_combined_rows',len(D)==132,len(D));check('b_positive',int((D.delta_qualified_seconds>.05).sum())==13,int((D.delta_qualified_seconds>.05).sum()));check('b_negative',int((D.delta_qualified_seconds<-.05).sum())==17,int((D.delta_qualified_seconds<-.05).sum()));check('b_failure_change',int((D.delta_failure_seconds.abs()>1e-9).sum())==7,int((D.delta_failure_seconds.abs()>1e-9).sum()))
for _,r in WS.iterrows():
 g=WR[WR.policy==r.policy]
 check(f'b_policy_mean_{r.policy}',close(float(g.delta_qualified_seconds.mean()),float(r.mean_U)),r.mean_U)
 check(f'b_policy_fail_{r.policy}',int((g.delta_failure_seconds>1e-9).sum())==int(r.failure_increase),r.failure_increase)
# Source hashes for new files
for rel in ['slam_reliability/c_v6.py','experiments/run_c_v6.py','experiments/run_c_v6_scale.py','experiments/run_a_v6_record_calibration.py','experiments/run_b_v6_random.py','experiments/analyze_b_v6.py','experiments/run_b_v6_policy_eval.py','experiments/run_c_v6_trajectory.py','tests/test_c_v6.py']:
 p=ROOT/rel;check(f'file_exists_{rel}',p.exists(),rel)
 if p.exists():checks.append({'check':f'sha256_{rel}','passed':True,'detail':hashlib.sha256(p.read_bytes()).hexdigest()})
R=pd.DataFrame(checks);R.to_csv(OUT/'audit_checks.csv',index=False)
summary={'checks':int((R.check.str.startswith('sha256_')==False).sum()),'passed':int(R[~R.check.str.startswith('sha256_')].passed.sum()),'failed':int((~R[~R.check.str.startswith('sha256_')].passed).sum()),'hashes':int(R.check.str.startswith('sha256_').sum())}
(OUT/'audit_summary.json').write_text(json.dumps(summary,indent=2)+'\n')
print(json.dumps(summary));
if summary['failed']:print(R[~R.passed].to_string(index=False));raise SystemExit(1)
