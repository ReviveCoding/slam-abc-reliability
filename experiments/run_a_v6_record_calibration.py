#!/usr/bin/env python3
"""A v6 record-level candidate-specific calibration diagnostics.

The experiment is retrospective.  It evaluates whether simple recording-level
random-effect / worst-record rules can select among existing C endpoints more
reliably than a fixed hysteresis-half candidate.
"""
from __future__ import annotations
import json
from pathlib import Path
import numpy as np
import pandas as pd
from scipy.stats import t

ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/'results'/'v6_a';OUT.mkdir(parents=True,exist_ok=True)
CANDIDATES=['fixed_mask_a0.5','fixed_mask_a1','hyst_i3_o4_a0.5','primary_ransac_a1',
 'legacy_contrast_ransac','legacy_robust_ransac','post_c1_j0_fb1','extra_ransac_144',
 'replay_k16_g0.05','scale_hard_30_40_a05']

def v5_pair_table():
 d=pd.read_csv(ROOT/'results'/'v5_c'/'evaluation_rows_all.csv')
 base=d[d.method=='no_correction'][['sequence','pair','label_seed','sampler_seed','pose_loss']].rename(columns={'pose_loss':'base_loss'})
 q=d[d.method.isin(CANDIDATES)].merge(base,on=['sequence','pair','label_seed','sampler_seed'],how='inner')
 q=q[q.reference_valid.astype(bool)].copy();q['loss']=q.pose_loss.fillna(1.);q['base_loss']=q.base_loss.fillna(1.);q['gain']=q.base_loss-q.loss
 p=q.groupby(['sequence','pair','method'],as_index=False).agg(pair_loss=('loss','mean'),pair_base=('base_loss','mean'),pair_gain=('gain','mean'),seconds=('seconds','mean'))
 return p

def v6_pair_table():
 p=pd.read_csv(ROOT/'results'/'v6_c_scale'/'pair_metrics.csv')
 p=p[p.method=='scale_hard_30_40_a05'].copy()
 return p.rename(columns={'pair_loss':'pair_loss','pair_base':'pair_base','pair_gain':'pair_gain','pair_seconds':'seconds'})[['sequence','pair','method','pair_loss','pair_base','pair_gain','seconds']]

def record_stats(p):
 p=p.copy();p['harm']=p.pair_gain<-1e-12;p['severe']=p.pair_gain<-.001
 out=[]
 for (seq,m),g in p.groupby(['sequence','method']):
  out.append({'sequence':seq,'method':m,'pairs':len(g),'gain_fraction':g.pair_gain.sum()/max(g.pair_base.sum(),1e-30),
   'pair_harm':g.harm.mean(),'pair_severe':g.severe.mean(),'mean_seconds':g.seconds.mean(),'mean_pair_gain':g.pair_gain.mean()})
 return pd.DataFrame(out)

def choose(train,rule):
 g=train.groupby('method')
 stats=g.gain_fraction.agg(['mean','std','min','count']).fillna(0.)
 stats['mean_harm']=g.pair_harm.mean();stats['max_harm']=g.pair_harm.max();stats['max_severe']=g.pair_severe.max();stats['mean_time']=g.mean_seconds.mean()
 n=stats['count'].clip(lower=1);df=(n-1).clip(lower=1)
 crit=np.array([t.ppf(.9,int(x)) if x>1 else 10. for x in df])
 stats['re_lcb']=stats['mean']-crit*stats['std']/np.sqrt(n)
 if rule=='mean': score=stats['mean'];eligible=stats.index
 elif rule=='worst': score=stats['min'];eligible=stats.index
 elif rule=='random_effect_lcb': score=stats['re_lcb'];eligible=stats.index
 elif rule=='harm_constrained':
  eligible=stats[(stats.max_harm<=.25)&(stats.max_severe<=.005)].index;score=stats['mean']
 elif rule=='reliability_utility': score=stats['mean']-.5*stats['mean_harm']-.1*stats['mean_time']/max(stats.mean_time.median(),1e-9);eligible=stats.index
 else:raise ValueError(rule)
 if len(eligible)==0:return 'no_correction',stats
 best=score.loc[eligible].idxmax()
 if rule in ('worst','random_effect_lcb') and float(score.loc[best])<=0:return 'no_correction',stats
 return best,stats

def main():
 p=pd.concat([v5_pair_table(),v6_pair_table()],ignore_index=True)
 p=p.drop_duplicates(['sequence','pair','method'],keep='last')
 rec=record_stats(p);rec.to_csv(OUT/'candidate_record_stats.csv',index=False)
 records=sorted(rec.sequence.unique());rules=['mean','worst','random_effect_lcb','harm_constrained','reliability_utility']
 rows=[];details=[]
 for held in records:
  tr=rec[rec.sequence!=held];te=rec[rec.sequence==held].set_index('method')
  for rule in rules:
   method,st=choose(tr,rule)
   if method=='no_correction' or method not in te.index:
    actual={'gain_fraction':0.,'pair_harm':0.,'pair_severe':0.,'mean_seconds':0.}
   else:actual=te.loc[method].to_dict()
   rows.append({'heldout':held,'rule':rule,'selected':method,'gain_fraction':actual['gain_fraction'],'pair_harm':actual['pair_harm'],'pair_severe':actual['pair_severe'],'mean_seconds':actual['mean_seconds']})
   for m,r in st.reset_index().iterrows():
    z=r.to_dict();z.update({'heldout':held,'rule':rule,'selected':method});details.append(z)
  # fixed candidate comparator
  r=te.loc['hyst_i3_o4_a0.5'];rows.append({'heldout':held,'rule':'fixed_hyst_half','selected':'hyst_i3_o4_a0.5','gain_fraction':r.gain_fraction,'pair_harm':r.pair_harm,'pair_severe':r.pair_severe,'mean_seconds':r.mean_seconds})
 result=pd.DataFrame(rows);result.to_csv(OUT/'loro_results.csv',index=False);pd.DataFrame(details).to_csv(OUT/'selection_diagnostics.csv',index=False)
 summary=result.groupby('rule').agg(record_mean_gain=('gain_fraction','mean'),record_median_gain=('gain_fraction','median'),worst_record_gain=('gain_fraction','min'),record_mean_harm=('pair_harm','mean'),worst_record_harm=('pair_harm','max'),record_mean_severe=('pair_severe','mean'),records=('heldout','count')).reset_index()
 summary.to_csv(OUT/'summary.csv',index=False)
 (OUT/'completion.json').write_text(json.dumps({'records':records,'candidates':CANDIDATES,'retrospective':True},indent=2)+'\n')
 print(summary.sort_values('record_mean_gain',ascending=False).to_string(index=False))
 print(result.to_string(index=False))
if __name__=='__main__':main()
