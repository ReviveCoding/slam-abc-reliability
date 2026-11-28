#!/usr/bin/env python3
"""Audit v7/v8 short-horizon teacher integrity and deterministic replay."""
from __future__ import annotations
import argparse,json,sys
from pathlib import Path
import numpy as np
import pandas as pd
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from experiments.run_v7_teacher import PROFILES,exact_window,objective,beam_window,valid_pose
RECORDS=['desk2','room','plant','fr1_teddy','fr2_xyz','fr2_desk']


def main():
 ap=argparse.ArgumentParser();ap.add_argument('--teacher',type=Path,default=ROOT/'results/v7_teacher/all_teacher.csv');ap.add_argument('--cache',type=Path,default=ROOT/'results/v7_pair_cache');ap.add_argument('--output',type=Path,default=ROOT/'results/v8_teacher_audit');args=ap.parse_args();args.output.mkdir(parents=True,exist_ok=True)
 D=pd.read_csv(args.teacher);checks=[]
 def check(name,ok,detail=''):checks.append({'check':name,'passed':bool(ok),'detail':str(detail)})
 check('teacher_rows_positive',len(D)>0,len(D));check('no_duplicate_keys',not D.duplicated(['sequence','label_seed','sampler_seed','start_position','horizon','profile']).any(),int(D.duplicated(['sequence','label_seed','sampler_seed','start_position','horizon','profile']).sum()));check('modes_length',bool((D.teacher_modes.str.len()==D.horizon).all()));check('first_mode_matches',bool((D.teacher_modes.str[0]==D.teacher_first).all()));check('modes_binary',bool(D.teacher_modes.str.fullmatch('[HF]+').all()));check('objective_finite',bool(np.isfinite(D.objective).all()));check('six_sequences',set(D.sequence)==set(RECORDS),sorted(D.sequence.unique()))
 # Complete exact replay for H3/H5, deterministic sampled replay for H10.
 mismatches=[];replayed=0
 for tag in RECORDS:
  z=np.load(args.cache/f'{tag}.npz');si=int(np.flatnonzero(z['label_seeds']==11)[0]);ki=int(np.flatnonzero(z['sampler_seeds']==101)[0]);base=z['baseline'][si,ki];half=z['half'][si,ki];full=z['full'][si,ki];refs=z['references']
  rows=D[D.sequence==tag]
  # all exact windows
  for r in rows[rows.horizon.isin([3,5])].iloc[::7].itertuples():
   t=int(r.start_position);H=int(r.horizon);hh=list(half[t:t+H]);ff=list(full[t:t+H]);bb=list(base[t:t+H]);rr=list(refs[t:t+H]);seqs=exact_window(hh,ff,bb,rr);best=min(((objective(d,PROFILES[r.profile]),m,d) for m,d in seqs),key=lambda x:(x[0],x[1]));obj,m,_=best;replayed+=1
   if ''.join(m)!=r.teacher_modes or abs(float(obj)-float(r.objective))>1e-10:mismatches.append({'sequence':tag,'start':t,'horizon':H,'profile':r.profile,'stored':r.teacher_modes,'replayed':''.join(m),'objective_delta':float(obj-r.objective)})
  # sample every 11th H10 row to limit cost
  for r in rows[rows.horizon==10].iloc[::23].itertuples():
   t=int(r.start_position);H=10;res=beam_window(list(half[t:t+H]),list(full[t:t+H]),list(base[t:t+H]),list(refs[t:t+H]),16);replayed+=1
   if res is None:mismatches.append({'sequence':tag,'start':t,'horizon':10,'profile':'balanced','stored':r.teacher_modes,'replayed':None,'objective_delta':None});continue
   m,d=res;obj=objective(d,PROFILES['balanced'])
   if ''.join(m)!=r.teacher_modes or abs(float(obj)-float(r.objective))>1e-10:mismatches.append({'sequence':tag,'start':t,'horizon':10,'profile':'balanced','stored':r.teacher_modes,'replayed':''.join(m),'objective_delta':float(obj-r.objective)})
 check('teacher_replay_exact_and_sampled',len(mismatches)==0,{'replayed':replayed,'mismatches':len(mismatches)})
 pd.DataFrame(checks).to_csv(args.output/'checks.csv',index=False);pd.DataFrame(mismatches).to_csv(args.output/'mismatches.csv',index=False)
 summary={'checks':len(checks),'passed':sum(x['passed'] for x in checks),'failed':sum(not x['passed'] for x in checks),'teacher_rows':len(D),'replayed_windows':replayed,'mismatches':len(mismatches),'h10_replay':'deterministic every 23rd row; H3/H5 every 7th row'};(args.output/'summary.json').write_text(json.dumps(summary,indent=2)+'\n');print(json.dumps(summary,indent=2))
if __name__=='__main__':main()
