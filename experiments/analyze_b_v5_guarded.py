#!/usr/bin/env python3
from __future__ import annotations
from pathlib import Path
import glob,json,sys
import numpy as np
import pandas as pd
from sklearn.preprocessing import StandardScaler
from sklearn.linear_model import LogisticRegression,Ridge
ROOT=Path(__file__).resolve().parents[1]
COMPACT=['keyframe_age','inlier_fraction','reprojection_rmse','remaining_episode_fraction','extra_budget_used',
         'cumulative_translation','cumulative_rotation','recent_inlier_fraction_mean','recent_inlier_fraction_trend',
         'recent_rmse_mean','recent_rmse_trend','point_geometry_min_eigen_fraction','current_failure_seconds_over_2','max_failure_seconds_over_2']
FEATURES=['x_'+x for x in COMPACT]

def nearest(a,b):
    out=[]
    for chunk in np.array_split(b,max(1,len(b)//128+1)):
        out.extend(np.sqrt(((chunk[:,None,:]-a[None,:,:])**2).sum(2).min(1)))
    return np.asarray(out)

def hurdle(train,test,target,gamma=0.,eps=.05):
    sc=StandardScaler().fit(train[FEATURES]);a=sc.transform(train[FEATURES]);b=sc.transform(test[FEATURES]);y=train[target].values
    non=(np.abs(y)>eps).astype(int)
    if non.min()==non.max():pnon=np.full(len(test),float(non[0]))
    else:pnon=LogisticRegression(C=.3,class_weight='balanced',max_iter=3000).fit(a,non).predict_proba(b)[:,1]
    nz=non.astype(bool);sign=(y[nz]>0).astype(int)
    if nz.sum()<3:ppos=np.full(len(test),.5)
    elif sign.min()==sign.max():ppos=np.full(len(test),float(sign[0]))
    else:ppos=LogisticRegression(C=.3,class_weight='balanced',max_iter=3000).fit(a[nz],sign).predict_proba(b)[:,1]
    mag=Ridge(alpha=10.).fit(a[nz],np.abs(y[nz])).predict(b) if nz.sum()>=2 else np.full(len(test),np.mean(np.abs(y)))
    pred=pnon*(2*ppos-1)*np.maximum(mag,0)
    dist=nearest(a,b)
    if gamma:pred*=np.exp(-gamma*dist**2)
    return pred,dist

def ridge(train,test,target,alpha=10.):
    sc=StandardScaler().fit(train[FEATURES]);m=Ridge(alpha=alpha).fit(sc.transform(train[FEATURES]),train[target]);return m.predict(sc.transform(test[FEATURES])),nearest(sc.transform(train[FEATURES]),sc.transform(test[FEATURES]))

def failure_prob(train,test):
    sc=StandardScaler().fit(train[FEATURES]);a=sc.transform(train[FEATURES]);b=sc.transform(test[FEATURES]);y=(train.delta_failure_seconds.values>1e-9).astype(int)
    if y.min()==y.max():return np.full(len(test),float(y[0]))
    return LogisticRegression(C=.2,class_weight='balanced',max_iter=3000).fit(a,y).predict_proba(b)[:,1]

def main():
    out=ROOT/'results'/'v5_b';files=glob.glob(str(out/'*_labels.csv'));D=pd.concat([pd.read_csv(p) for p in files],ignore_index=True)
    rows=[];predrows=[]
    for held in sorted(D.tag.unique()):
        tr=D[D.tag!=held];te=D[D.tag==held].sort_values('checkpoint').copy()
        fprob=failure_prob(tr,te)
        for family in ('ridge','hurdle'):
            for gamma in (0.,.1,.5):
                if family=='ridge':now,dist=ridge(tr,te,'delta_qualified_seconds');wait,_=ridge(tr,te,'direct_qualified_seconds')
                else:now,dist=hurdle(tr,te,'delta_qualified_seconds',gamma);wait,_=hurdle(tr,te,'direct_qualified_seconds',gamma)
                # gamma applied to ridge as explicit graded support diagnostic.
                if family=='ridge' and gamma:
                    shrink=np.exp(-gamma*dist**2);now*=shrink;wait*=shrink
                for guard_name,guard in [('gain_only',(now>.05)),('gain_wait',(now>.05)&(wait>.05)),('gain_wait_failure',(now>.05)&(wait>.05)&(fprob<=.2))]:
                    idx=np.flatnonzero(guard);chosen=None if not len(idx) else te.iloc[int(idx[0])]
                    rows.append({'heldout':held,'family':family,'gamma':gamma,'guard':guard_name,'labels':len(te),
                      'action_checkpoint':None if chosen is None else int(chosen.checkpoint),'actual_U':0. if chosen is None else float(chosen.delta_qualified_seconds),
                      'actual_wait_difference':0. if chosen is None else float(chosen.direct_qualified_seconds),
                      'actual_failure':0. if chosen is None else float(chosen.delta_failure_seconds),'pred_now':None if chosen is None else float(now[int(idx[0])]),
                      'pred_wait_diff':None if chosen is None else float(wait[int(idx[0])]),'pred_failure_prob':None if chosen is None else float(fprob[int(idx[0])]),
                      'oracle_U':float(te.delta_qualified_seconds.max()),'oracle_checkpoint':int(te.loc[te.delta_qualified_seconds.idxmax(),'checkpoint'])})
                for i,(_,r) in enumerate(te.iterrows()):predrows.append({'heldout':held,'family':family,'gamma':gamma,'checkpoint':r.checkpoint,'actual_U':r.delta_qualified_seconds,'actual_wait_diff':r.direct_qualified_seconds,'actual_failure':r.delta_failure_seconds,'pred_now':now[i],'pred_wait_diff':wait[i],'failure_prob':fprob[i],'distance':dist[i]})
    R=pd.DataFrame(rows);P=pd.DataFrame(predrows);R.to_csv(out/'guarded_loro_results.csv',index=False);P.to_csv(out/'guarded_predictions.csv',index=False)
    A=R.groupby(['family','gamma','guard']).agg(records=('heldout','count'),actions=('action_checkpoint',lambda x:x.notna().sum()),mean_U=('actual_U','mean'),positive=('actual_U',lambda x:(x>.05).sum()),negative=('actual_U',lambda x:(x<-.05).sum()),failure_increase=('actual_failure',lambda x:(x>1e-9).sum()),mean_wait_adv=('actual_wait_difference','mean')).reset_index()
    A.to_csv(out/'guarded_summary.csv',index=False);print(A.sort_values(['failure_increase','mean_U'],ascending=[True,False]).head(30).to_string(index=False))
if __name__=='__main__':main()
