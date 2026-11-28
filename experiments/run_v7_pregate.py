#!/usr/bin/env python3
"""Record-LORO cheap pre-gate for deciding whether to compute the Full endpoint."""
from __future__ import annotations
import argparse,json,sys
from pathlib import Path
import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from slam_reliability.c_v7 import valid_pose,pose_loss
from experiments.run_v7_trajectory import compose

FEATURES=['baseline_inliers','half_inliers','half_baseline_jaccard','half_retained','half_added','half_removed','half_p95_residual','baseline_reprojection_rmse','matches','depth_mean','depth_cv','image_spread','correction_mean_px','correction_max_px','b2h_translation_m','b2h_rotation_deg']
RECORDS=['desk2','room','plant','fr1_teddy','fr2_xyz','fr2_desk']


def load_data(root):
 f=pd.read_csv(root/'results/v7_pair_cache/all_features.csv');f=f[(f.label_seed==11)&(f.sampler_seed==101)].copy()
 t=pd.read_csv(root/'results/v7_trajectory/pair_rows.csv');t=t[(t.label_seed==11)&(t.sampler_seed==101)&(t.method=='dual_balanced')][['sequence','pair','mode']].copy();d=f.merge(t,on=['sequence','pair'],how='inner');d['target']=(d['mode']=='F').astype(int);return d

def model(kind):
 if kind=='logistic':return Pipeline([('imp',SimpleImputer(strategy='median')),('scale',StandardScaler()),('clf',LogisticRegression(C=.2,class_weight='balanced',max_iter=3000))])
 return Pipeline([('imp',SimpleImputer(strategy='median')),('clf',HistGradientBoostingClassifier(max_depth=3,max_iter=100,learning_rate=.05,l2_regularization=1.,min_samples_leaf=15))])

def load_cache(root,tag):
 a=np.load(root/f'results/v7_pair_cache/{tag}.npz');return {k:a[k] for k in a.files}

def evaluate_policy(root,tag,pred,proba,threshold,sentinel):
 z=load_cache(root,tag);si=int(np.flatnonzero(z['label_seeds']==11)[0]);ki=int(np.flatnonzero(z['sampler_seeds']==101)[0]);base=z['baseline'][si,ki];half=z['half'][si,ki];full=z['full'][si,ki];refs=z['references'];target=pred['target'].to_numpy();compute=(proba>=threshold);age=0
 if sentinel>0:
  for i in range(len(compute)):
   if compute[i] or age>=sentinel-1:compute[i]=True;age=0
   else:age+=1
 selected=[];modes=[]
 for i,c in enumerate(compute):
  m='F' if c and target[i]==1 and valid_pose(full[i]) else 'H';p=full[i] if m=='F' else half[i];selected.append(p);modes.append(m)
 bl=np.asarray([pose_loss(p,r) for p,r in zip(base,refs)]);sl=np.asarray([pose_loss(p,r) for p,r in zip(selected,refs)]);valid=np.asarray([valid_pose(r) for r in refs]);gain=float(np.sum(bl[valid]-sl[valid])/max(np.sum(bl[valid]),1e-30));harm=float(np.mean((sl[valid]-bl[valid])>1e-12));severe=float(np.mean((sl[valid]-bl[valid])>.001));tm,_=compose(selected,refs,modes,None);bt,_=compose(list(base),refs,None,None);tr=1-tm['translation_rmse_m']/bt['translation_rmse_m'];rr=1-tm['rotation_rmse_deg']/bt['rotation_rmse_deg'];agreement=float(np.mean(np.asarray(modes)==np.where(target==1,'F','H')))
 return {'sequence':tag,'threshold':threshold,'sentinel':sentinel,'compute_fraction':float(np.mean(compute)),'mode_agreement':agreement,'pair_gain':gain,'pair_harm':harm,'pair_severe':severe,'translation_drift_reduction':tr,'rotation_drift_reduction':rr,'full_fraction':float(np.mean(np.asarray(modes)=='F'))}

def main():
 ap=argparse.ArgumentParser();ap.add_argument('--output',type=Path,default=ROOT/'results/v7_pregate');args=ap.parse_args();args.output.mkdir(parents=True,exist_ok=True);D=load_data(ROOT);predrows=[];evalrows=[]
 for held in RECORDS:
  tr=D[D.sequence!=held];te=D[D.sequence==held].sort_values('pair_position').copy()
  for kind in ('logistic','hgb'):
   m=model(kind);m.fit(tr[FEATURES],tr.target);p=m.predict_proba(te[FEATURES])[:,1]
   for r,pr in zip(te.itertuples(),p):predrows.append({'sequence':held,'pair':int(r.pair),'model':kind,'target':int(r.target),'probability':float(pr)})
   for threshold in (.3,.5,.7):
    for sentinel in (0,5,10,20):
     e=evaluate_policy(ROOT,held,te,p,threshold,sentinel);e['model']=kind;evalrows.append(e)
 P=pd.DataFrame(predrows);E=pd.DataFrame(evalrows);P.to_csv(args.output/'predictions.csv',index=False);E.to_csv(args.output/'policy_results.csv',index=False)
 S=E.groupby(['model','threshold','sentinel'],as_index=False).agg(records=('sequence','count'),compute_fraction=('compute_fraction','mean'),mode_agreement=('mode_agreement','mean'),pair_gain=('pair_gain','mean'),worst_pair_gain=('pair_gain','min'),pair_harm=('pair_harm','mean'),pair_severe=('pair_severe','mean'),translation_drift_reduction=('translation_drift_reduction','mean'),rotation_drift_reduction=('rotation_drift_reduction','mean'));S.to_csv(args.output/'summary.csv',index=False)
 C=P.groupby('model').apply(lambda g:pd.Series({'accuracy':float(np.mean((g.probability>=.5)==g.target)),'positive_rate':float(np.mean(g.target)),'predicted_positive':float(np.mean(g.probability>=.5))}),include_groups=False).reset_index();C.to_csv(args.output/'classification_summary.csv',index=False)
 print(S.sort_values(['pair_severe','worst_pair_gain','pair_gain'],ascending=[True,False,False]).head(20).to_string(index=False));(args.output/'completion.json').write_text(json.dumps({'records':RECORDS,'features':FEATURES,'models':['logistic','hgb'],'rows':len(D)},indent=2)+'\n')
if __name__=='__main__':main()
