#!/usr/bin/env python3
"""Fast evaluation of scale-adaptive hard hysteresis candidates."""
from __future__ import annotations
import argparse, gzip, json, os, time
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path
import sys
import numpy as np
import pandas as pd
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from experiments.run_c_v3 import load_pairs, corrupt_pair, LABEL_SEEDS
from experiments.run_c_v6 import HISTORY,PROSPECTIVE,SAMPLERS,pair_path,cache_spec,load_models,correction_pixels,pose_loss,result_row,write_csv,write_json,aggregate
from slam_reliability.c_v5 import residuals_at_pose
from slam_reliability.c_v6 import robust_component_scale,adaptive_thresholds,hard_hysteresis_refinement

METHODS=['scale_hard_30_40_a05','scale_hard_30_40_a075']

def read_trace(path):
 out={}
 with gzip.open(path,'rt') as f:
  for line in f:
   r=json.loads(line);out[r['pose_key']]=r
 return out

def load_index(tag):
 split,prefix,method,strength=cache_spec(tag);root=ROOT/'results'/'v3_c'
 d=pd.read_csv(root/f'{prefix}_metrics.csv')
 d=d[(d.method==method)&np.isclose(d.strength.astype(float),strength)]
 poses=np.load(root/f'{prefix}_poses.npz')['poses'];traces=read_trace(root/f'{prefix}_traces.jsonl.gz')
 idx={}
 for r in d.itertuples():
  pose=None if not bool(r.pose_valid) else poses[int(r.pose_array_index)]
  tr=traces[r.pose_key];mask=np.zeros(int(r.matches),bool);mask[np.asarray(tr['inlier_ids'],int)]=True
  info={'valid':bool(r.pose_valid),'selected_hypothesis':int(r.selected_hypothesis),'inliers':int(r.inliers),'seconds':float(r.pnp_seconds),'online_one_candidate_seconds':float(getattr(r,'online_one_candidate_seconds',r.pnp_seconds))}
  idx[(int(r.pair),int(r.label_seed),int(r.sampler_seed))]=(pose,mask,info)
 return split,idx

def process_record(tag):
 os.environ['OPENBLAS_NUM_THREADS']='1';os.environ['OMP_NUM_THREADS']='1'
 split,index=load_index(tag);pairs=sorted(load_pairs(pair_path(tag)),key=lambda x:int(x['index']));models=load_models();rows=[]
 for n,pair in enumerate(pairs,1):
  injected=corrupt_pair(pair,1.)
  for sampler in SAMPLERS:
   for seed in LABEL_SEEDS:
    bpose,bmask,binfo=index[(int(pair['index']),int(seed),int(sampler))]
    base_loss,_,_=pose_loss(bpose,pair['reference']);base_sec=float(binfo['online_one_candidate_seconds'])
    rows.append(result_row(tag,split,pair,seed,sampler,'no_correction',0.,bpose,bmask,binfo,base_loss,base_sec))
    if bpose is None:
     for m in METHODS:rows.append(result_row(tag,split,pair,seed,sampler,m,0.,None,None,{'failure_reason':'invalid_baseline'},base_loss,base_sec))
     continue
    scale=robust_component_scale(residuals_at_pose(pair['points'],injected,bpose),bmask);tin,tout=adaptive_thresholds(scale,3.,4.);model=models[seed]
    for alpha,method in ((.5,METHODS[0]),(.75,METHODS[1])):
     corr=correction_pixels(pair,model,alpha);t=time.perf_counter();pose,mask,info=hard_hysteresis_refinement(pair['points'],corr,bpose,bmask,tau_in=tin,tau_out=tout);sec=time.perf_counter()-t
     rows.append(result_row(tag,split,pair,seed,sampler,method,alpha,pose,mask,info,base_loss,base_sec+sec,raw_scale=scale,tau_in=tin,tau_out=tout))
  if n%48==0: print(json.dumps({'scale_v6':tag,'pairs':n,'total':len(pairs)}),flush=True)
 return tag,rows

def main():
 ap=argparse.ArgumentParser();ap.add_argument('--records',nargs='*',default=HISTORY+PROSPECTIVE);ap.add_argument('--workers',type=int,default=6);ap.add_argument('--output',type=Path,default=ROOT/'results'/'v6_c_scale');args=ap.parse_args();args.output.mkdir(parents=True,exist_ok=True);allrows=[]
 with ProcessPoolExecutor(max_workers=min(args.workers,len(args.records))) as ex:
  fs={ex.submit(process_record,r):r for r in args.records}
  for f in as_completed(fs):
   tag,rows=f.result();write_csv(args.output/f'{tag}_rows.csv',rows);allrows.extend(rows);print(json.dumps({'scale_v6_complete':tag,'rows':len(rows)}),flush=True)
 raw,pair,summary=aggregate(allrows);raw.to_csv(args.output/'all_rows.csv',index=False);pair.to_csv(args.output/'pair_metrics.csv',index=False);summary.to_csv(args.output/'summary.csv',index=False);write_json(args.output/'completion.json',{'records':args.records,'rows':len(raw),'methods':METHODS})
if __name__=='__main__':main()
