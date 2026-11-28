#!/usr/bin/env python3
"""Fast C v5 evaluation reusing frozen v3 PnP traces and poses.

Only new branch-preserving LM/replay/extra-RANSAC computations are executed.
The original v3 outputs remain read-only. This is retrospective on all six
records because the method design used their earlier results.
"""
from __future__ import annotations
import argparse,csv,gzip,json,time,hashlib
from pathlib import Path
from concurrent.futures import ProcessPoolExecutor, as_completed
import sys
import numpy as np
import pandas as pd
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from experiments.run_c_v3 import load_pairs, pair_seed, corrupt_pair, LABEL_SEEDS, W
from slam_reliability.c_v2 import correction_features
from slam_reliability.c_v3 import subset_schedule
from slam_reliability.c_v5 import (fixed_mask_refinement,hysteresis_refinement,
    choose_crossing_strength,hypothesis_replay,score_schedule,refine_from_extrinsic,
    baseline_pnp,branch_distance,inlier_jaccard)
from slam_reliability.rgbd_backend import pose_error

HISTORY=['desk2','room','plant']; PROSPECTIVE=['fr1_teddy','fr2_xyz','fr2_desk']; SAMPLERS=[101,211]
_MODELS=None
_CACHE=None

def init_worker(model_root, cache_root=None, tag=None, split=None):
    global _MODELS,_CACHE
    import os; os.environ['OPENBLAS_NUM_THREADS']='1'; os.environ['OMP_NUM_THREADS']='1'
    _MODELS={}
    for seed in LABEL_SEEDS:
        with np.load(Path(model_root)/f'frozen_models_seed_{seed}.npz',allow_pickle=False) as a:
            _MODELS[seed]={k:a[k] for k in a.files}
    _CACHE=None if tag is None else load_record(Path(cache_root),tag,split)

def read_trace(path):
    out={}
    with gzip.open(path,'rt') as f:
        for line in f:
            r=json.loads(line); out[r['pose_key']]=r
    return out

def load_record(root,tag,split):
    prefix='history' if split=='historical' else 'prospective'
    metrics=pd.read_csv(root/f'{prefix}_{tag}_metrics.csv')
    poses=np.load(root/f'{prefix}_{tag}_poses.npz')['poses']
    traces=read_trace(root/f'{prefix}_{tag}_traces.jsonl.gz')
    return metrics,poses,traces

def row_lookup(metrics,poses,traces,pair,seed,sampler,method):
    q=metrics[(metrics.pair==pair)&(metrics.label_seed==seed)&(metrics.sampler_seed==sampler)&(metrics.strength==1)&(metrics.method==method)]
    if len(q)!=1: raise ValueError((pair,seed,sampler,method,len(q)))
    r=q.iloc[0]; pose=poses[int(r.pose_array_index)]; pose=None if not bool(r.pose_valid) else pose
    tr=traces[r.pose_key]
    mask=np.zeros(int(r.matches),bool); mask[np.asarray(tr['inlier_ids'],int)]=True
    info={'valid':bool(r.pose_valid),'selected_hypothesis':int(r.selected_hypothesis),'inliers':int(r.inliers),
          'selected_score':float(tr.get('selected_score',np.nan)),'initial_pose':tr.get('initial_pose'),
          'seconds':float(r.pnp_seconds)}
    return pose,mask,info,r

def correction(pair,model,alpha):
    injected=corrupt_pair(pair,1.)
    f=correction_features(pair['source_pixels'],pair['points'],1.)
    return injected-float(alpha)*(f@model['beta_functional_nominal'])

def loss(pose,ref):
    if pose is None or not np.isfinite(ref).all(): return None,None,None
    e=pose_error(pose,ref); return float(e@W@e),float(np.linalg.norm(e[:3])),float(np.rad2deg(np.linalg.norm(e[3:])))

def outrow(tag,split,pair,seed,sampler,method,alpha,pose,mask,info,seconds,base_loss,**extra):
    l,t,r=loss(pose,pair['reference']); gain=None if l is None or base_loss is None else base_loss-l
    z={'sequence':tag,'split':split,'pair':pair['index'],'label_seed':seed,'sampler_seed':sampler,
       'method':method,'alpha':float(alpha),'pose_valid':pose is not None,'reference_valid':bool(np.isfinite(pair['reference']).all()),
       'pose_loss':l,'selection_loss':1. if l is None else min(l,1.),'gain_vs_baseline':gain,
       'translation_error_m':t,'rotation_error_deg':r,'inliers':int(mask.sum()),
       'selected_hypothesis':int(info.get('selected_hypothesis',-1)),'seconds':float(seconds)}
    z.update(extra); return z

def process_pair(job,selected):
    pair,tag,split=job; rows=[]; ids=np.arange(len(pair['points']),dtype=np.int64); injected=corrupt_pair(pair,1.)
    mdf,poses,traces=_CACHE
    for sampler in SAMPLERS:
        sched=subset_schedule(ids,pair_seed(tag,pair['index'],sampler),hypotheses=48,sample_size=6)
        # Baseline hypotheses for replay only once.
        t=time.perf_counter(); hyps=score_schedule(pair['points'],injected,sched,correspondence_ids=ids); replay_cost=time.perf_counter()-t
        # Extra-RANSAC 144 only once per pair/sampler.
        sched144=subset_schedule(ids,pair_seed(tag,pair['index'],sampler),hypotheses=144,sample_size=6)
        t=time.perf_counter(); ex_pose,ex_mask,ex_info,_=baseline_pnp(pair['points'],injected,sched144,correspondence_ids=ids); ex_time=time.perf_counter()-t
        for seed in LABEL_SEEDS:
            model=_MODELS[seed]
            bpose,bmask,binfo,br=row_lookup(mdf,poses,traces,pair['index'],seed,sampler,'no_correction')
            base_loss,_,_=loss(bpose,pair['reference'])
            rows.append(outrow(tag,split,pair,seed,sampler,'no_correction',0,bpose,bmask,binfo,float(br.online_one_candidate_seconds),base_loss,pnp_equivalent_calls=1.))
            rows.append(outrow(tag,split,pair,seed,sampler,'extra_ransac_144',0,ex_pose,ex_mask,ex_info,ex_time,base_loss,pnp_equivalent_calls=3.))
            cached={}
            for method,name in [('functional_nominal_alpha1','primary_ransac_a1'),('selected_adaptive','primary_ransac_a05'),('legacy_contrast_raw','legacy_contrast_ransac'),('legacy_robust_raw','legacy_robust_ransac')]:
                p,m,i,r0=row_lookup(mdf,poses,traces,pair['index'],seed,sampler,method); cached[name]=(p,m,i,r0)
                rows.append(outrow(tag,split,pair,seed,sampler,name,float(r0.alpha),p,m,i,float(br.online_one_candidate_seconds)+float(r0.online_one_candidate_seconds),base_loss,pnp_equivalent_calls=2.,jaccard_vs_baseline=inlier_jaccard(bmask,m)))
            corr={a:correction(pair,model,a) for a in (0.,.25,.5,1.)}
            # selected fixed/hysteresis
            for a in (.25,.5,1.):
                t=time.perf_counter(); p,i=fixed_mask_refinement(pair['points'],corr[a],bpose,bmask); sec=time.perf_counter()-t
                rows.append(outrow(tag,split,pair,seed,sampler,f'fixed_mask_a{a:g}',a,p,bmask,{**i,'selected_hypothesis':binfo['selected_hypothesis']},float(br.online_one_candidate_seconds)+sec,base_loss,pnp_equivalent_calls=1.,jaccard_vs_baseline=1.))
            ti,to=selected['best_hysteresis']
            for a in (.25,.5,1.):
                t=time.perf_counter(); p,m,i=hysteresis_refinement(pair['points'],corr[a],bpose,bmask,tau_in=ti,tau_out=to); sec=time.perf_counter()-t
                rows.append(outrow(tag,split,pair,seed,sampler,f'hyst_i{ti:g}_o{to:g}_a{a:g}',a,p,m,{**i,'selected_hypothesis':binfo['selected_hypothesis']},float(br.online_one_candidate_seconds)+sec,base_loss,pnp_equivalent_calls=1.,jaccard_vs_baseline=inlier_jaccard(bmask,m)))
            for budget in sorted(set(selected['crossing_budgets'])):
                a,diag=choose_crossing_strength(pair['points'],injected,corr,bpose,bmask,max_hard_crossings=budget)
                t=time.perf_counter(); p,i=fixed_mask_refinement(pair['points'],corr[a],bpose,bmask); sec=time.perf_counter()-t
                rows.append(outrow(tag,split,pair,seed,sampler,f'cross_fixed_b{budget}',a,p,bmask,{**i,'selected_hypothesis':binfo['selected_hypothesis']},float(br.online_one_candidate_seconds)+sec,base_loss,pnp_equivalent_calls=1.,hard_crossings=diag[str(a)]['hard_crossings']))
                t=time.perf_counter(); p,m,i=hysteresis_refinement(pair['points'],corr[a],bpose,bmask,tau_in=ti,tau_out=to); sec=time.perf_counter()-t
                rows.append(outrow(tag,split,pair,seed,sampler,f'cross_hyst_b{budget}_i{ti:g}_o{to:g}',a,p,m,{**i,'selected_hypothesis':binfo['selected_hypothesis']},float(br.online_one_candidate_seconds)+sec,base_loss,pnp_equivalent_calls=1.,hard_crossings=diag[str(a)]['hard_crossings'],jaccard_vs_baseline=inlier_jaccard(bmask,m)))
            # replay selected
            topk,gap=selected['best_replay']; chosen=None; di=None
            for a in (1.,.5,.25):
                h,d=hypothesis_replay(hyps,pair['points'],corr[a],top_k=topk)
                if h is None or h.index!=binfo['selected_hypothesis']: continue
                if gap is not None and d['score_gap_proxy'] is not None and d['score_gap_proxy']<gap: continue
                chosen=(a,h);di=d;break
            if chosen is None: p,m,i,a,sec=bpose,bmask,binfo,0.,0.
            else:
                a,h=chosen; t=time.perf_counter(); p,i=refine_from_extrinsic(pair['points'],corr[a],h.mask,h.rvec,h.tvec);sec=time.perf_counter()-t;m=h.mask;i={**i,'selected_hypothesis':h.index}
            rows.append(outrow(tag,split,pair,seed,sampler,selected['best_replay_method'],a,p,m,i,float(br.online_one_candidate_seconds)+replay_cost+sec,base_loss,pnp_equivalent_calls=1.,jaccard_vs_baseline=inlier_jaccard(bmask,m)))
            # post gates from cached full/half
            full={1.:cached['primary_ransac_a1'],.5:cached['primary_ransac_a05']}
            grids=[tuple(selected['best_post_gate']),(1,0.,True),(0,.999999,True)]
            for cd,jac,fb in grids:
                pick=None
                for a in ((1.,.5) if fb else (1.,)):
                    p,m,i,r0=full[a];d=branch_distance(binfo,bmask,i,m)
                    if d['valid'] and d['same_hypothesis'] and d['count_difference']<=cd and d['jaccard']>=jac: pick=(a,p,m,i,d);break
                if pick is None: a,p,m,i,d=0.,bpose,bmask,binfo,branch_distance(binfo,bmask,binfo,bmask)
                else:a,p,m,i,d=pick
                name=f'post_c{cd}_j{jac:g}_fb{int(fb)}'
                extra_time=sum(float(full[x][3].online_one_candidate_seconds) for x in ((1.,.5) if fb else (1.,)))
                rows.append(outrow(tag,split,pair,seed,sampler,name,a,p,m,i,float(br.online_one_candidate_seconds)+extra_time,base_loss,pnp_equivalent_calls=3. if fb else 2.,jaccard_vs_baseline=d['jaccard'],count_difference=d['count_difference'],same_hypothesis=d['same_hypothesis']))
    return rows

def aggregate(rows):
    df=pd.DataFrame(rows); base=df[df.method=='no_correction'][['sequence','pair','label_seed','sampler_seed','pose_loss']].rename(columns={'pose_loss':'base_loss'})
    d=df.merge(base,on=['sequence','pair','label_seed','sampler_seed'],how='left')
    d['eff_loss']=d.pose_loss.fillna(1.);d['eff_base']=d.base_loss.fillna(1.);d['gain']=d.eff_base-d.eff_loss
    d['harm']=d.gain<-1e-12;d['severe']=d.gain<-.001;d['acted']=d.alpha>0
    out=[]
    for (seq,split,m),g in d.groupby(['sequence','split','method']):
        valid=g.reference_valid.astype(bool)
        gv=g[valid]
        act=gv.acted
        out.append({'sequence':seq,'split':split,'method':m,'rows':len(g),'valid_reference_rows':len(gv),
          'mean_loss':gv.eff_loss.mean(),'loss_reduction_fraction':gv.gain.sum()/max(gv.eff_base.sum(),1e-30),
          'harm_fraction':gv.harm.mean(),'severe_harm_fraction':gv.severe.mean(),'action_fraction':act.mean(),
          'conditional_harm':gv.loc[act,'harm'].mean() if act.any() else np.nan,
          'translation_rmse_m':np.sqrt(np.nanmean(gv.translation_error_m.astype(float)**2)),
          'rotation_rmse_deg':np.sqrt(np.nanmean(gv.rotation_error_deg.astype(float)**2)),
          'mean_seconds':g.seconds.mean(),'mean_pnp_equivalent_calls':g.pnp_equivalent_calls.mean()})
    return pd.DataFrame(out)

def write_csv(path,rows):
    pd.DataFrame(rows).to_csv(path,index=False)

def main():
    ap=argparse.ArgumentParser();ap.add_argument('--workers',type=int,default=6);ap.add_argument('--records',nargs='*');ap.add_argument('--output',type=Path,default=ROOT/'results'/'v5_c');args=ap.parse_args()
    selected=json.loads((args.output/'selected.json').read_text()); model_root=ROOT/'results'/'v3_c'
    wanted=args.records or HISTORY+PROSPECTIVE
    rows=[]; total_pairs=0
    for tag in wanted:
        split='historical' if tag in HISTORY else 'prospective_replay'
        path=(ROOT/'results'/'v2_shared'/f'correspondences_{tag}.npz') if split=='historical' else (ROOT/'results'/'v3_shared'/f'correspondences_{tag}.npz')
        jobs=[(p,tag,split) for p in load_pairs(path)]; total_pairs += len(jobs)
        record_rows=[]
        with ProcessPoolExecutor(max_workers=args.workers,initializer=init_worker,initargs=(str(model_root),str(ROOT/'results'/'v3_c'),tag,split)) as ex:
            futs=[ex.submit(process_pair,j,selected) for j in jobs]
            for n,f in enumerate(as_completed(futs),1):
                record_rows.extend(f.result())
                if n%24==0:print(json.dumps({'C_v5_cached':tag,'pairs':n,'total':len(jobs)}),flush=True)
        args.output.mkdir(parents=True,exist_ok=True)
        write_csv(args.output/f'{split}_{tag}_rows.csv',record_rows)
        rows.extend(record_rows)
    write_csv(args.output/'evaluation_rows.csv',rows);summary=aggregate(rows);summary.to_csv(args.output/'evaluation_summary.csv',index=False)
    (args.output/'cached_evaluation_completion.json').write_text(json.dumps({'records':wanted,'rows':len(rows),'pairs':total_pairs},indent=2)+'\n')
if __name__=='__main__':main()
