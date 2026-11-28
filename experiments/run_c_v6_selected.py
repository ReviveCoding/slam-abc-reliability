#!/usr/bin/env python3
"""Evaluate the C v6 candidates that survived the rpy development screen."""
from __future__ import annotations
import argparse, json, os, time
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path
import sys
import numpy as np

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from experiments.run_c_v3 import load_pairs, pair_seed, corrupt_pair, LABEL_SEEDS
from experiments.run_c_v6 import (
    HISTORY, PROSPECTIVE, SAMPLERS, pair_path, load_cache, cache_spec,
    row_lookup, load_models, correction_pixels, pose_loss, result_row,
    write_csv, write_json, aggregate,
)
from slam_reliability.c_v3 import subset_schedule
from slam_reliability.c_v5 import score_schedule, residuals_at_pose
from slam_reliability.c_v6 import (
    robust_component_scale, adaptive_thresholds, hard_hysteresis_refinement,
    choose_strength_by_replay,
)

METHODS=['scale_hard_30_40_a05','scale_hard_30_40_a075','replay_k16_g001','replay_k16_g005']


def process_record(tag):
    os.environ['OPENBLAS_NUM_THREADS']='1';os.environ['OMP_NUM_THREADS']='1'
    split,metrics,poses,traces=load_cache(tag)
    _,_,base_method,base_strength=cache_spec(tag)
    pairs=sorted(load_pairs(pair_path(tag)),key=lambda x:int(x['index']))
    models=load_models();rows=[]
    for n,pair in enumerate(pairs,1):
        injected=corrupt_pair(pair,1.);ids=np.arange(len(pair['points']),dtype=np.int64)
        for sampler in SAMPLERS:
            sched=subset_schedule(ids,pair_seed(tag,pair['index'],sampler),hypotheses=48,sample_size=6)
            hyps=score_schedule(pair['points'],injected,sched,correspondence_ids=ids)
            for seed in LABEL_SEEDS:
                bpose,bmask,binfo=row_lookup(metrics,poses,traces,pair['index'],seed,sampler,base_method,base_strength)
                base_loss,_,_=pose_loss(bpose,pair['reference'])
                base_sec=float(binfo.get('online_one_candidate_seconds',binfo.get('seconds',0.)))
                rows.append(result_row(tag,split,pair,seed,sampler,'no_correction',0.,bpose,bmask,binfo,base_loss,base_sec))
                if bpose is None:
                    for m in METHODS:
                        rows.append(result_row(tag,split,pair,seed,sampler,m,0.,None,None,
                            {'failure_reason':'invalid_baseline'},base_loss,base_sec))
                    continue
                res=residuals_at_pose(pair['points'],injected,bpose)
                scale=robust_component_scale(res,bmask)
                tin,tout=adaptive_thresholds(scale,3.,4.)
                model=models[seed]
                corr={a:correction_pixels(pair,model,a) for a in (0.,.25,.5,.75,1.)}
                for alpha,method in ((.5,'scale_hard_30_40_a05'),(.75,'scale_hard_30_40_a075')):
                    t=time.perf_counter();pose,mask,info=hard_hysteresis_refinement(
                        pair['points'],corr[alpha],bpose,bmask,tau_in=tin,tau_out=tout);sec=time.perf_counter()-t
                    rows.append(result_row(tag,split,pair,seed,sampler,method,alpha,pose,mask,info,
                        base_loss,base_sec+sec,raw_scale=scale,tau_in=tin,tau_out=tout))
                for margin,method in ((.01,'replay_k16_g001'),(.05,'replay_k16_g005')):
                    alpha,diag=choose_strength_by_replay(hyps,pair['points'],corr,binfo['selected_hypothesis'],
                        top_k=16,minimum_margin=margin)
                    if alpha==0.:
                        rows.append(result_row(tag,split,pair,seed,sampler,method,0.,bpose,bmask,binfo,
                            base_loss,base_sec,raw_scale=scale,tau_in=tin,tau_out=tout,
                            replay_margin=None,replay_minimum_margin=margin))
                    else:
                        t=time.perf_counter();pose,mask,info=hard_hysteresis_refinement(
                            pair['points'],corr[alpha],bpose,bmask,tau_in=tin,tau_out=tout);sec=time.perf_counter()-t
                        d=diag.get(str(alpha),{})
                        rows.append(result_row(tag,split,pair,seed,sampler,method,alpha,pose,mask,info,
                            base_loss,base_sec+sec,raw_scale=scale,tau_in=tin,tau_out=tout,
                            replay_margin=d.get('margin'),replay_minimum_margin=margin))
        if n%24==0:print(json.dumps({'c_v6_selected':tag,'pairs':n,'total':len(pairs)}),flush=True)
    return tag,rows


def main():
    ap=argparse.ArgumentParser();ap.add_argument('--records',nargs='*',default=HISTORY+PROSPECTIVE)
    ap.add_argument('--workers',type=int,default=6);ap.add_argument('--output',type=Path,default=ROOT/'results'/'v6_c_selected')
    args=ap.parse_args();args.output.mkdir(parents=True,exist_ok=True);allrows=[]
    with ProcessPoolExecutor(max_workers=min(args.workers,len(args.records))) as ex:
        fs={ex.submit(process_record,r):r for r in args.records}
        for f in as_completed(fs):
            tag,rows=f.result();write_csv(args.output/f'{tag}_rows.csv',rows);allrows.extend(rows)
            print(json.dumps({'c_v6_selected_complete':tag,'rows':len(rows)}),flush=True)
    raw,pair,summary=aggregate(allrows)
    raw.to_csv(args.output/'all_rows.csv',index=False);pair.to_csv(args.output/'pair_metrics.csv',index=False);summary.to_csv(args.output/'summary.csv',index=False)
    write_json(args.output/'completion.json',{'records':args.records,'rows':len(raw),'methods':METHODS,'retrospective':True})
if __name__=='__main__':main()
