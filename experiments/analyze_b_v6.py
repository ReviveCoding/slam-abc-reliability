#!/usr/bin/env python3
"""B v6 combined active+random paired-label diagnostics."""
from __future__ import annotations
import glob,json
from pathlib import Path
import numpy as np
import pandas as pd
from sklearn.preprocessing import StandardScaler
from sklearn.linear_model import LogisticRegression,Ridge
from sklearn.metrics import mean_squared_error,roc_auc_score
ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/'results'/'v6_b';OUT.mkdir(parents=True,exist_ok=True)
COMPACT=['keyframe_age','inlier_fraction','reprojection_rmse','remaining_episode_fraction','extra_budget_used','cumulative_translation','cumulative_rotation','recent_inlier_fraction_mean','recent_inlier_fraction_trend','recent_rmse_mean','recent_rmse_trend','point_geometry_min_eigen_fraction','current_failure_seconds_over_2','max_failure_seconds_over_2']
FEATURES=['x_'+x for x in COMPACT]

def load_data():
 rows=[]
 for p in glob.glob(str(ROOT/'results'/'v5_b'/'*_labels.csv')):
  d=pd.read_csv(p);d['collection_type']='active';rows.append(d)
 for p in glob.glob(str(OUT/'*_random_labels.csv')):
  d=pd.read_csv(p);d['collection_type']='random';rows.append(d)
 D=pd.concat(rows,ignore_index=True)
 # Deduplicate exact record/checkpoint, preferring active labels.
 D['priority']=(D.collection_type=='active').astype(int);D=D.sort_values(['tag','checkpoint','priority'],ascending=[True,True,False]).drop_duplicates(['tag','checkpoint'],keep='first').copy()
 # Recompute causal wait on the combined chronological set.
 for tag,g in D.groupby('tag'):
  idx=g.sort_values('checkpoint').index.tolist();check=D.loc[idx,'checkpoint'].astype(int).tolist();eligible=D.loc[idx,'teacher_eligible'].astype(bool).tolist()
  waits=[]
  for i in range(len(idx)):
   w=-1
   for j in range(i+1,len(idx)):
    if eligible[j]:w=j;break
   waits.append(w)
  for local,i in enumerate(idx):
   w=waits[local];D.loc[i,'wait_checkpoint_v6']=np.nan if w<0 else check[w]
   for target in ['qualified_seconds','quality_seconds','failure_seconds','longest_failure_seconds','registration_recorded_seconds']:
    now=float(D.loc[i,'delta_'+target]);wait=0. if w<0 else float(D.loc[idx[w],'delta_'+target]);D.loc[i,'wait_'+target+'_v6']=wait;D.loc[i,'direct_'+target+'_v6']=now-wait
 return D.sort_values(['tag','checkpoint']).reset_index(drop=True)

def nearest(a,b):
 out=[]
 for ch in np.array_split(b,max(1,len(b)//128+1)):
  out.extend(np.sqrt(((ch[:,None,:]-a[None,:,:])**2).sum(2).min(1)))
 return np.asarray(out)

def safe_logit(a,y,b,C=.3):
 y=np.asarray(y,int)
 if len(y)==0:return np.full(len(b),.5)
 if y.min()==y.max():return np.full(len(b),float(y[0]))
 return LogisticRegression(C=C,class_weight='balanced',max_iter=4000,random_state=17).fit(a,y).predict_proba(b)[:,1]

def hurdle(train,test,target='delta_qualified_seconds',eps=.05,gamma=0.):
 sc=StandardScaler().fit(train[FEATURES]);a=sc.transform(train[FEATURES]);b=sc.transform(test[FEATURES]);y=train[target].values
 non=np.abs(y)>eps;pnon=safe_logit(a,non.astype(int),b)
 sign=(y[non]>0).astype(int);ppos=safe_logit(a[non],sign,b) if non.sum() else np.full(len(test),.5)
 if non.sum()>=2:mag=np.maximum(Ridge(alpha=10.).fit(a[non],np.abs(y[non])).predict(b),0.)
 else:mag=np.full(len(test),float(np.mean(np.abs(y))) if len(y) else 0.)
 pred=pnon*(2*ppos-1)*mag;dist=nearest(a,b)
 if gamma:pred*=np.exp(-gamma*dist**2)
 return pred,pnon,ppos,dist

def direct(train,test,target='delta_qualified_seconds',alpha=10.,gamma=0.):
 sc=StandardScaler().fit(train[FEATURES]);a=sc.transform(train[FEATURES]);b=sc.transform(test[FEATURES]);pred=Ridge(alpha=alpha).fit(a,train[target]).predict(b);dist=nearest(a,b)
 if gamma:pred*=np.exp(-gamma*dist**2)
 return pred,dist

def ranking_prob(train,test,eps=.05):
 sc=StandardScaler().fit(train[FEATURES]);a=sc.transform(train[FEATURES]);b=sc.transform(test[FEATURES]);y=train.direct_qualified_seconds_v6.values
 use=np.abs(y)>eps
 return safe_logit(a[use],(y[use]>0).astype(int),b,C=.3) if use.sum() else np.full(len(test),.5)

def failure_prob(train,test):
 sc=StandardScaler().fit(train[FEATURES]);a=sc.transform(train[FEATURES]);b=sc.transform(test[FEATURES]);y=(train.delta_failure_seconds.values>1e-9).astype(int)
 return safe_logit(a,y,b,C=.2)

def main():
 D=load_data();D.to_csv(OUT/'combined_labels.csv',index=False)
 stats=D.groupby(['tag','collection_type']).agg(labels=('checkpoint','count'),positive_U=('delta_qualified_seconds',lambda x:(x>.05).sum()),negative_U=('delta_qualified_seconds',lambda x:(x<-.05).sum()),failure_change=('delta_failure_seconds',lambda x:(x.abs()>1e-9).sum())).reset_index();stats.to_csv(OUT/'label_summary.csv',index=False)
 results=[];predrows=[]
 for held in sorted(D.tag.unique()):
  tr=D[D.tag!=held].copy();te=D[D.tag==held].sort_values('checkpoint').copy();rankp=ranking_prob(tr,te);fprob=failure_prob(tr,te)
  for family in ['direct','hurdle']:
   for gamma in [0.,.1,.5]:
    if family=='direct':now,dist=direct(tr,te,gamma=gamma)
    else:now,_,_,dist=hurdle(tr,te,gamma=gamma)
    variants={
     'gain_only':now>.05,
     'gain_wait':(now>.05)&(rankp>.55),
     'gain_wait_failure':(now>.05)&(rankp>.55)&(fprob<.3),
    }
    for guard,mask in variants.items():
     ids=np.flatnonzero(mask);chosen=None if len(ids)==0 else te.iloc[int(ids[0])];ci=None if len(ids)==0 else int(ids[0])
     results.append({'heldout':held,'family':family,'gamma':gamma,'guard':guard,'labels':len(te),'action_checkpoint':None if chosen is None else int(chosen.checkpoint),'actual_U':0. if chosen is None else float(chosen.delta_qualified_seconds),'actual_wait_difference':0. if chosen is None else float(chosen.direct_qualified_seconds_v6),'actual_failure':0. if chosen is None else float(chosen.delta_failure_seconds),'actual_longest_failure':0. if chosen is None else float(chosen.delta_longest_failure_seconds),'pred_now':None if chosen is None else float(now[ci]),'rank_probability':None if chosen is None else float(rankp[ci]),'failure_probability':None if chosen is None else float(fprob[ci]),'distance':None if chosen is None else float(dist[ci]),'oracle_U':float(te.delta_qualified_seconds.max()),'oracle_checkpoint':int(te.loc[te.delta_qualified_seconds.idxmax(),'checkpoint'])})
    for i,(_,r) in enumerate(te.iterrows()):predrows.append({'heldout':held,'family':family,'gamma':gamma,'tag':r.tag,'checkpoint':r.checkpoint,'collection_type':r.collection_type,'actual_U':r.delta_qualified_seconds,'actual_wait_difference':r.direct_qualified_seconds_v6,'actual_failure':r.delta_failure_seconds,'prediction':now[i],'rank_probability':rankp[i],'failure_probability':fprob[i],'distance':dist[i]})
 R=pd.DataFrame(results);P=pd.DataFrame(predrows);R.to_csv(OUT/'loro_results.csv',index=False);P.to_csv(OUT/'loro_predictions.csv',index=False)
 S=R.groupby(['family','gamma','guard']).agg(records=('heldout','count'),actions=('action_checkpoint',lambda x:x.notna().sum()),mean_U=('actual_U','mean'),median_U=('actual_U','median'),positive=('actual_U',lambda x:(x>.05).sum()),negative=('actual_U',lambda x:(x<-.05).sum()),failure_increase=('actual_failure',lambda x:(x>1e-9).sum()),mean_wait_adv=('actual_wait_difference','mean')).reset_index();S.to_csv(OUT/'summary.csv',index=False)
 (OUT/'completion.json').write_text(json.dumps({'rows':len(D),'records':sorted(D.tag.unique()),'positive_U':int((D.delta_qualified_seconds>.05).sum()),'negative_U':int((D.delta_qualified_seconds<-.05).sum()),'failure_change':int((D.delta_failure_seconds.abs()>1e-9).sum())},indent=2)+'\n')
 print(stats.to_string(index=False));print('\n',S.sort_values(['failure_increase','negative','mean_U'],ascending=[True,True,False]).head(30).to_string(index=False))
if __name__=='__main__':main()
