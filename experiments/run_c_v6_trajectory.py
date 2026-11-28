#!/usr/bin/env python3
"""Trajectory-chain diagnostic for selected C methods.

Relative poses are composed within contiguous segments with valid reference and
valid estimates.  Metrics are segment-relative, not loop-closed global SLAM ATE.
"""
from __future__ import annotations
import argparse,gzip,json,os,time
from concurrent.futures import ProcessPoolExecutor,as_completed
from pathlib import Path
import sys
import numpy as np
import pandas as pd
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from experiments.run_c_v3 import load_pairs,corrupt_pair,LABEL_SEEDS
from experiments.run_c_v6 import HISTORY,PROSPECTIVE,SAMPLERS,pair_path,cache_spec,load_models,correction_pixels
from slam_reliability.c_v5 import residuals_at_pose,hysteresis_refinement
from slam_reliability.c_v6 import robust_component_scale,adaptive_thresholds,hard_hysteresis_refinement
from slam_reliability.rgbd_backend import pose_error

METHODS=['no_correction','v5_hyst_half','scale_hard_half','primary_ransac','legacy_contrast']

def read_trace(path):
 out={}
 with gzip.open(path,'rt') as f:
  for line in f:
   r=json.loads(line);out[r['pose_key']]=r
 return out

def load_cache(tag):
 split,prefix,base_method,base_strength=cache_spec(tag);root=ROOT/'results'/'v3_c';d=pd.read_csv(root/f'{prefix}_metrics.csv');poses=np.load(root/f'{prefix}_poses.npz')['poses'];tr=read_trace(root/f'{prefix}_traces.jsonl.gz')
 idx={}
 for r in d.itertuples():
  if r.method not in [base_method,'functional_nominal_alpha1','legacy_contrast_raw']:continue
  pose=None if not bool(r.pose_valid) else poses[int(r.pose_array_index)]
  mask=np.zeros(int(r.matches),bool);mask[np.asarray(tr[r.pose_key]['inlier_ids'],int)]=True
  idx[(int(r.pair),int(r.label_seed),int(r.sampler_seed),str(r.method),float(r.strength))]=(pose,mask)
 return split,idx,base_method,base_strength

def compose_metrics(relative,refs):
 rows=[];T=np.eye(4);G=np.eye(4);seg=0;steps=0;fail=0
 for i,(p,r) in enumerate(zip(relative,refs)):
  if p is None or r is None or not np.isfinite(r).all():
   if p is None:fail+=1
   T=np.eye(4);G=np.eye(4);seg+=1;steps=0;continue
  T=T@p;G=G@r;steps+=1;e=pose_error(T,G)
  rows.append({'step':i,'segment':seg,'segment_step':steps,'translation_error_m':float(np.linalg.norm(e[:3])),'rotation_error_deg':float(np.rad2deg(np.linalg.norm(e[3:])))})
 if not rows:return {'frames':0,'failures':fail,'translation_rmse_m':np.nan,'rotation_rmse_deg':np.nan,'max_translation_m':np.nan,'max_rotation_deg':np.nan},rows
 d=pd.DataFrame(rows)
 return {'frames':len(d),'failures':fail,'translation_rmse_m':float(np.sqrt(np.mean(d.translation_error_m**2))),'rotation_rmse_deg':float(np.sqrt(np.mean(d.rotation_error_deg**2))),'max_translation_m':float(d.translation_error_m.max()),'max_rotation_deg':float(d.rotation_error_deg.max()),'segments':int(d.segment.nunique())},rows

def process_record(tag):
 os.environ['OPENBLAS_NUM_THREADS']='1';os.environ['OMP_NUM_THREADS']='1'
 split,idx,base_method,base_strength=load_cache(tag);pairs=sorted(load_pairs(pair_path(tag)),key=lambda x:int(x['index']));models=load_models();summ=[];frame_rows=[]
 for seed in LABEL_SEEDS:
  model=models[seed]
  for sampler in SAMPLERS:
   rel={m:[] for m in METHODS};refs=[]
   for pair in pairs:
    key=(int(pair['index']),int(seed),int(sampler));bpose,bmask=idx[key+(base_method,float(base_strength))];refs.append(pair['reference'])
    rel['no_correction'].append(bpose)
    pr=idx.get(key+('functional_nominal_alpha1',1.));rel['primary_ransac'].append(None if pr is None else pr[0])
    lc=idx.get(key+('legacy_contrast_raw',1.));rel['legacy_contrast'].append(None if lc is None else lc[0])
    if bpose is None:
     rel['v5_hyst_half'].append(None);rel['scale_hard_half'].append(None);continue
    corr=correction_pixels(pair,model,.5);p,_,_=hysteresis_refinement(pair['points'],corr,bpose,bmask,tau_in=3.,tau_out=4.);rel['v5_hyst_half'].append(p)
    injected=corrupt_pair(pair,1.);scale=robust_component_scale(residuals_at_pose(pair['points'],injected,bpose),bmask);tin,tout=adaptive_thresholds(scale,3.,4.);p,_,_=hard_hysteresis_refinement(pair['points'],corr,bpose,bmask,tau_in=tin,tau_out=tout);rel['scale_hard_half'].append(p)
   for method in METHODS:
    metric,frames=compose_metrics(rel[method],refs);metric.update({'sequence':tag,'split':split,'label_seed':seed,'sampler_seed':sampler,'method':method});summ.append(metric)
    for r in frames:r.update({'sequence':tag,'label_seed':seed,'sampler_seed':sampler,'method':method});frame_rows.extend(frames)
 return tag,summ,frame_rows

def main():
 ap=argparse.ArgumentParser();ap.add_argument('--records',nargs='*',default=HISTORY+PROSPECTIVE);ap.add_argument('--workers',type=int,default=6);ap.add_argument('--output',type=Path,default=ROOT/'results'/'v6_c_trajectory');args=ap.parse_args();args.output.mkdir(parents=True,exist_ok=True);S=[];F=[]
 with ProcessPoolExecutor(max_workers=min(args.workers,len(args.records))) as ex:
  fs={ex.submit(process_record,r):r for r in args.records}
  for f in as_completed(fs):
   tag,s,fr=f.result();S.extend(s);F.extend(fr);print(json.dumps({'trajectory_complete':tag,'summaries':len(s)}),flush=True)
 pd.DataFrame(S).to_csv(args.output/'trajectory_summary_runs.csv',index=False);pd.DataFrame(F).to_csv(args.output/'trajectory_frames.csv',index=False)
 d=pd.DataFrame(S);agg=d.groupby(['sequence','method']).agg(translation_rmse_m=('translation_rmse_m','mean'),rotation_rmse_deg=('rotation_rmse_deg','mean'),max_translation_m=('max_translation_m','mean'),max_rotation_deg=('max_rotation_deg','mean'),failures=('failures','mean'),frames=('frames','mean')).reset_index();agg.to_csv(args.output/'trajectory_summary.csv',index=False)
 (args.output/'completion.json').write_text(json.dumps({'records':args.records,'methods':METHODS,'segment_relative':True},indent=2)+'\n');print(agg.to_string(index=False))
if __name__=='__main__':main()
