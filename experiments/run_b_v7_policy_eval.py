#!/usr/bin/env python3
"""B v7 whole-route LORO without future episode-length features."""
from __future__ import annotations
import argparse,json,os,gc,sys
from concurrent.futures import ProcessPoolExecutor,as_completed
from pathlib import Path
import numpy as np
import pandas as pd
from sklearn.preprocessing import StandardScaler
from sklearn.linear_model import LogisticRegression,Ridge
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from experiments.run_b_v3 import rgbd_record,release
from slam_reliability.b_v3 import StopPolicy,run,branch,score,vector
from experiments.analyze_b_v6 import load_data,safe_logit
HISTORY=['desk2','room','plant'];PROSPECTIVE=['fr1_teddy','fr2_xyz','fr2_desk']
FEATURES=['x_'+x for x in ['keyframe_age','inlier_fraction','reprojection_rmse','extra_budget_used','cumulative_translation','cumulative_rotation','recent_inlier_fraction_mean','recent_inlier_fraction_trend','recent_rmse_mean','recent_rmse_trend','point_geometry_min_eigen_fraction','current_failure_seconds_over_2','max_failure_seconds_over_2']]

def fit(train):
 sc=StandardScaler().fit(train[FEATURES]);a=sc.transform(train[FEATURES]);y=train.delta_qualified_seconds.values
 direct=Ridge(alpha=10.).fit(a,y);non=np.abs(y)>.05;nonm=None if non.min()==non.max() else LogisticRegression(C=.3,class_weight='balanced',max_iter=4000).fit(a,non.astype(int));sg=(y[non]>0).astype(int);signm=None if non.sum()==0 or sg.min()==sg.max() else LogisticRegression(C=.3,class_weight='balanced',max_iter=4000).fit(a[non],sg);mag=Ridge(alpha=10.).fit(a[non],np.abs(y[non])) if non.sum()>=2 else None;dy=train.direct_qualified_seconds_v6.values;use=np.abs(dy)>.05;ry=(dy[use]>0).astype(int);rank=None if use.sum()==0 or ry.min()==ry.max() else LogisticRegression(C=.3,class_weight='balanced',max_iter=4000).fit(a[use],ry)
 return sc,direct,nonm,signm,mag,rank,float(non.mean()),float(sg.mean()) if len(sg) else .5

def predict(M,X):
 sc,direct,nonm,signm,mag,rank,pn,pp=M;b=sc.transform(X);dp=direct.predict(b);pnon=np.full(len(b),pn) if nonm is None else nonm.predict_proba(b)[:,1];ppos=np.full(len(b),pp) if signm is None else signm.predict_proba(b)[:,1];m=np.zeros(len(b)) if mag is None else np.maximum(mag.predict(b),0.);hp=pnon*(2*ppos-1)*m;rp=np.full(len(b),.5) if rank is None else rank.predict_proba(b)[:,1];return dp,hp,rp

def eval_record(tag,train,max_frames=None):
 use_v3=tag in PROSPECTIVE;name={'fr1_teddy':'rgbd_dataset_freiburg1_teddy','fr2_xyz':'rgbd_dataset_freiburg2_xyz','fr2_desk':'rgbd_dataset_freiburg2_desk'}.get(tag,tag);root=ROOT/('data_v2' if tag in HISTORY else 'data_v3');seq,initial,refs=rgbd_record(root,name,use_v3_reference=use_v3);original=len(seq.features)
 if max_frames and len(seq.features)>max_frames:seq.features=seq.features[:max_frames];refs=refs[:max_frames];seq.match_cache.clear();seq.pose_cache.clear()
 budget=int(np.floor(.2*(len(seq.features)-initial-1)));_,_,cps=run(seq,initial,StopPolicy('risk'),max_extra=budget,grid=1,capture=True)
 X=pd.DataFrame([{'x_'+n:float(c.feature[i]) for i,n in enumerate(['keyframe_age','match_count','inlier_count','inlier_fraction','reprojection_rmse','past_validity','remaining_20_frame_fraction','remaining_episode_fraction','extra_budget_used','last_translation','last_rotation','cumulative_translation','cumulative_rotation','recent_inlier_fraction_mean','recent_inlier_fraction_trend','recent_rmse_mean','recent_rmse_trend','keyframe_rate','depth_mean','depth_cv','point_geometry_min_eigen_fraction','image_spread','current_failure_seconds_over_2','max_failure_seconds_over_2'])} for c in cps]);M=fit(train);dp,hp,rp=predict(M,X[FEATURES]);policies={'direct_gain':dp>.05,'direct_wait':(dp>.05)&(rp>.55),'hurdle_gain':hp>.05,'hurdle_wait':(hp>.05)&(rp>.55)};rows=[]
 for pname,mask in policies.items():
  ids=np.flatnonzero(mask);cp=None if not len(ids) else cps[int(ids[0])]
  if cp is None:delta=np.zeros(5);checkpoint=None
  else:
   _,zero=branch(seq,cp,False,grid=1);_,one=branch(seq,cp,True,grid=1);s0,_=score(seq,zero,refs,initial_failure=cp.failure_after);s1,_=score(seq,one,refs,initial_failure=cp.failure_after);delta=vector(s1)-vector(s0);checkpoint=int(cp.state.index)
  rows.append({'heldout':tag,'policy':pname,'checkpoint':checkpoint,'delta_qualified_seconds':float(delta[0]),'delta_quality_seconds':float(delta[1]),'delta_failure_seconds':float(delta[2]),'delta_longest_failure_seconds':float(delta[3]),'delta_registration_recorded_seconds':float(delta[4]),'eligible_checkpoints':len(cps),'frames':len(seq.features),'original_frames':original})
 release((seq,initial,refs));gc.collect();return tag,rows

def main():
 ap=argparse.ArgumentParser();ap.add_argument('--workers',type=int,default=3);ap.add_argument('--output',type=Path,default=ROOT/'results/v7_b');args=ap.parse_args();args.output.mkdir(parents=True,exist_ok=True);D=load_data();records=sorted(D.tag.unique());rows=[]
 with ProcessPoolExecutor(max_workers=min(args.workers,len(records))) as ex:
  fs={ex.submit(eval_record,r,D[D.tag!=r].copy(),120 if r in ('fr2_xyz','fr2_desk') else None):r for r in records}
  for f in as_completed(fs):tag,z=f.result();rows.extend(z);print(json.dumps({'b_v7_complete':tag}),flush=True)
 R=pd.DataFrame(rows);R.to_csv(args.output/'whole_route_loro.csv',index=False);S=R.groupby('policy').agg(records=('heldout','count'),actions=('checkpoint',lambda x:x.notna().sum()),mean_U=('delta_qualified_seconds','mean'),median_U=('delta_qualified_seconds','median'),positive=('delta_qualified_seconds',lambda x:(x>.05).sum()),negative=('delta_qualified_seconds',lambda x:(x<-.05).sum()),failure_increase=('delta_failure_seconds',lambda x:(x>1e-9).sum()),mean_cost=('delta_registration_recorded_seconds','mean')).reset_index();S.to_csv(args.output/'whole_route_summary.csv',index=False);(args.output/'completion.json').write_text(json.dumps({'records':records,'features':FEATURES,'removed_future_feature':'x_remaining_episode_fraction'},indent=2)+'\n');print(S.to_string(index=False))
if __name__=='__main__':main()
