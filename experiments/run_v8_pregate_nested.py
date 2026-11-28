#!/usr/bin/env python3
"""Efficient nested record-LORO v8 pre-gate evaluation.

Outer recordings are never used to select model/threshold/sentinel. Inner OOF
predictions select low-compute candidates under pairwise constraints; only the
best pairwise candidates receive the more expensive trajectory evaluation.
"""
from __future__ import annotations
import argparse,json,sys
from dataclasses import dataclass
from pathlib import Path
import numpy as np
import pandas as pd
from sklearn.impute import SimpleImputer
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.linear_model import LogisticRegression
from sklearn.ensemble import HistGradientBoostingClassifier
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from slam_reliability.c_v7 import pose_loss,valid_pose
from experiments.run_v7_trajectory import compose

RECORDS=['desk2','room','plant','fr1_teddy','fr2_xyz','fr2_desk']
STATIC=['baseline_inliers','half_inliers','half_baseline_jaccard','half_retained','half_added','half_removed','half_p95_residual','baseline_reprojection_rmse','matches','depth_mean','depth_cv','image_spread','correction_mean_px','correction_max_px','b2h_translation_m','b2h_rotation_deg']
TREND=['baseline_inliers','half_inliers','half_baseline_jaccard','baseline_reprojection_rmse','correction_mean_px','correction_max_px','b2h_translation_m','b2h_rotation_deg','depth_cv','image_spread']
THRESHOLDS=np.round(np.arange(.1,.901,.1),2)
SENTINELS=[0,5,10,20]

@dataclass(frozen=True)
class Spec: name:str; kind:str; parameter:float
SPECS=[Spec('logistic_c005','logistic',.05),Spec('logistic_c020','logistic',.2),Spec('logistic_c100','logistic',1.)]


def engineer(d):
 out=[]
 for _,g in d.groupby('sequence',sort=False):
  g=g.sort_values('pair_position').copy();g['log_pair_position']=np.log1p(g.pair_position.astype(float))
  for col in TREND:
   lag=g[col].shift(1);prior=g[col].shift(1).rolling(3,min_periods=1).mean()
   g[f'{col}_lag1']=lag;g[f'{col}_delta1']=g[col]-lag;g[f'{col}_prior3']=prior;g[f'{col}_vs_prior3']=g[col]-prior
  out.append(g)
 temporal=['log_pair_position']+[f'{c}_{s}' for c in TREND for s in ('lag1','delta1','prior3','vs_prior3')]
 return pd.concat(out,ignore_index=True),STATIC+temporal


def load_data():
 f=pd.read_csv(ROOT/'results/v7_pair_cache/all_features.csv');f=f[(f.label_seed==11)&(f.sampler_seed==101)].copy()
 t=pd.read_csv(ROOT/'results/v7_trajectory/pair_rows.csv');t=t[(t.label_seed==11)&(t.sampler_seed==101)&(t.method=='dual_balanced')][['sequence','pair','mode']]
 d=f.merge(t,on=['sequence','pair']);d['target']=(d['mode']=='F').astype(int);return engineer(d)


def make_model(s):
 if s.kind=='logistic':return Pipeline([('i',SimpleImputer(strategy='median')),('z',StandardScaler()),('m',LogisticRegression(C=s.parameter,class_weight='balanced',max_iter=3000))])
 return Pipeline([('i',SimpleImputer(strategy='median')),('m',HistGradientBoostingClassifier(max_depth=3,max_iter=120,learning_rate=.05,l2_regularization=1.,min_samples_leaf=int(s.parameter)))])


def sentinel_mask(p,threshold,sentinel):
 m=np.asarray(p>=threshold,bool).copy()
 if sentinel<=0:return m
 age=0
 for i in range(len(m)):
  if m[i] or age>=sentinel-1:m[i]=True;age=0
  else:age+=1
 return m


def record_cache(tag,frame):
 z=np.load(ROOT/f'results/v7_pair_cache/{tag}.npz');si=int(np.flatnonzero(z['label_seeds']==11)[0]);ki=int(np.flatnonzero(z['sampler_seeds']==101)[0]);refs=z['references'];base=z['baseline'][si,ki];half=z['half'][si,ki];full=z['full'][si,ki]
 target=frame.sort_values('pair_position').target.to_numpy(int);tm=np.where(target==1,'F','H');targetposes=np.where(target[:,None,None]==1,full,half)
 valid=np.asarray([valid_pose(x) for x in refs]);bl=np.asarray([pose_loss(x,r) for x,r in zip(base,refs)]);hl=np.asarray([pose_loss(x,r) for x,r in zip(half,refs)]);fl=np.asarray([pose_loss(x,r) for x,r in zip(full,refs)]);den=max(float(bl[valid].sum()),1e-30);tl=np.where(target==1,fl,hl);tpg=float((bl[valid]-tl[valid]).sum()/den)
 bt,_=compose(list(base),refs,None,None);tt,_=compose(list(targetposes),refs,tm,None);ttr=1-tt['translation_rmse_m']/bt['translation_rmse_m'];trr=1-tt['rotation_rmse_deg']/bt['rotation_rmse_deg']
 return dict(refs=refs,base=base,half=half,full=full,target=target,target_modes=tm,valid=valid,bl=bl,hl=hl,fl=fl,den=den,target_pair_gain=tpg,base_traj=bt,target_traj=tt,target_tr=ttr,target_rr=trr)


def cheap_eval(cache,p,threshold,sentinel):
 compute=sentinel_mask(p,threshold,sentinel);m=compute&(cache['target']==1);loss=np.where(m,cache['fl'],cache['hl']);v=cache['valid'];gain=float((cache['bl'][v]-loss[v]).sum()/cache['den']);delta=loss[v]-cache['bl'][v]
 return dict(compute_fraction=float(compute.mean()),compute_reduction=float(1-compute.mean()),mode_agreement=float(np.mean(m==(cache['target']==1))),pair_gain=gain,pair_retention=gain/max(cache['target_pair_gain'],1e-12),pair_harm=float(np.mean(delta>1e-12)),pair_severe=float(np.mean(delta>1e-3)),worst_pair_gain_degradation=float(cache['target_pair_gain']-gain),mask=m)


def trajectory_eval(cache,mask):
 modes=np.where(mask,'F','H');poses=[cache['full'][i] if mask[i] and valid_pose(cache['full'][i]) else cache['half'][i] for i in range(len(mask))];t,_=compose(poses,cache['refs'],modes,None);bt=cache['base_traj'];tr=1-t['translation_rmse_m']/bt['translation_rmse_m'];rr=1-t['rotation_rmse_deg']/bt['rotation_rmse_deg']
 return dict(translation_drift_reduction=float(tr),rotation_drift_reduction=float(rr),translation_retention=float(tr/max(cache['target_tr'],1e-12)),rotation_retention=float(rr/max(cache['target_rr'],1e-12)))


def summarize(rows,trajectory=False):
 d=pd.DataFrame(rows);s={k:float(d[k].mean()) for k in ['compute_fraction','compute_reduction','mode_agreement','pair_gain','pair_retention','pair_harm','pair_severe']};s.update(min_mode_agreement=float(d.mode_agreement.min()),min_pair_retention=float(d.pair_retention.min()),worst_pair_gain=float(d.pair_gain.min()),max_pair_severe=float(d.pair_severe.max()),max_worst_degradation=float(d.worst_pair_gain_degradation.max()))
 if trajectory:s.update(translation_retention=float(d.translation_retention.mean()),rotation_retention=float(d.rotation_retention.mean()),min_translation_retention=float(d.translation_retention.min()),min_rotation_retention=float(d.rotation_retention.min()),translation_drift_reduction=float(d.translation_drift_reduction.mean()),rotation_drift_reduction=float(d.rotation_drift_reduction.mean()))
 return s


def pair_pass(s):return s['mode_agreement']>=.9 and s['pair_retention']>=.95 and s['min_pair_retention']>=.85 and s['max_pair_severe']<=1e-12 and s['max_worst_degradation']<=.01

def traj_pass(s):return s['translation_retention']>=.95 and s['rotation_retention']>=.95 and s['min_translation_retention']>=.85 and s['min_rotation_retention']>=.85


def main():
 ap=argparse.ArgumentParser();ap.add_argument('--output',type=Path,default=ROOT/'results/v8_pregate');args=ap.parse_args();args.output.mkdir(parents=True,exist_ok=True);D,features=load_data();caches={r:record_cache(r,D[D.sequence==r]) for r in RECORDS};selections=[];outerrows=[];gridrows=[]
 for outer in RECORDS:
  trainrecs=[r for r in RECORDS if r!=outer];spec_oof={}
  for spec in SPECS:
   pieces=[]
   for inner in trainrecs:
    tr=D[(D.sequence!=outer)&(D.sequence!=inner)];te=D[D.sequence==inner].sort_values('pair_position').copy();m=make_model(spec);m.fit(tr[features],tr.target);te['prob']=m.predict_proba(te[features])[:,1];pieces.append(te[['sequence','pair_position','target','prob']])
   spec_oof[spec.name]=pd.concat(pieces)
  candidates=[]
  for spec in SPECS:
   oof=spec_oof[spec.name]
   for th in THRESHOLDS:
    for sent in SENTINELS:
     rows=[]
     for r in trainrecs:
      g=oof[oof.sequence==r].sort_values('pair_position');q=cheap_eval(caches[r],g.prob.to_numpy(),th,sent);q['sequence']=r;rows.append(q)
     s=summarize(rows);cand=dict(outer=outer,model=spec.name,threshold=float(th),sentinel=int(sent),pair_pass=pair_pass(s),**s);candidates.append(cand)
  pairgood=[x for x in candidates if x['pair_pass']];ranked=sorted(pairgood or candidates,key=lambda x:(not x['pair_pass'],x['compute_fraction'],-x['mode_agreement'],-x['pair_gain']))[:10]
  checked=[]
  for cand in ranked:
   oof=spec_oof[cand['model']];rows=[]
   for r in trainrecs:
    g=oof[oof.sequence==r].sort_values('pair_position');q=cheap_eval(caches[r],g.prob.to_numpy(),cand['threshold'],cand['sentinel']);q.update(trajectory_eval(caches[r],q['mask']));q['sequence']=r;rows.append(q)
   s=summarize(rows,True);z={**cand,**{f'traj_{k}':v for k,v in s.items()}};z['traj_pass']=traj_pass(s);checked.append(z)
  passing=[x for x in checked if x['pair_pass'] and x['traj_pass']]
  if passing:sel=min(passing,key=lambda x:(x['compute_fraction'],-x['mode_agreement'],-x['pair_gain']));reason='all_inner_constraints_passed'
  else:sel=max(checked,key=lambda x:(min(x.get('traj_pair_retention',0),x.get('traj_translation_retention',0),x.get('traj_rotation_retention',0)),x['mode_agreement'],-x['compute_fraction']));reason='no_candidate_passed; maximum minimum retention'
  spec=next(s for s in SPECS if s.name==sel['model']);tr=D[D.sequence!=outer];te=D[D.sequence==outer].sort_values('pair_position').copy();m=make_model(spec);m.fit(tr[features],tr.target);prob=m.predict_proba(te[features])[:,1];q=cheap_eval(caches[outer],prob,sel['threshold'],sel['sentinel']);q.update(trajectory_eval(caches[outer],q['mask']));q.update(sequence=outer,model=spec.name,threshold=sel['threshold'],sentinel=sel['sentinel'],selection_reason=reason,inner_pair_pass=bool(sel['pair_pass']),inner_traj_pass=bool(sel['traj_pass']));q.pop('mask');outerrows.append(q);selections.append({k:q[k] for k in ['sequence','model','threshold','sentinel','selection_reason','inner_pair_pass','inner_traj_pass']});gridrows.extend(checked)
 G=pd.DataFrame(gridrows);O=pd.DataFrame(outerrows);S=pd.DataFrame(selections);G.to_csv(args.output/'inner_checked_candidates.csv',index=False);O.to_csv(args.output/'outer_record_results.csv',index=False);S.to_csv(args.output/'outer_selected_configs.csv',index=False)
 summary=summarize(O.to_dict('records'),True);summary.update(outer_records=len(RECORDS),inner_pair_passes=int(S.inner_pair_pass.sum()),inner_trajectory_passes=int(S.inner_traj_pass.sum()),compute_target_met=summary['compute_reduction']>=.5,mode_target_met=summary['mode_agreement']>=.9,pair_target_met=summary['pair_retention']>=.95,translation_target_met=summary['translation_retention']>=.95,rotation_target_met=summary['rotation_retention']>=.95,severe_target_met=summary['max_pair_severe']<=1e-12,blind_test=False,interpretation='nested record-LORO development estimate; no independent blind data',features=features)
 (args.output/'summary.json').write_text(json.dumps(summary,indent=2)+'\n');print(json.dumps(summary,indent=2));print('\n',S.to_string(index=False));print('\n',O.drop(columns=[]).to_string(index=False))
if __name__=='__main__':main()
