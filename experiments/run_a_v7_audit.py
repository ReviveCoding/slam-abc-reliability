#!/usr/bin/env python3
"""A v7 record-level audit of fixed dual-mode and pre-gate candidates."""
from __future__ import annotations
import json
from pathlib import Path
import numpy as np
import pandas as pd
ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/'results'/'v7_a';OUT.mkdir(parents=True,exist_ok=True)

def main():
 p=pd.read_csv(ROOT/'results/v7_trajectory/pair_summary.csv');t=pd.read_csv(ROOT/'results/v7_trajectory/trajectory_summary.csv');base=t[t.method=='no_correction'].set_index('sequence')
 rows=[]
 for r in p.itertuples():
  if r.method=='no_correction':continue
  tr=t[(t.sequence==r.sequence)&(t.method==r.method)]
  if tr.empty:continue
  tr=tr.iloc[0];b=base.loc[r.sequence]
  rows.append({'sequence':r.sequence,'method':r.method,'pair_gain':r.loss_reduction_fraction,'pair_harm':r.pair_harm,'pair_severe':r.pair_severe,'translation_drift_reduction':1-tr.translation_rmse_m/b.translation_rmse_m,'rotation_drift_reduction':1-tr.rotation_rmse_deg/b.rotation_rmse_deg,'full_fraction':r.full_fraction})
 # Add strongest cheap pre-gate from fixed retrospective grid.
 pg=pd.read_csv(ROOT/'results/v7_pregate/policy_results.csv');q=pg[(pg.model=='logistic')&(np.isclose(pg.threshold,.3))&(pg.sentinel==5)]
 for r in q.itertuples():
  rows.append({'sequence':r.sequence,'method':'pregate_logistic_t03_s5','pair_gain':r.pair_gain,'pair_harm':r.pair_harm,'pair_severe':r.pair_severe,'translation_drift_reduction':r.translation_drift_reduction,'rotation_drift_reduction':r.rotation_drift_reduction,'full_fraction':r.full_fraction})
 D=pd.DataFrame(rows);D.to_csv(OUT/'record_method_metrics.csv',index=False);methods=sorted(D.method.unique());res=[]
 for held in sorted(D.sequence.unique()):
  train=D[D.sequence!=held]
  test=D[D.sequence==held].set_index('method')
  stats=train.groupby('method').agg(mean_pair=('pair_gain','mean'),worst_pair=('pair_gain','min'),mean_harm=('pair_harm','mean'),mean_tr=('translation_drift_reduction','mean'),mean_rr=('rotation_drift_reduction','mean')).reset_index()
  rules={
   'mean':stats.sort_values(['mean_pair','worst_pair'],ascending=False).iloc[0].method,
   'worst':stats.sort_values(['worst_pair','mean_pair'],ascending=False).iloc[0].method,
   'reliability':stats.assign(score=stats.mean_pair+.25*stats.mean_tr+.25*stats.mean_rr-.5*stats.mean_harm).sort_values(['score','worst_pair'],ascending=False).iloc[0].method,
   'fixed_half':'half',
   'fixed_balanced':'dual_balanced',
   'fixed_gain':'dual_gain',
  }
  for rule,m in rules.items():
   r=test.loc[m];res.append({'heldout':held,'rule':rule,'selected':m,**r.to_dict()})
 R=pd.DataFrame(res);R.to_csv(OUT/'record_selector_results.csv',index=False);S=R.groupby('rule').agg(records=('heldout','count'),mean_pair=('pair_gain','mean'),median_pair=('pair_gain','median'),worst_pair=('pair_gain','min'),mean_harm=('pair_harm','mean'),severe=('pair_severe','mean'),mean_tr=('translation_drift_reduction','mean'),mean_rr=('rotation_drift_reduction','mean')).reset_index();S.to_csv(OUT/'selector_summary.csv',index=False);(OUT/'completion.json').write_text(json.dumps({'records':sorted(D.sequence.unique()),'methods':methods,'rules':list(R.rule.unique())},indent=2)+'\n');print(S.sort_values(['worst_pair','mean_pair'],ascending=False).to_string(index=False))
if __name__=='__main__':main()
