#!/usr/bin/env python3
"""Build a common v7 cache for baseline, half-hysteresis and full RANSAC endpoints."""
from __future__ import annotations

import argparse
from concurrent.futures import ProcessPoolExecutor, as_completed
import gzip, json, os, sys, time
from pathlib import Path

import numpy as np
import pandas as pd

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))

from experiments.run_c_v3 import load_pairs, corrupt_pair, LABEL_SEEDS
from experiments.run_c_v6 import HISTORY, PROSPECTIVE, SAMPLERS, pair_path, cache_spec, load_models, correction_pixels
from slam_reliability.c_v5 import hysteresis_refinement, residuals_at_pose, inlier_jaccard
from slam_reliability.c_v7 import pose_difference, valid_pose
from slam_reliability.rgbd_backend import pose_error


def read_trace(path):
    out={}
    with gzip.open(path,'rt') as f:
        for line in f:
            r=json.loads(line);out[r['pose_key']]=r
    return out


def load_cached_endpoints(tag):
    split,prefix,base_method,base_strength=cache_spec(tag)
    root=ROOT/'results'/'v3_c'
    metrics=pd.read_csv(root/f'{prefix}_metrics.csv')
    poses=np.load(root/f'{prefix}_poses.npz')['poses']
    traces=read_trace(root/f'{prefix}_traces.jsonl.gz')
    idx={}
    for r in metrics.itertuples():
        if r.method not in (base_method,'functional_nominal_alpha1'):
            continue
        pose=None if not bool(r.pose_valid) else poses[int(r.pose_array_index)]
        mask=np.zeros(int(r.matches),dtype=bool)
        mask[np.asarray(traces[r.pose_key]['inlier_ids'],dtype=int)]=True
        idx[(int(r.pair),int(r.label_seed),int(r.sampler_seed),str(r.method),float(r.strength))]={
            'pose':pose,
            'mask':mask,
            'inliers':int(r.inliers),
            'hypothesis':int(r.selected_hypothesis),
            'pnp_seconds':float(r.pnp_seconds),
            'matches':int(r.matches),
            'pose_key':str(r.pose_key),
        }
    return split,idx,base_method,float(base_strength)


def _pose_array_or_nan(p):
    return np.full((4,4),np.nan) if p is None else np.asarray(p,float)


def process_record(tag):
    os.environ['OPENBLAS_NUM_THREADS']='1';os.environ['OMP_NUM_THREADS']='1';os.environ['MKL_NUM_THREADS']='1'
    split,idx,base_method,base_strength=load_cached_endpoints(tag)
    pairs=sorted(load_pairs(pair_path(tag)),key=lambda x:int(x['index']))
    models=load_models()
    n=len(pairs); ns=len(LABEL_SEEDS); nk=len(SAMPLERS)
    baseline=np.full((ns,nk,n,4,4),np.nan)
    half=np.full_like(baseline,np.nan);full=np.full_like(baseline,np.nan)
    refs=np.stack([np.asarray(p['reference'],float) for p in pairs])
    pair_ids=np.asarray([int(p['index']) for p in pairs],dtype=np.int64)
    rows=[]
    for pi,pair in enumerate(pairs):
        injected=corrupt_pair(pair,1.)
        points=np.asarray(pair['points'],float)
        source=np.asarray(pair['source_pixels'],float)
        depth=np.linalg.norm(points,axis=1)
        source_center=source-source.mean(axis=0,keepdims=True)
        spread=float(np.sqrt(np.mean(np.sum(source_center**2,axis=1))))
        for si,seed in enumerate(LABEL_SEEDS):
            model=models[seed]
            corr=correction_pixels(pair,model,.5)
            correction=injected-corr
            cmean=float(np.mean(np.linalg.norm(correction,axis=1)))
            cmax=float(np.max(np.linalg.norm(correction,axis=1)))
            for ki,sampler in enumerate(SAMPLERS):
                key=(int(pair['index']),int(seed),int(sampler))
                b=idx[key+(base_method,base_strength)]
                f=idx.get(key+('functional_nominal_alpha1',1.0))
                bpose,bmask=b['pose'],b['mask']
                fpose=None if f is None else f['pose']
                baseline[si,ki,pi]=_pose_array_or_nan(bpose)
                full[si,ki,pi]=_pose_array_or_nan(fpose)
                started=time.perf_counter()
                if bpose is None:
                    hpose,hmask,hinfo=None,np.zeros(len(points),bool),{'valid':False,'failure_reason':'invalid_baseline'}
                else:
                    hpose,hmask,hinfo=hysteresis_refinement(points,corr,bpose,bmask,tau_in=3.,tau_out=4.)
                hsec=time.perf_counter()-started
                half[si,ki,pi]=_pose_array_or_nan(hpose)
                base_rmse=np.nan
                if bpose is not None:
                    rn=np.linalg.norm(residuals_at_pose(points,injected,bpose),axis=1)
                    base_rmse=float(np.sqrt(np.mean(rn[bmask]**2))) if bmask.any() else np.nan
                dh=pose_difference(bpose,hpose)
                df=pose_difference(bpose,fpose)
                hf=pose_difference(hpose,fpose)
                ref=np.asarray(pair['reference'],float)
                def pl(p):
                    if not valid_pose(p) or not np.isfinite(ref).all(): return np.nan
                    e=pose_error(p,ref);return float(e[:3]@e[:3]+.1*(e[3:]@e[3:]))
                rows.append({
                    'sequence':tag,'split':split,'pair':int(pair['index']),'pair_position':pi,
                    'label_seed':int(seed),'sampler_seed':int(sampler),
                    'baseline_valid':valid_pose(bpose),'half_valid':valid_pose(hpose),'full_valid':valid_pose(fpose),
                    'reference_valid':bool(np.isfinite(ref).all()),
                    'baseline_loss':pl(bpose),'half_loss':pl(hpose),'full_loss':pl(fpose),
                    'baseline_inliers':int(bmask.sum()),'half_inliers':int(hmask.sum()),
                    'full_inliers':0 if f is None else int(f['mask'].sum()),
                    'baseline_hypothesis':int(b['hypothesis']),
                    'full_hypothesis':-1 if f is None else int(f['hypothesis']),
                    'half_baseline_jaccard':inlier_jaccard(bmask,hmask),
                    'full_baseline_jaccard':np.nan if f is None else inlier_jaccard(bmask,f['mask']),
                    'half_retained':int(hinfo.get('retained_baseline_inliers',0)),
                    'half_added':int(hinfo.get('added_new_inliers',0)),
                    'half_removed':int(hinfo.get('removed_baseline_inliers',0)),
                    'half_p95_residual':hinfo.get('pre_refine_p95_residual'),
                    'baseline_reprojection_rmse':base_rmse,
                    'matches':len(points),'depth_mean':float(np.mean(depth)),'depth_cv':float(np.std(depth)/max(np.mean(depth),1e-12)),
                    'image_spread':spread,'correction_mean_px':cmean,'correction_max_px':cmax,
                    'baseline_seconds':float(b['pnp_seconds']),'half_seconds':hsec,'full_seconds':np.nan if f is None else float(f['pnp_seconds']),
                    'b2h_translation_m':float(np.linalg.norm(dh[:3])) if np.isfinite(dh).all() else np.nan,
                    'b2h_rotation_deg':float(np.rad2deg(np.linalg.norm(dh[3:]))) if np.isfinite(dh).all() else np.nan,
                    'b2f_translation_m':float(np.linalg.norm(df[:3])) if np.isfinite(df).all() else np.nan,
                    'b2f_rotation_deg':float(np.rad2deg(np.linalg.norm(df[3:]))) if np.isfinite(df).all() else np.nan,
                    'h2f_translation_m':float(np.linalg.norm(hf[:3])) if np.isfinite(hf).all() else np.nan,
                    'h2f_rotation_deg':float(np.rad2deg(np.linalg.norm(hf[3:]))) if np.isfinite(hf).all() else np.nan,
                })
        if (pi+1)%32==0:
            print(json.dumps({'v7_cache':tag,'pairs':pi+1,'total':n}),flush=True)
    return tag,split,pair_ids,refs,baseline,half,full,pd.DataFrame(rows)


def main():
    ap=argparse.ArgumentParser();ap.add_argument('--records',nargs='*',default=HISTORY+PROSPECTIVE);ap.add_argument('--workers',type=int,default=6);ap.add_argument('--output',type=Path,default=ROOT/'results'/'v7_pair_cache');args=ap.parse_args()
    args.output.mkdir(parents=True,exist_ok=True);all_rows=[];summary=[]
    with ProcessPoolExecutor(max_workers=min(args.workers,len(args.records))) as ex:
        fs={ex.submit(process_record,r):r for r in args.records}
        for fut in as_completed(fs):
            tag,split,pair_ids,refs,base,half,full,df=fut.result()
            np.savez_compressed(args.output/f'{tag}.npz',pair_ids=pair_ids,references=refs,baseline=base,half=half,full=full,label_seeds=np.asarray(LABEL_SEEDS),sampler_seeds=np.asarray(SAMPLERS))
            df.to_csv(args.output/f'{tag}_features.csv',index=False);all_rows.append(df)
            summary.append({'sequence':tag,'split':split,'pairs':len(pair_ids),'rows':len(df),'baseline_valid':float(df.baseline_valid.mean()),'half_valid':float(df.half_valid.mean()),'full_valid':float(df.full_valid.mean())})
            print(json.dumps({'v7_cache_complete':tag,'rows':len(df)}),flush=True)
    pd.concat(all_rows,ignore_index=True).to_csv(args.output/'all_features.csv',index=False)
    pd.DataFrame(summary).sort_values('sequence').to_csv(args.output/'summary.csv',index=False)
    (args.output/'completion.json').write_text(json.dumps({'records':args.records,'label_seeds':LABEL_SEEDS,'samplers':SAMPLERS,'methods':['baseline','half','full']},indent=2)+'\n')

if __name__=='__main__':main()
