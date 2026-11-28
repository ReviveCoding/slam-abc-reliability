#!/usr/bin/env python3
"""Fast generation of exact H=3/5 and beam H=10 Half/Full teachers."""
from __future__ import annotations
import argparse,json,sys
from concurrent.futures import ProcessPoolExecutor,as_completed
from itertools import product
from pathlib import Path
import numpy as np
import pandas as pd
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from slam_reliability.c_v7 import valid_pose

RECORDS=['desk2','room','plant','fr1_teddy','fr2_xyz','fr2_desk']
PROFILES={
 'reliability':dict(pair_weight=.7,trajectory_weight=.3,switch_penalty=.02,full_penalty=.005),
 'balanced':dict(pair_weight=.5,trajectory_weight=.5,switch_penalty=.015,full_penalty=.005),
 'drift':dict(pair_weight=.25,trajectory_weight=.75,switch_penalty=.01,full_penalty=.002),
}
SEVERE=.001


def rot_angle(R):
 c=np.clip((np.trace(R)-1.)*.5,-1.,1.);return float(np.arccos(c))

def loss_fast(P,R):
 if not valid_pose(P) or not valid_pose(R):return 1.
 dt=P[:3,3]-R[:3,3];a=rot_angle(P[:3,:3].T@R[:3,:3]);return float(dt@dt+.1*a*a)

def seq_metrics(modes,half,full,base,refs):
 E=np.eye(4);G=np.eye(4);pair=[];basepair=[];traj=[];basetraj=[];Eb=np.eye(4)
 for m,h,f,b,r in zip(modes,half,full,base,refs):
  p=f if m=='F' else h
  if not valid_pose(p) or not valid_pose(b) or not valid_pose(r):return None
  pl=loss_fast(p,r);bl=loss_fast(b,r)
  if pl-bl>SEVERE:return None
  pair.append(pl);basepair.append(bl);E=E@p;Eb=Eb@b;G=G@r;traj.append(loss_fast(E,G));basetraj.append(loss_fast(Eb,G))
 pair=np.asarray(pair);basepair=np.asarray(basepair);traj=np.asarray(traj);basetraj=np.asarray(basetraj)
 return {'pair_ratio':float(np.mean(pair/np.maximum(basepair,1e-9))),'trajectory_ratio':float(np.mean(traj/np.maximum(basetraj,1e-9))),'switches':sum(a!=b for a,b in zip(modes[:-1],modes[1:])),'fulls':sum(m=='F' for m in modes),'pair_mean':float(pair.mean()),'trajectory_mean':float(traj.mean())}

def objective(d,p):return p['pair_weight']*d['pair_ratio']+p['trajectory_weight']*d['trajectory_ratio']+p['switch_penalty']*d['switches']+p['full_penalty']*d['fulls']

def exact_window(half,full,base,refs):
 out=[]
 for modes in product(('H','F'),repeat=len(refs)):
  d=seq_metrics(modes,half,full,base,refs)
  if d is not None:out.append((modes,d))
 return out

def beam_window(half,full,base,refs,width=16):
 p=PROFILES['balanced'];beams=[(0.,tuple(),np.eye(4),np.eye(4),np.eye(4),0.,0.,0.,0.,0,0)]
 # fields score,modes,E,Eb,G,pair_sum,basepair_sum,traj_ratio_sum,pair_ratio_sum,fulls,switches
 for t,(h,f,b,r) in enumerate(zip(half,full,base,refs)):
  cand=[]
  for _,modes,E,Eb,G,ps,bps,trs,prs,fulls,switches in beams:
   for mode,pose in (('H',h),('F',f)):
    if not valid_pose(pose) or not valid_pose(b) or not valid_pose(r):continue
    pl=loss_fast(pose,r);bl=loss_fast(b,r)
    if pl-bl>SEVERE:continue
    En=E@pose;Ebn=Eb@b;Gn=G@r;tl=loss_fast(En,Gn);btl=loss_fast(Ebn,Gn)
    n=t+1;nprs=prs+pl/max(bl,1e-9);ntrs=trs+tl/max(btl,1e-9);nfull=fulls+(mode=='F');nsw=switches+(len(modes)>0 and modes[-1]!=mode)
    score=p['pair_weight']*(nprs/n)+p['trajectory_weight']*(ntrs/n)+p['switch_penalty']*nsw+p['full_penalty']*nfull
    cand.append((score,modes+(mode,),En,Ebn,Gn,ps+pl,bps+bl,ntrs,nprs,nfull,nsw))
  cand.sort(key=lambda x:(x[0],x[1]));beams=cand[:width]
  if not beams:return None
 best=beams[0];return best[1],{'pair_ratio':best[8]/len(refs),'trajectory_ratio':best[7]/len(refs),'switches':best[10],'fulls':best[9],'pair_mean':best[5]/len(refs),'trajectory_mean':np.nan}

def process_record(cache,tag,horizons,profiles,width,seed_value=11,sampler_value=101):
 a=np.load(cache/f'{tag}.npz');base=a['baseline'];half=a['half'];full=a['full'];refs=a['references'];pairs=a['pair_ids'];seeds=a['label_seeds'];samplers=a['sampler_seeds'];rows=[]
 si=int(np.flatnonzero(seeds==seed_value)[0]);ki=int(np.flatnonzero(samplers==sampler_value)[0]);seed=seeds[si];sampler=samplers[ki]
 valid=np.array([valid_pose(x) for x in base[si,ki]])&np.array([valid_pose(x) for x in half[si,ki]])&np.array([valid_pose(x) for x in full[si,ki]])&np.array([valid_pose(x) for x in refs])
 for H in horizons:
  for t in range(len(pairs)-H+1):
   if not valid[t:t+H].all():continue
   hh=list(half[si,ki,t:t+H]);ff=list(full[si,ki,t:t+H]);bb=list(base[si,ki,t:t+H]);rr=list(refs[t:t+H])
   if H<=5:
    seqs=exact_window(hh,ff,bb,rr)
    for pname in profiles:
     best=min(((objective(d,PROFILES[pname]),m,d) for m,d in seqs),key=lambda x:(x[0],x[1]))
     obj,m,d=best;rows.append({'sequence':tag,'label_seed':int(seed),'sampler_seed':int(sampler),'start_position':t,'start_pair':int(pairs[t]),'horizon':H,'profile':pname,'teacher_first':m[0],'teacher_modes':''.join(m),'objective':obj,**d})
   else:
    res=beam_window(hh,ff,bb,rr,width)
    if res is not None:
     m,d=res;rows.append({'sequence':tag,'label_seed':int(seed),'sampler_seed':int(sampler),'start_position':t,'start_pair':int(pairs[t]),'horizon':H,'profile':'balanced','teacher_first':m[0],'teacher_modes':''.join(m),'objective':objective(d,PROFILES['balanced']),**d})
 return tag,pd.DataFrame(rows)

def main():
 ap=argparse.ArgumentParser();ap.add_argument('--records',nargs='*',default=RECORDS);ap.add_argument('--horizons',nargs='*',type=int,default=[3,5,10]);ap.add_argument('--profiles',nargs='*',default=list(PROFILES));ap.add_argument('--beam-width',type=int,default=16);ap.add_argument('--workers',type=int,default=6);ap.add_argument('--seed',type=int,default=11);ap.add_argument('--sampler',type=int,default=101);ap.add_argument('--cache',type=Path,default=ROOT/'results/v7_pair_cache');ap.add_argument('--output',type=Path,default=ROOT/'results/v7_teacher');args=ap.parse_args();args.output.mkdir(parents=True,exist_ok=True)
 dfs=[]
 with ProcessPoolExecutor(max_workers=min(args.workers,len(args.records))) as ex:
  fs={ex.submit(process_record,args.cache,r,args.horizons,args.profiles,args.beam_width,args.seed,args.sampler):r for r in args.records}
  for f in as_completed(fs):tag,d=f.result();d.to_csv(args.output/f'{tag}_teacher.csv',index=False);dfs.append(d);print(json.dumps({'v7_teacher_complete':tag,'rows':len(d)}),flush=True)
 D=pd.concat(dfs,ignore_index=True);D.to_csv(args.output/'all_teacher.csv',index=False);D.groupby(['sequence','horizon','profile','teacher_first'],as_index=False).size().to_csv(args.output/'teacher_counts.csv',index=False);D.groupby(['sequence','horizon','profile'],as_index=False).agg(labels=('teacher_first','count'),full_fraction=('teacher_first',lambda x:float(np.mean(x=='F'))),mean_objective=('objective','mean'),mean_pair_ratio=('pair_ratio','mean'),mean_trajectory_ratio=('trajectory_ratio','mean'),mean_switches=('switches','mean'),mean_fulls=('fulls','mean')).to_csv(args.output/'teacher_summary.csv',index=False)
 c={'records':args.records,'horizons':args.horizons,'profiles_exact':args.profiles,'profile_h10':'balanced','rows':len(D),'beam_width':args.beam_width,'canonical_seed':args.seed,'canonical_sampler':args.sampler};(args.output/'completion.json').write_text(json.dumps(c,indent=2)+'\n');print(json.dumps(c,indent=2))
if __name__=='__main__':main()
