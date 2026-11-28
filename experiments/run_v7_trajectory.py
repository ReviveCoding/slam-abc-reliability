#!/usr/bin/env python3
"""Regenerate complete frame-level trajectories and evaluate v7 dual-mode policies."""
from __future__ import annotations

import argparse, json, sys
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path

import numpy as np
import pandas as pd

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from slam_reliability.c_v7 import DualModeConfig, pose_loss, run_dual_mode, valid_pose
from slam_reliability.rgbd_backend import pose_error

RECORDS=['desk2','room','plant','fr1_teddy','fr2_xyz','fr2_desk']
PROFILES={
    'dual_conservative':DualModeConfig('conservative',.0103,np.deg2rad(.218),0.,3,2,.8),
    'dual_balanced':DualModeConfig('balanced',.0070,np.deg2rad(.262),.9,3,2,.8),
    'dual_gain':DualModeConfig('gain',.0070,np.deg2rad(.287),0.,3,2,.8),
}
METHODS=['no_correction','half','full']+list(PROFILES)


def load_record(cache_root,tag):
    a=np.load(cache_root/f'{tag}.npz')
    return {k:a[k] for k in a.files}


def compose(relative,refs,modes=None,diagnostics=None):
    T=np.eye(4);G=np.eye(4);seg=0;segstep=0;fail=0;rows=[]
    for i,(p,r) in enumerate(zip(relative,refs)):
        if not valid_pose(p) or not valid_pose(r):
            if not valid_pose(p): fail+=1
            T=np.eye(4);G=np.eye(4);seg+=1;segstep=0
            continue
        T=T@p;G=G@r;segstep+=1;e=pose_error(T,G)
        row={'step':i,'segment':seg,'segment_step':segstep,'translation_error_m':float(np.linalg.norm(e[:3])),'rotation_error_deg':float(np.rad2deg(np.linalg.norm(e[3:])))}
        if modes is not None:row['mode']=modes[i]
        if diagnostics is not None:row.update({k:v for k,v in diagnostics[i].items() if k!='step'})
        rows.append(row)
    if not rows:
        return {'frames':0,'failures':fail,'segments':0,'translation_rmse_m':np.nan,'rotation_rmse_deg':np.nan,'max_translation_m':np.nan,'max_rotation_deg':np.nan},rows
    d=pd.DataFrame(rows)
    return {'frames':len(d),'failures':fail,'segments':int(d.segment.nunique()),'translation_rmse_m':float(np.sqrt(np.mean(d.translation_error_m**2))),'rotation_rmse_deg':float(np.sqrt(np.mean(d.rotation_error_deg**2))),'max_translation_m':float(d.translation_error_m.max()),'max_rotation_deg':float(d.rotation_error_deg.max())},rows


def process_record(cache_root,tag):
    z=load_record(cache_root,tag);base=z['baseline'];half=z['half'];full=z['full'];refs=z['references'];pair_ids=z['pair_ids'];seeds=z['label_seeds'];samplers=z['sampler_seeds']
    frame_rows=[];run_rows=[];raw_pair=[]
    for si,seed in enumerate(seeds):
      for ki,sampler in enumerate(samplers):
        candidates={'no_correction':list(base[si,ki]),'half':list(half[si,ki]),'full':list(full[si,ki])};mode_data={}
        for name,cfg in PROFILES.items():
            poses,modes,diag,state=run_dual_mode(list(half[si,ki]),list(full[si,ki]),cfg)
            candidates[name]=poses;mode_data[name]=(modes,diag,state)
        for method,poses in candidates.items():
            modes=diag=None;switches=0
            if method in mode_data:
                modes,diag,state=mode_data[method];switches=state.switches
            metric,frames=compose(poses,refs,modes,diag)
            metric.update({'sequence':tag,'label_seed':int(seed),'sampler_seed':int(sampler),'method':method,'mode_switches':int(switches),'full_fraction':float(np.mean(np.asarray(modes)=='F')) if modes is not None else (1. if method=='full' else 0.)})
            run_rows.append(metric)
            for row in frames:
                row.update({'sequence':tag,'label_seed':int(seed),'sampler_seed':int(sampler),'method':method})
            frame_rows.extend(frames)
            for pi,(p,r) in enumerate(zip(poses,refs)):
                bl=pose_loss(base[si,ki,pi],r);pl=pose_loss(p,r);raw_pair.append({'sequence':tag,'pair':int(pair_ids[pi]),'pair_position':pi,'label_seed':int(seed),'sampler_seed':int(sampler),'method':method,'pose_valid':valid_pose(p),'reference_valid':valid_pose(r),'pose_loss':pl,'baseline_loss':bl,'gain':bl-pl,'harm':pl>bl+1e-12,'severe':pl>bl+.001,'mode':None if modes is None else modes[pi]})
    return tag,run_rows,frame_rows,raw_pair


def aggregate_pair(raw):
    d=pd.DataFrame(raw)
    p=d[d.reference_valid].groupby(['sequence','method','pair'],as_index=False).agg(pair_loss=('pose_loss','mean'),pair_base=('baseline_loss','mean'),pair_gain=('gain','mean'),valid_fraction=('pose_valid','mean'),full_fraction=('mode',lambda s:float(np.mean(s=='F')) if s.notna().any() else np.nan))
    p['pair_harm']=p.pair_gain< -1e-12;p['pair_severe']=p.pair_gain<-.001
    s=p.groupby(['sequence','method'],as_index=False).agg(physical_pairs=('pair','count'),mean_pair_loss=('pair_loss','mean'),baseline_mean_loss=('pair_base','mean'),gain_sum=('pair_gain','sum'),base_sum=('pair_base','sum'),pair_harm=('pair_harm','mean'),pair_severe=('pair_severe','mean'),pose_valid=('valid_fraction','mean'),full_fraction=('full_fraction','mean'))
    s['loss_reduction_fraction']=s.gain_sum/np.maximum(s.base_sum,1e-30)
    return p,s


def main():
    ap=argparse.ArgumentParser();ap.add_argument('--records',nargs='*',default=RECORDS);ap.add_argument('--workers',type=int,default=6);ap.add_argument('--cache',type=Path,default=ROOT/'results'/'v7_pair_cache');ap.add_argument('--output',type=Path,default=ROOT/'results'/'v7_trajectory');args=ap.parse_args();args.output.mkdir(parents=True,exist_ok=True)
    runs=[];frames=[];pairs=[]
    with ProcessPoolExecutor(max_workers=min(args.workers,len(args.records))) as ex:
      fs={ex.submit(process_record,args.cache,r):r for r in args.records}
      for f in as_completed(fs):
        tag,rr,ff,pp=f.result();runs.extend(rr);frames.extend(ff);pairs.extend(pp);print(json.dumps({'v7_trajectory_complete':tag,'runs':len(rr),'frames':len(ff)}),flush=True)
    R=pd.DataFrame(runs);F=pd.DataFrame(frames);Praw=pd.DataFrame(pairs)
    R.to_csv(args.output/'trajectory_summary_runs.csv',index=False);F.to_csv(args.output/'trajectory_frames.csv',index=False);Praw.to_csv(args.output/'pair_rows.csv',index=False)
    agg=R.groupby(['sequence','method'],as_index=False).agg(translation_rmse_m=('translation_rmse_m','mean'),rotation_rmse_deg=('rotation_rmse_deg','mean'),max_translation_m=('max_translation_m','mean'),max_rotation_deg=('max_rotation_deg','mean'),failures=('failures','mean'),frames=('frames','mean'),mode_switches=('mode_switches','mean'),full_fraction=('full_fraction','mean'))
    agg.to_csv(args.output/'trajectory_summary.csv',index=False)
    pair,summary=aggregate_pair(pairs);pair.to_csv(args.output/'pair_metrics.csv',index=False);summary.to_csv(args.output/'pair_summary.csv',index=False)
    expected_groups=len(args.records)*len(METHODS)*6
    complete={'records':args.records,'methods':METHODS,'profiles':{k:vars(v) for k,v in PROFILES.items()},'trajectory_run_groups':len(R),'expected_run_groups':expected_groups,'frame_rows':len(F),'pair_rows':len(Praw),'duplicate_frame_rows':int(F.duplicated().sum()),'sequence_count':int(F.sequence.nunique())}
    (args.output/'completion.json').write_text(json.dumps(complete,indent=2)+'\n')
    print(json.dumps(complete,indent=2))

if __name__=='__main__':main()
