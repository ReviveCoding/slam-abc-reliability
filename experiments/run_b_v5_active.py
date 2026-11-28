#!/usr/bin/env python3
"""B v5 active paired-label collection and record-LOO diagnostics.

This is retrospective on existing recordings. Active checkpoint selection uses
only online-observable features, never reference outcomes. Labels use full
counterfactual suffixes under the same risk continuation and shared budget.
"""
from __future__ import annotations
import argparse,csv,json,time,gc
from pathlib import Path
import sys
import numpy as np
import pandas as pd
from sklearn.preprocessing import StandardScaler
from sklearn.linear_model import LogisticRegression,Ridge
from sklearn.metrics import mean_squared_error,roc_auc_score
from sklearn.ensemble import HistGradientBoostingRegressor

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from experiments.run_b_v3 import rgbd_record, release
from slam_reliability.b_v3 import (StopPolicy,run,branch,score,vector,FEATURE_NAMES,TARGET_NAMES,causal_wait_indices)

HISTORY=['desk2','room','plant']; PROSPECTIVE=['fr1_teddy','fr2_xyz','fr2_desk']
COMPACT=['keyframe_age','inlier_fraction','reprojection_rmse','remaining_episode_fraction','extra_budget_used',
         'cumulative_translation','cumulative_rotation','recent_inlier_fraction_mean','recent_inlier_fraction_trend',
         'recent_rmse_mean','recent_rmse_trend','point_geometry_min_eigen_fraction','current_failure_seconds_over_2','max_failure_seconds_over_2']


def write_csv(path,rows):
    path=Path(path);path.parent.mkdir(parents=True,exist_ok=True)
    if not rows:path.write_text('');return
    fields=[];seen=set()
    for r in rows:
        for k in r:
            if k not in seen:seen.add(k);fields.append(k)
    with path.open('w',newline='') as f:
        w=csv.DictWriter(f,fieldnames=fields);w.writeheader();w.writerows(rows)


def select_active(checkpoints,limit=30):
    if len(checkpoints)<=limit:return list(range(len(checkpoints)))
    x=np.vstack([c.feature for c in checkpoints]); mean=x.mean(0);scale=x.std(0);scale=np.where(scale>1e-6,scale,1.);z=(x-mean)/scale
    idx={n:i for i,n in enumerate(FEATURE_NAMES)}
    criteria=[z[:,idx['keyframe_age']],-z[:,idx['inlier_fraction']],z[:,idx['reprojection_rmse']],
              -z[:,idx['point_geometry_min_eigen_fraction']],z[:,idx['recent_rmse_trend']],
              -z[:,idx['recent_inlier_fraction_trend']],z[:,idx['extra_budget_used']],z[:,idx['max_failure_seconds_over_2']]]
    chosen=set()
    k=max(2,limit//(len(criteria)+1))
    for c in criteria:
        chosen.update(np.argsort(c)[-k:].tolist())
    chosen.update(np.linspace(0,len(checkpoints)-1,k,dtype=int).tolist())
    # Fill by aggregate extremeness, deterministic tie order.
    score=np.max(np.column_stack(criteria),axis=1)
    for i in np.argsort(score)[::-1]:
        if len(chosen)>=limit:break
        chosen.add(int(i))
    return sorted(chosen,key=lambda i:checkpoints[i].state.index)[:limit]


def collect_record(tag,split,data_root,out,limit=30,max_frames=None):
    use_v3=tag in PROSPECTIVE
    name={'fr1_teddy':'rgbd_dataset_freiburg1_teddy','fr2_xyz':'rgbd_dataset_freiburg2_xyz','fr2_desk':'rgbd_dataset_freiburg2_desk'}.get(tag,tag)
    seq,initial,refs=rgbd_record(data_root,name,use_v3_reference=use_v3)
    original_frames=len(seq.features)
    if max_frames is not None and len(seq.features)>max_frames:
        seq.features=seq.features[:max_frames]; refs=refs[:max_frames]
        seq.match_cache.clear(); seq.pose_cache.clear()
    budget=int(np.floor(.2*(len(seq.features)-initial-1)))
    tracker,events,cps=run(seq,initial,StopPolicy('risk'),max_extra=budget,grid=1,capture=True)
    ids=select_active(cps,limit); selected=[cps[i] for i in ids]
    rows=[]; x=[]; now=[]
    for n,cp in enumerate(selected,1):
        t=time.perf_counter();ztracker,zero=branch(seq,cp,False,grid=1);otracker,one=branch(seq,cp,True,grid=1)
        s0,_=score(seq,zero,refs,initial_failure=cp.failure_after);s1,_=score(seq,one,refs,initial_failure=cp.failure_after)
        delta=vector(s1)-vector(s0);row={'route':seq.name,'tag':tag,'split':split,'checkpoint':cp.state.index,'endpoint':len(seq.features)-1,
             'budget':budget,'budget_used':cp.state.extra_requests,'teacher_eligible':bool(cp.event['features'][0]*8>=4),
             'collection_rank':n,'elapsed_seconds':time.perf_counter()-t}
        for j,k in enumerate(FEATURE_NAMES):row['x_'+k]=float(cp.feature[j])
        for j,k in enumerate(TARGET_NAMES):row['delta_'+k]=float(delta[j]);row['zero_'+k]=float(vector(s0)[j]);row['one_'+k]=float(vector(s1)[j])
        rows.append(row);x.append(cp.feature);now.append(delta)
        if n%5==0:print(json.dumps({'B_v5':tag,'branches':n,'selected':len(selected)}),flush=True)
    # Wait labels within actively sampled chronological checkpoints.
    waits=causal_wait_indices([r['checkpoint'] for r in rows],[r['teacher_eligible'] for r in rows]) if rows else []
    for i,w in enumerate(waits):
        rows[i]['wait_checkpoint']=None if w<0 else rows[w]['checkpoint']
        for j,k in enumerate(TARGET_NAMES):
            wait=0. if w<0 else now[w][j];rows[i]['wait_'+k]=float(wait);rows[i]['direct_'+k]=float(now[i][j]-wait)
    write_csv(out/f'{tag}_labels.csv',rows)
    summary={'tag':tag,'route':seq.name,'eligible_checkpoints':len(cps),'selected_checkpoints':len(selected),'budget':budget,
             'positive_U':sum(r['delta_qualified_seconds']>.05 for r in rows),'negative_U':sum(r['delta_qualified_seconds']<-.05 for r in rows),
             'nonzero_U':sum(abs(r['delta_qualified_seconds'])>.05 for r in rows),'failure_effect':sum(abs(r['delta_failure_seconds'])>1e-9 for r in rows),
             'elapsed_seconds':sum(r['elapsed_seconds'] for r in rows),'frames_used':len(seq.features),'original_frames':original_frames}
    (out/f'{tag}_summary.json').write_text(json.dumps(summary,indent=2)+'\n')
    release((seq,initial,refs));return rows,summary


def nearest_distance(train,test,features):
    sc=StandardScaler().fit(train[features]);a=sc.transform(train[features]);b=sc.transform(test[features])
    # Chunked Euclidean nearest distance.
    out=[]
    for chunk in np.array_split(b,max(1,len(b)//128+1)):
        dist=((chunk[:,None,:]-a[None,:,:])**2).sum(2)
        out.extend(np.sqrt(dist.min(1)))
    return np.asarray(out)


def hurdle_predict(train,test,features,gamma=0.,eps=.05):
    xtr=train[features].values;xte=test[features].values;y=train.delta_qualified_seconds.values
    sc=StandardScaler().fit(xtr);a=sc.transform(xtr);b=sc.transform(xte)
    non=(np.abs(y)>eps).astype(int)
    if non.min()==non.max():p_non=np.full(len(test),non[0],float)
    else:p_non=LogisticRegression(C=.3,class_weight='balanced',max_iter=2000).fit(a,non).predict_proba(b)[:,1]
    nz=non.astype(bool);sign=(y[nz]>0).astype(int)
    if nz.sum()<3:p_pos=np.full(len(test),.5)
    elif sign.min()==sign.max():p_pos=np.full(len(test),sign[0],float)
    else:p_pos=LogisticRegression(C=.3,class_weight='balanced',max_iter=2000).fit(a[nz],sign).predict_proba(b)[:,1]
    mag=Ridge(alpha=10.).fit(a[nz],np.abs(y[nz])).predict(b) if nz.sum()>=2 else np.full(len(test),np.mean(np.abs(y)))
    pred=p_non*(2*p_pos-1)*np.maximum(mag,0)
    if gamma>0:
        dist=nearest_distance(train,test,features);pred*=np.exp(-gamma*dist**2)
    return pred,p_non,p_pos


def direct_predict(train,test,features,alpha=10.):
    sc=StandardScaler().fit(train[features]);m=Ridge(alpha=alpha).fit(sc.transform(train[features]),train.delta_qualified_seconds)
    return m.predict(sc.transform(test[features]))


def evaluate_models(data,out):
    records=sorted(data.tag.unique());features=['x_'+x for x in COMPACT];results=[];preds=[]
    for held in records:
        tr=data[data.tag!=held].copy();te=data[data.tag==held].sort_values('checkpoint').copy()
        for name in ['direct','hurdle_g0','hurdle_g01','hurdle_g05']:
            if name=='direct':pred=direct_predict(tr,te,features);pn=np.full(len(te),np.nan);pp=np.full(len(te),np.nan)
            else:
                gamma=float(name.split('g')[1].replace('01','.1').replace('05','.5'))
                pred,pn,pp=hurdle_predict(tr,te,features,gamma=gamma)
            # First predicted positive action; also highest predicted diagnostic.
            action_idx=np.flatnonzero(pred>.05)
            first=None if not len(action_idx) else int(action_idx[0]);best=int(np.argmax(pred))
            chosen=te.iloc[first] if first is not None else None
            oracle_idx=int(np.argmax(te.delta_qualified_seconds.values));oracle=te.iloc[oracle_idx]
            results.append({'heldout':held,'model':name,'labels':len(te),'first_action_checkpoint':None if chosen is None else int(chosen.checkpoint),
              'first_action_effect':0. if chosen is None else float(chosen.delta_qualified_seconds),'first_action_failure_effect':0. if chosen is None else float(chosen.delta_failure_seconds),
              'best_pred_checkpoint':int(te.iloc[best].checkpoint),'best_pred_effect':float(te.iloc[best].delta_qualified_seconds),'best_prediction':float(pred[best]),
              'oracle_checkpoint':int(oracle.checkpoint),'oracle_effect':float(oracle.delta_qualified_seconds),
              'positive_recall':float(np.mean(pred[te.delta_qualified_seconds.values>.05]>.05)) if np.any(te.delta_qualified_seconds.values>.05) else None,
              'false_positive_count':int(np.sum((pred>.05)&(te.delta_qualified_seconds.values<=.05))),
              'rmse':float(mean_squared_error(te.delta_qualified_seconds,pred)**.5)})
            for i,(_,r) in enumerate(te.iterrows()):preds.append({'heldout':held,'model':name,'tag':r.tag,'checkpoint':r.checkpoint,'actual':r.delta_qualified_seconds,'prediction':pred[i],'p_nonzero':pn[i],'p_positive':pp[i]})
    pd.DataFrame(results).to_csv(out/'loro_results.csv',index=False);pd.DataFrame(preds).to_csv(out/'loro_predictions.csv',index=False)
    return results


def main():
    ap=argparse.ArgumentParser();ap.add_argument('--phase',choices=['collect','analyze','all'],default='all');ap.add_argument('--limit',type=int,default=30);ap.add_argument('--output',type=Path,default=ROOT/'results'/'v5_b');ap.add_argument('--records',nargs='*');ap.add_argument('--max-frames',type=int);args=ap.parse_args();args.output.mkdir(parents=True,exist_ok=True)
    if args.phase in ('collect','all'):
        summaries=[]
        for tag in (args.records or HISTORY+PROSPECTIVE):
            path=args.output/f'{tag}_labels.csv'
            if path.exists():continue
            split='historical' if tag in HISTORY else 'prospective_replay';root=ROOT/('data_v2' if tag in HISTORY else 'data_v3')
            _,s=collect_record(tag,split,root,args.output,args.limit,args.max_frames);summaries.append(s)
        (args.output/'collection_completion.json').write_text(json.dumps({'new_summaries':summaries},indent=2)+'\n')
    if args.phase in ('analyze','all'):
        files=[args.output/f'{t}_labels.csv' for t in HISTORY+PROSPECTIVE]
        data=pd.concat([pd.read_csv(p) for p in files if p.exists()],ignore_index=True)
        results=evaluate_models(data,args.output)
        summary={'rows':len(data),'records':sorted(data.tag.unique()),'positive_U':int((data.delta_qualified_seconds>.05).sum()),'negative_U':int((data.delta_qualified_seconds<-.05).sum()),'nonzero_U':int((data.delta_qualified_seconds.abs()>.05).sum()),'failure_effect':int((data.delta_failure_seconds.abs()>1e-9).sum())}
        (args.output/'summary.json').write_text(json.dumps(summary,indent=2)+'\n');print(json.dumps(summary),flush=True)
if __name__=='__main__':main()
