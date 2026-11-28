#!/usr/bin/env python3
"""Dense Half/Full mode scheduling from H=5 balanced teachers."""
from __future__ import annotations
import json,sys
from pathlib import Path
import numpy as np
import pandas as pd
from sklearn.pipeline import Pipeline
from sklearn.impute import SimpleImputer
from sklearn.preprocessing import StandardScaler
from sklearn.linear_model import LogisticRegression
from sklearn.ensemble import HistGradientBoostingClassifier
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from experiments.run_v7_trajectory import compose
from slam_reliability.c_v7 import pose_loss,valid_pose
RECORDS=['desk2','room','plant','fr1_teddy','fr2_xyz','fr2_desk']
FEATURES=['baseline_inliers','half_inliers','half_baseline_jaccard','half_retained','half_added','half_removed','half_p95_residual','baseline_reprojection_rmse','matches','depth_mean','depth_cv','image_spread','correction_mean_px','correction_max_px','b2h_translation_m','b2h_rotation_deg']

def model(kind):
 if kind=='logistic':return Pipeline([('imp',SimpleImputer(strategy='median')),('sc',StandardScaler()),('m',LogisticRegression(C=.2,class_weight='balanced',max_iter=3000))])
 return Pipeline([('imp',SimpleImputer(strategy='median')),('m',HistGradientBoostingClassifier(max_depth=3,max_iter=100,learning_rate=.05,l2_regularization=1.,min_samples_leaf=15))])

def eval_run(z,si,ki,probs,on=.55,off=.45,enter=2,leave=2,temporal=True):
 base=z['baseline'][si,ki];half=z['half'][si,ki];full=z['full'][si,ki];refs=z['references'];mode='H';ec=lc=0;modes=[];poses=[]
 for i,p in enumerate(probs):
  if temporal:
   if mode=='H':
    ec=ec+1 if p>=on else 0
    if ec>=enter and valid_pose(full[i]):mode='F';ec=0
   else:
    lc=lc+1 if p<off else 0
    if lc>=leave:mode='H';lc=0
  else:mode='F' if p>=.5 and valid_pose(full[i]) else 'H'
  modes.append(mode);poses.append(full[i] if mode=='F' else half[i])
 bl=np.array([pose_loss(x,r) for x,r in zip(base,refs)]);sl=np.array([pose_loss(x,r) for x,r in zip(poses,refs)]);valid=np.array([valid_pose(r) for r in refs]);tm,_=compose(poses,refs,modes,None);bt,_=compose(list(base),refs,None,None)
 return {'pair_gain':float(np.sum(bl[valid]-sl[valid])/max(np.sum(bl[valid]),1e-30)),'pair_harm':float(np.mean(sl[valid]>bl[valid]+1e-12)),'pair_severe':float(np.mean(sl[valid]>bl[valid]+.001)),'translation_drift_reduction':1-tm['translation_rmse_m']/bt['translation_rmse_m'],'rotation_drift_reduction':1-tm['rotation_rmse_deg']/bt['rotation_rmse_deg'],'full_fraction':float(np.mean(np.array(modes)=='F')),'switches':int(np.sum(np.array(modes[1:])!=np.array(modes[:-1])))}

def main():
 out=ROOT/'results/v7_mode_scheduler';out.mkdir(parents=True,exist_ok=True);F=pd.read_csv(ROOT/'results/v7_pair_cache/all_features.csv');F=F[(F.label_seed==11)&(F.sampler_seed==101)].copy();T=pd.read_csv(ROOT/'results/v7_teacher/all_teacher.csv');T=T[(T.horizon==5)&(T.profile=='balanced')][['sequence','start_pair','teacher_first']].rename(columns={'start_pair':'pair'});D=F.merge(T,on=['sequence','pair'],how='inner');D['target']=(D.teacher_first=='F').astype(int);pred=[];results=[]
 for held in RECORDS:
  tr=D[D.sequence!=held];te=D[D.sequence==held].sort_values('pair_position');z=np.load(ROOT/f'results/v7_pair_cache/{held}.npz');pairs=z['pair_ids'];pos={int(p):i for i,p in enumerate(pairs)}
  for kind in ('logistic','hgb'):
   m=model(kind);m.fit(tr[FEATURES],tr.target);p=m.predict_proba(te[FEATURES])[:,1]
   # Teacher covers windows only; fill uncovered tail with 0 (Half).
   probs=np.zeros(len(pairs));mask=np.zeros(len(pairs),bool)
   for row,pr in zip(te.itertuples(),p):probs[pos[int(row.pair)]]=pr;mask[pos[int(row.pair)]]=True
   for temporal in (False,True):
    for si,seed in enumerate(z['label_seeds']):
     for ki,sampler in enumerate(z['sampler_seeds']):
      r=eval_run(z,si,ki,probs,temporal=temporal);r.update({'heldout':held,'model':kind,'policy':'temporal' if temporal else 'static','label_seed':int(seed),'sampler_seed':int(sampler)});results.append(r)
   for row,pr in zip(te.itertuples(),p):pred.append({'heldout':held,'model':kind,'pair':int(row.pair),'target':int(row.target),'probability':float(pr)})
 P=pd.DataFrame(pred);R=pd.DataFrame(results);P.to_csv(out/'predictions.csv',index=False);R.to_csv(out/'run_results.csv',index=False);S=R.groupby(['model','policy'],as_index=False).agg(runs=('heldout','count'),pair_gain=('pair_gain','mean'),worst_pair_gain=('pair_gain','min'),pair_harm=('pair_harm','mean'),pair_severe=('pair_severe','mean'),translation_drift_reduction=('translation_drift_reduction','mean'),rotation_drift_reduction=('rotation_drift_reduction','mean'),full_fraction=('full_fraction','mean'),switches=('switches','mean'));S.to_csv(out/'summary.csv',index=False);C=P.groupby('model').apply(lambda g:pd.Series({'accuracy':float(np.mean((g.probability>=.5)==g.target)),'target_full':float(np.mean(g.target)),'pred_full':float(np.mean(g.probability>=.5))}),include_groups=False).reset_index();C.to_csv(out/'classification_summary.csv',index=False);(out/'completion.json').write_text(json.dumps({'records':RECORDS,'features':FEATURES,'teacher':'H5_balanced_canonical'},indent=2)+'\n');print(S.to_string(index=False));print(C.to_string(index=False))
if __name__=='__main__':main()
