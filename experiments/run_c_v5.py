#!/usr/bin/env python3
"""C v5 branch-preserving correction experiments.

Development uses the pre-existing rpy slice. Historical and v3 prospective
records are retrospective diagnostics, not blind tests. The script preserves
all v1-v4 outputs and writes only under results/v5_c.
"""
from __future__ import annotations

import argparse
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor, as_completed
import csv
import hashlib
import json
import os
from pathlib import Path
import sys
import time

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from slam_reliability.c_v2 import correction_features
from slam_reliability.c_v3 import subset_schedule
from slam_reliability.c_v5 import (
    baseline_pnp, fixed_mask_refinement, hysteresis_refinement,
    choose_crossing_strength, hypothesis_replay, refine_from_extrinsic,
    branch_distance, inlier_jaccard,
)
from slam_reliability.rgbd_backend import pose_error
from experiments.run_c_v3 import (
    THETA, W, LABEL_SEEDS, pair_seed, corrupt_pair, load_pairs,
)

SAMPLERS = [101, 211]
HISTORY = ['desk2', 'room', 'plant']
PROSPECTIVE = ['fr1_teddy', 'fr2_xyz', 'fr2_desk']

_MODELS = None


def sanitize(v):
    if isinstance(v, dict): return {str(k): sanitize(x) for k,x in v.items()}
    if isinstance(v, (list,tuple)): return [sanitize(x) for x in v]
    if isinstance(v, np.ndarray): return sanitize(v.tolist())
    if isinstance(v, np.generic): return sanitize(v.item())
    if isinstance(v, float) and not np.isfinite(v): return None
    return v


def write_json(path, v):
    path=Path(path); path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(sanitize(v), indent=2, allow_nan=False)+'\n')


def write_csv(path, rows):
    path=Path(path); path.parent.mkdir(parents=True, exist_ok=True)
    if not rows: return
    fields=[]
    seen=set()
    for row in rows:
        for key in row:
            if key not in seen:
                seen.add(key); fields.append(key)
    with path.open('w', newline='') as f:
        w=csv.DictWriter(f, fieldnames=fields); w.writeheader(); w.writerows(rows)


def load_models(model_root):
    result={}
    for seed in LABEL_SEEDS:
        with np.load(Path(model_root)/f'frozen_models_seed_{seed}.npz', allow_pickle=False) as a:
            result[seed]={k:a[k] for k in a.files}
    return result


def init_worker(model_root):
    global _MODELS
    os.environ['OPENBLAS_NUM_THREADS']='1'; os.environ['OMP_NUM_THREADS']='1'
    _MODELS=load_models(model_root)


def correction_pixels(pair, model, alpha, method='functional_nominal'):
    injected=corrupt_pair(pair, 1.)
    if alpha==0: return injected.copy()
    f=correction_features(pair['source_pixels'], pair['points'], 1.)
    return injected - float(alpha)*(f@model['beta_'+method])


def loss_row(pose, ref):
    valid=pose is not None
    ref_valid=bool(np.isfinite(ref).all())
    if valid and ref_valid:
        e=pose_error(pose, ref); loss=float(e@W@e)
        return valid, ref_valid, loss, float(np.linalg.norm(e[:3])), float(np.rad2deg(np.linalg.norm(e[3:])))
    return valid, ref_valid, None, None, None


def method_row(base, method, pose, info, mask, *, alpha, seconds, extra=None):
    valid, ref_valid, loss, te, re=loss_row(pose, base['reference'])
    r={
        'sequence':base['sequence'],'split':base['split'],'pair':base['pair'],
        'label_seed':base['label_seed'],'sampler_seed':base['sampler_seed'],
        'method':method,'alpha':float(alpha),'pose_valid':valid,'reference_valid':ref_valid,
        'pose_loss':loss,'selection_loss':1. if loss is None else min(loss,1.),
        'translation_error_m':te,'rotation_error_deg':re,
        'inliers':0 if mask is None else int(np.sum(mask)),
        'selected_hypothesis':-1 if info is None else int(info.get('selected_hypothesis',-1)),
        'seconds':float(seconds),
    }
    if extra: r.update(extra)
    return r


def _refine_replay(points,pixels,hyp):
    if hyp is None: return None,np.zeros(len(points),bool),{'valid':False,'selected_hypothesis':-1},0.
    t=time.perf_counter(); pose,info=refine_from_extrinsic(points,pixels,hyp.mask,hyp.rvec,hyp.tvec)
    info={**info,'selected_hypothesis':hyp.index,'inliers':hyp.inliers}
    return pose,hyp.mask,info,time.perf_counter()-t


def process_job(job, mode, selected=None):
    pair,tag,split=job
    ids=np.arange(len(pair['points']),dtype=np.int64)
    rows=[]
    for sampler in SAMPLERS:
        sched48=subset_schedule(ids,pair_seed(tag,pair['index'],sampler),hypotheses=48,sample_size=6)
        sched144=subset_schedule(ids,pair_seed(tag,pair['index'],sampler),hypotheses=144,sample_size=6)
        injected=corrupt_pair(pair,1.)
        t=time.perf_counter(); bpose,bmask,binfo,bhyps=baseline_pnp(pair['points'],injected,sched48,correspondence_ids=ids); btime=time.perf_counter()-t
        t=time.perf_counter(); epose,emask,einfo,_=baseline_pnp(pair['points'],injected,sched144,correspondence_ids=ids); etime=time.perf_counter()-t
        for seed in LABEL_SEEDS:
            model=_MODELS[seed]
            base={'sequence':tag,'split':split,'pair':pair['index'],'label_seed':seed,'sampler_seed':sampler,'reference':pair['reference']}
            rows.append(method_row(base,'no_correction',bpose,binfo,bmask,alpha=0,seconds=btime))
            rows.append(method_row(base,'extra_ransac_144',epose,einfo,emask,alpha=0,seconds=etime,
                                   extra={'pnp_equivalent_calls':3.0}))
            if bpose is None:
                continue
            corr={a:correction_pixels(pair,model,a) for a in (0.,.25,.5,1.)}
            # Full RANSAC correction arms used by baselines and post gates.
            full={}
            for a in (.5,1.):
                t=time.perf_counter(); p,m,i,h=baseline_pnp(pair['points'],corr[a],sched48,correspondence_ids=ids); sec=time.perf_counter()-t
                full[a]=(p,m,i,h,sec)
                rows.append(method_row(base,f'primary_ransac_a{a:g}',p,i,m,alpha=a,seconds=btime+sec,
                                       extra={'pnp_equivalent_calls':2.0,'jaccard_vs_baseline':inlier_jaccard(bmask,m)}))
            # Strong correction baselines.
            for meth in ('legacy_contrast','legacy_robust'):
                cp=correction_pixels(pair,model,1.,meth)
                t=time.perf_counter(); p,m,i,_=baseline_pnp(pair['points'],cp,sched48,correspondence_ids=ids); sec=time.perf_counter()-t
                rows.append(method_row(base,meth+'_ransac',p,i,m,alpha=1.,seconds=btime+sec,
                                       extra={'pnp_equivalent_calls':2.0,'jaccard_vs_baseline':inlier_jaccard(bmask,m)}))
            # Fixed-mask and hysteresis arms need no new minimal solve.
            for a in (.25,.5,1.):
                t=time.perf_counter(); p,i=fixed_mask_refinement(pair['points'],corr[a],bpose,bmask); sec=time.perf_counter()-t
                rows.append(method_row(base,f'fixed_mask_a{a:g}',p,{**i,'selected_hypothesis':binfo['selected_hypothesis']},bmask,
                                       alpha=a,seconds=btime+sec,extra={'pnp_equivalent_calls':1.0,'jaccard_vs_baseline':1.0}))
            # Development grid or selected hysteresis candidates.
            hgrid=[]
            if mode=='development':
                for ti in (2.0,2.5,3.0):
                    for to in (3.25,3.5,4.0):
                        if ti<=to: hgrid.append((ti,to))
            else:
                hgrid=[tuple(selected['best_hysteresis'])]
            hyst_cache={}
            for ti,to in hgrid:
                for a in (.25,.5,1.):
                    t=time.perf_counter(); p,m,i=hysteresis_refinement(pair['points'],corr[a],bpose,bmask,tau_in=ti,tau_out=to); sec=time.perf_counter()-t
                    name=f'hyst_i{ti:g}_o{to:g}_a{a:g}'
                    hyst_cache[(ti,to,a)]=(p,m,{**i,'selected_hypothesis':binfo['selected_hypothesis']},sec)
                    rows.append(method_row(base,name,p,{**i,'selected_hypothesis':binfo['selected_hypothesis']},m,
                                           alpha=a,seconds=btime+sec,extra={'pnp_equivalent_calls':1.0,'jaccard_vs_baseline':inlier_jaccard(bmask,m)}))
            # Crossing gates. On evaluation use selected budgets and selected hysteresis.
            budgets=(0,1,2,4,8) if mode=='development' else tuple(sorted(set(selected['crossing_budgets'])))
            hcombos=hgrid if mode=='development' else [tuple(selected['best_hysteresis'])]
            for budget in budgets:
                alpha,diag=choose_crossing_strength(pair['points'],injected,corr,bpose,bmask,max_hard_crossings=budget)
                t=time.perf_counter(); p,i=fixed_mask_refinement(pair['points'],corr[alpha],bpose,bmask); sec=time.perf_counter()-t
                rows.append(method_row(base,f'cross_fixed_b{budget}',p,{**i,'selected_hypothesis':binfo['selected_hypothesis']},bmask,
                                       alpha=alpha,seconds=btime+sec,extra={'pnp_equivalent_calls':1.0,'hard_crossings':diag[str(alpha)]['hard_crossings'],'soft_crossing_score':diag[str(alpha)]['soft_crossing_score'],'jaccard_vs_baseline':1.0}))
                for ti,to in hcombos:
                    t=time.perf_counter(); p,m,i=hysteresis_refinement(pair['points'],corr[alpha],bpose,bmask,tau_in=ti,tau_out=to); sec=time.perf_counter()-t
                    rows.append(method_row(base,f'cross_hyst_b{budget}_i{ti:g}_o{to:g}',p,{**i,'selected_hypothesis':binfo['selected_hypothesis']},m,
                                           alpha=alpha,seconds=btime+sec,extra={'pnp_equivalent_calls':1.0,'hard_crossings':diag[str(alpha)]['hard_crossings'],'soft_crossing_score':diag[str(alpha)]['soft_crossing_score'],'jaccard_vs_baseline':inlier_jaccard(bmask,m)}))
            # Replay candidate: full then half then quarter, existing baseline hypotheses only.
            replay_grid=[]
            if mode=='development':
                replay_grid=[(k,g) for k in (4,8,16) for g in (None,0.,.05,.1)]
            else:
                replay_grid=[(int(selected['best_replay'][0]),selected['best_replay'][1])]
            for topk,gap in replay_grid:
                chosen=None; diagnostics=None
                for a in (1.,.5,.25):
                    hyp,di=hypothesis_replay(bhyps,pair['points'],corr[a],top_k=topk)
                    if hyp is None or hyp.index!=binfo['selected_hypothesis']:
                        continue
                    if gap is not None and di['score_gap_proxy'] is not None and di['score_gap_proxy']<gap:
                        continue
                    chosen=(a,hyp); diagnostics=di; break
                if chosen is None:
                    p,m,i,sec=bpose,bmask,binfo,0.; a=0.
                else:
                    a,hyp=chosen; p,m,i,sec=_refine_replay(pair['points'],corr[a],hyp)
                gname='none' if gap is None else f'{gap:g}'
                rows.append(method_row(base,f'replay_k{topk}_g{gname}',p,i,m,alpha=a,seconds=btime+sec,
                                       extra={'pnp_equivalent_calls':1.0,'replay_score_gap':None if diagnostics is None else diagnostics['score_gap_proxy'],'jaccard_vs_baseline':inlier_jaccard(bmask,m)}))
            # Post-PnP branch gates from cached full/half results.
            grids=[]
            if mode=='development':
                grids=[(cd,j,fb) for cd in (0,1,2) for j in (0.,.8,.9,.95) for fb in (False,True)]
            else:
                grids=[tuple(selected['best_post_gate']), (1,0.,True), (0,.999999,True)]
            for count_diff,jaccard,allow_fallback in grids:
                chosen=None
                for a in (1.,.5) if allow_fallback else (1.,):
                    p,m,i,h,sec=full[a]
                    d=branch_distance(binfo,bmask,i,m)
                    if d['valid'] and d['same_hypothesis'] and d['count_difference']<=count_diff and d['jaccard']>=jaccard:
                        chosen=(a,p,m,i,sec,d); break
                if chosen is None:
                    a,p,m,i,sec,d=0.,bpose,bmask,binfo,0.,branch_distance(binfo,bmask,binfo,bmask)
                else: a,p,m,i,sec,d=chosen
                name=f'post_c{count_diff}_j{jaccard:g}_fb{int(allow_fallback)}'
                rows.append(method_row(base,name,p,i,m,alpha=a,seconds=btime+sum(full[x][4] for x in ((1.,.5) if allow_fallback else (1.,))),
                                       extra={'pnp_equivalent_calls':3.0 if allow_fallback else 2.0,
                                              'jaccard_vs_baseline':d['jaccard'],'count_difference':d['count_difference'],
                                              'same_hypothesis':d['same_hypothesis']}))
    return rows


def aggregate(rows):
    baseline={(r['sequence'],r['pair'],r['label_seed'],r['sampler_seed']):r for r in rows if r['method']=='no_correction'}
    out=[]
    for (seq,split,method), group in sorted(defaultdict(list, {
        k:[x for x in rows if (x['sequence'],x['split'],x['method'])==k]
        for k in set((r['sequence'],r['split'],r['method']) for r in rows)}).items()):
        valid=[r for r in group if r['reference_valid']]
        losses=np.array([1. if r['pose_loss'] is None else r['pose_loss'] for r in valid])
        base_losses=[]; gains=[]; harms=[]; severe=[]; acted=[]
        for r in valid:
            b=baseline[(r['sequence'],r['pair'],r['label_seed'],r['sampler_seed'])]
            bl=1. if b['pose_loss'] is None else b['pose_loss']
            base_losses.append(bl); gains.append(bl-(1. if r['pose_loss'] is None else r['pose_loss']))
            harms.append(gains[-1]<-1e-12); severe.append(gains[-1]<-.001); acted.append(r['alpha']>0)
        base_losses=np.asarray(base_losses); gains=np.asarray(gains); acted=np.asarray(acted)
        out.append({'sequence':seq,'split':split,'method':method,'rows':len(group),'valid_reference_rows':len(valid),
                    'mean_loss':float(losses.mean()) if len(losses) else None,
                    'baseline_mean_loss':float(base_losses.mean()) if len(base_losses) else None,
                    'loss_reduction_fraction':float(gains.sum()/max(base_losses.sum(),1e-30)) if len(gains) else None,
                    'harm_fraction':float(np.mean(harms)) if len(harms) else None,
                    'severe_harm_fraction':float(np.mean(severe)) if len(severe) else None,
                    'action_fraction':float(acted.mean()) if len(acted) else None,
                    'conditional_harm':float(np.mean(np.asarray(harms)[acted])) if acted.any() else None,
                    'translation_rmse_m':float(np.sqrt(np.mean([r['translation_error_m']**2 for r in valid if r['translation_error_m'] is not None]))) if valid else None,
                    'rotation_rmse_deg':float(np.sqrt(np.mean([r['rotation_error_deg']**2 for r in valid if r['rotation_error_deg'] is not None]))) if valid else None,
                    'mean_seconds':float(np.mean([r['seconds'] for r in group])),
                    'mean_pnp_equivalent_calls':float(np.mean([float(r.get('pnp_equivalent_calls',1.)) for r in group]))})
    return out


def select_candidates(summary):
    dev=[r for r in summary if r['split']=='development']
    def choose(prefix, harm=.15, min_action=0.):
        cand=[r for r in dev if r['method'].startswith(prefix) and (r['harm_fraction'] or 0)<=harm and (r['action_fraction'] or 0)>=min_action]
        if not cand: cand=[r for r in dev if r['method'].startswith(prefix)]
        return min(cand,key=lambda x:(x['mean_loss'],x['mean_seconds'],x['method']))['method']
    best_h=choose('hyst_',harm=.2)
    # Parse tau from method name.
    import re
    m=re.match(r'hyst_i([^_]+)_o([^_]+)_a',best_h)
    best_hyst=[float(m.group(1)),float(m.group(2))]
    best_replay=choose('replay_',harm=.15,min_action=.05)
    m=re.match(r'replay_k(\d+)_g(.+)',best_replay)
    gap=None if m.group(2)=='none' else float(m.group(2))
    best_post=choose('post_',harm=.15,min_action=.05)
    m=re.match(r'post_c(\d+)_j([^_]+)_fb(\d+)',best_post)
    best_cross_fixed=choose('cross_fixed_',harm=.15,min_action=.05)
    best_cross_hyst=choose('cross_hyst_',harm=.15,min_action=.05)
    budgets=[]
    for name in (best_cross_fixed,best_cross_hyst):
        mm=re.search(r'_b(\d+)',name); budgets.append(int(mm.group(1)))
    return {'best_hysteresis':best_hyst,'best_hysteresis_method':best_h,
            'best_replay':[int(m.group(1)) if False else int(re.match(r'replay_k(\d+)',best_replay).group(1)),gap],
            'best_replay_method':best_replay,
            'best_post_gate':[int(m.group(1)),float(m.group(2)),bool(int(m.group(3)))],
            'best_post_gate_method':best_post,
            'crossing_budgets':budgets,'best_cross_fixed_method':best_cross_fixed,
            'best_cross_hyst_method':best_cross_hyst,
            'selection_scope':'rpy development 48 pairs; retrospective v5 design, not blind'}


def run_record(path,tag,split,mode,model_root,workers,selected=None,limit=None):
    pairs=load_pairs(path,limit)
    jobs=[(p,tag,split) for p in pairs]
    rows=[]
    if workers<=1:
        init_worker(model_root)
        for j,job in enumerate(jobs,1):
            rows.extend(process_job(job,mode,selected))
            if j%12==0: print(json.dumps({'C_v5':tag,'pairs':j}),flush=True)
    else:
        with ProcessPoolExecutor(max_workers=workers,initializer=init_worker,initargs=(str(model_root),)) as ex:
            futs=[ex.submit(process_job,j,mode,selected) for j in jobs]
            for j,f in enumerate(as_completed(futs),1):
                rows.extend(f.result())
                if j%12==0: print(json.dumps({'C_v5':tag,'pairs':j}),flush=True)
    return rows


def main():
    ap=argparse.ArgumentParser(); ap.add_argument('--phase',choices=['development','evaluate'],required=True)
    ap.add_argument('--workers',type=int,default=4); ap.add_argument('--output',type=Path,default=ROOT/'results'/'v5_c')
    args=ap.parse_args(); args.output.mkdir(parents=True,exist_ok=True)
    model_root=ROOT/'results'/'v3_c'
    if args.phase=='development':
        rows=run_record(ROOT/'results'/'v2_shared'/'correspondences_rpy.npz','rpy','development','development',model_root,args.workers,limit=48)
        write_csv(args.output/'development_rows.csv',rows); summary=aggregate(rows); write_csv(args.output/'development_summary.csv',summary)
        selected=select_candidates(summary); write_json(args.output/'selected.json',selected)
        write_json(args.output/'development_completion.json',{'rows':len(rows),'selected':selected})
    else:
        selected=json.loads((args.output/'selected.json').read_text())
        all_rows=[]
        for tag in HISTORY:
            rows=run_record(ROOT/'results'/'v2_shared'/f'correspondences_{tag}.npz',tag,'historical','evaluate',model_root,args.workers,selected)
            write_csv(args.output/f'historical_{tag}_rows.csv',rows); all_rows.extend(rows)
        for tag in PROSPECTIVE:
            rows=run_record(ROOT/'results'/'v3_shared'/f'correspondences_{tag}.npz',tag,'prospective_replay','evaluate',model_root,args.workers,selected)
            write_csv(args.output/f'prospective_{tag}_rows.csv',rows); all_rows.extend(rows)
        summary=aggregate(all_rows); write_csv(args.output/'evaluation_summary.csv',summary)
        write_json(args.output/'evaluation_completion.json',{'rows':len(all_rows),'records':HISTORY+PROSPECTIVE,'selected':selected})

if __name__=='__main__': main()
