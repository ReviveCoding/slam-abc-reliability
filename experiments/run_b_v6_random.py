#!/usr/bin/env python3
"""Collect deterministic random legal paired-intervention checkpoints for B v6."""
from __future__ import annotations
import argparse,csv,json,time,gc
from concurrent.futures import ProcessPoolExecutor,as_completed
from pathlib import Path
import sys
import numpy as np
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from experiments.run_b_v3 import rgbd_record,release
from slam_reliability.b_v3 import StopPolicy,run,branch,score,vector,FEATURE_NAMES,TARGET_NAMES,causal_wait_indices
HISTORY=['desk2','room','plant'];PROSPECTIVE=['fr1_teddy','fr2_xyz','fr2_desk']

def write_csv(path,rows):
 path=Path(path);path.parent.mkdir(parents=True,exist_ok=True)
 if not rows:path.write_text('');return
 fields=[];seen=set()
 for r in rows:
  for k in r:
   if k not in seen:seen.add(k);fields.append(k)
 with path.open('w',newline='') as f:
  w=csv.DictWriter(f,fieldnames=fields);w.writeheader();w.writerows(rows)

def collect(tag,out,limit=8,seed=20261127):
 use_v3=tag in PROSPECTIVE;name={'fr1_teddy':'rgbd_dataset_freiburg1_teddy','fr2_xyz':'rgbd_dataset_freiburg2_xyz','fr2_desk':'rgbd_dataset_freiburg2_desk'}.get(tag,tag);root=ROOT/('data_v2' if tag in HISTORY else 'data_v3')
 seq,initial,refs=rgbd_record(root,name,use_v3_reference=use_v3);original=len(seq.features)
 if tag in ('fr2_xyz','fr2_desk') and len(seq.features)>120:
  seq.features=seq.features[:120];refs=refs[:120];seq.match_cache.clear();seq.pose_cache.clear()
 budget=int(np.floor(.2*(len(seq.features)-initial-1)));tracker,events,cps=run(seq,initial,StopPolicy('risk'),max_extra=budget,grid=1,capture=True)
 existing_path=ROOT/'results'/'v5_b'/f'{tag}_labels.csv';existing=set()
 if existing_path.exists():
  import pandas as pd
  existing=set(pd.read_csv(existing_path).checkpoint.astype(int).tolist())
 eligible=[i for i,c in enumerate(cps) if int(c.state.index) not in existing]
 rng=np.random.default_rng(seed+sum(ord(x) for x in tag));take=min(limit,len(eligible));chosen=sorted(rng.choice(eligible,size=take,replace=False).tolist(),key=lambda i:cps[i].state.index)
 selected=[cps[i] for i in chosen];rows=[];now=[]
 for n,cp in enumerate(selected,1):
  t=time.perf_counter();_,zero=branch(seq,cp,False,grid=1);_,one=branch(seq,cp,True,grid=1)
  s0,_=score(seq,zero,refs,initial_failure=cp.failure_after);s1,_=score(seq,one,refs,initial_failure=cp.failure_after);delta=vector(s1)-vector(s0)
  row={'route':seq.name,'tag':tag,'split':'historical' if tag in HISTORY else 'prospective_replay','checkpoint':cp.state.index,'endpoint':len(seq.features)-1,'budget':budget,'budget_used':cp.state.extra_requests,'teacher_eligible':bool(cp.event['features'][0]*8>=4),'collection_rank':n,'collection_type':'random','elapsed_seconds':time.perf_counter()-t}
  for j,k in enumerate(FEATURE_NAMES):row['x_'+k]=float(cp.feature[j])
  for j,k in enumerate(TARGET_NAMES):row['delta_'+k]=float(delta[j]);row['zero_'+k]=float(vector(s0)[j]);row['one_'+k]=float(vector(s1)[j])
  rows.append(row);now.append(delta);print(json.dumps({'B_v6_random':tag,'branch':n,'selected':take}),flush=True)
 waits=causal_wait_indices([r['checkpoint'] for r in rows],[r['teacher_eligible'] for r in rows]) if rows else []
 for i,w in enumerate(waits):
  rows[i]['wait_checkpoint']=None if w<0 else rows[w]['checkpoint']
  for j,k in enumerate(TARGET_NAMES):
   wait=0. if w<0 else now[w][j];rows[i]['wait_'+k]=float(wait);rows[i]['direct_'+k]=float(now[i][j]-wait)
 write_csv(out/f'{tag}_random_labels.csv',rows);summary={'tag':tag,'selected':len(rows),'eligible_remaining':len(eligible),'positive_U':sum(r['delta_qualified_seconds']>.05 for r in rows),'negative_U':sum(r['delta_qualified_seconds']<-.05 for r in rows),'failure_effect':sum(abs(r['delta_failure_seconds'])>1e-9 for r in rows),'frames_used':len(seq.features),'original_frames':original};(out/f'{tag}_random_summary.json').write_text(json.dumps(summary,indent=2)+'\n');release((seq,initial,refs));gc.collect();return summary

def main():
 ap=argparse.ArgumentParser();ap.add_argument('--records',nargs='*',default=HISTORY+PROSPECTIVE);ap.add_argument('--limit',type=int,default=8);ap.add_argument('--workers',type=int,default=3);ap.add_argument('--output',type=Path,default=ROOT/'results'/'v6_b');args=ap.parse_args();args.output.mkdir(parents=True,exist_ok=True);res=[]
 with ProcessPoolExecutor(max_workers=min(args.workers,len(args.records))) as ex:
  fs={ex.submit(collect,r,args.output,args.limit):r for r in args.records}
  for f in as_completed(fs):res.append(f.result())
 (args.output/'random_collection.json').write_text(json.dumps(res,indent=2)+'\n');print(json.dumps(res),flush=True)
if __name__=='__main__':main()
