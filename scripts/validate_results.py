#!/usr/bin/env python3
"""Independently recompute reported aggregate metrics from saved raw rows.

This does not rerun the estimators or use downloaded images. It checks evidence
bookkeeping, independent-unit counts, known interval containment, all-pair
denominators, and numerical consistency between raw metrics and summaries.
"""
from __future__ import annotations
import argparse
from collections import defaultdict
import csv
import hashlib
import json
import math
from pathlib import Path
import statistics


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--results', type=Path, default=Path(__file__).resolve().parents[1]/'results')
    args = parser.parse_args()
    root = args.results
    checks = []

    def load(name):
        return json.loads((root/name).read_text())

    def rows(name):
        with (root/name).open(newline='') as handle:
            return list(csv.DictReader(handle))

    def check(label, condition, detail=None):
        checks.append({'check': label, 'passed': bool(condition), 'detail': detail})
        if not condition:
            raise AssertionError(f'{label}: {detail}')

    def close(label, x, y, tolerance=1e-10):
        check(label, math.isfinite(x) and math.isfinite(y) and abs(x-y)<=tolerance*max(1, abs(x), abs(y)),
              {'recomputed': x, 'reported': y, 'absolute_difference': abs(x-y)})

    def mean(data, key):
        return statistics.fmean(float(r[key]) for r in data)

    def grouping(data, keys):
        groups = defaultdict(list)
        for row in data:
            groups[tuple(row[k] for k in keys)].append(row)
        return groups

    a = rows('a_route_results.csv')
    check('A row count', len(a)==25920, len(a))
    check('A distinct test routes', len({r['route_id'] for r in a})==960)
    check('A gain identity', max(abs(float(r['physical_gain'])-(float(r['baseline_physical_loss'])-float(r['corrected_physical_loss']))) for r in a)<1e-12)
    check('A product-geodesic loss bounded by proxy', max(float(r['corrected_physical_loss'])-float(r['corrected_quadratic_proxy_loss']) for r in a)<1e-10)
    ledger=rows('a_split_ledger.csv')
    membership=defaultdict(set)
    for row in ledger:
        membership[row['route_id']].add(row['split'])
    check('A original routes cannot cross splits', max(map(len,membership.values()))==1)
    ga=grouping(a,['regime','reference_level','method'])
    for record in load('a_summary.json')['aggregate']:
        selected=ga[(record['regime'],str(record['reference_level']),record['method'])]
        close('A aggregate corrected loss',mean(selected,'corrected_physical_loss'),record['mean_corrected_loss'])
        close('A aggregate gain',mean(selected,'physical_gain'),record['mean_gain'])

    b=rows('b_route_results.csv')
    pairs=rows('b_paired_effects.csv')
    check('B row count',len(b)==972,len(b))
    check('B distinct evaluated routes',len({r['route_id'] for r in b})==108)
    check('B paired row count',len(pairs)==4498,len(pairs))
    check('B known-bound paired containment',all(float(r['delta_lower'])-1e-10<=float(r['delta_true'])<=float(r['delta_upper'])+1e-10 for r in pairs))
    splits=defaultdict(set)
    for row in pairs:
        label='train' if row['split'].startswith('train') else row['split']
        splits[row['route_id']].add(label)
    check('B original paired routes cannot cross splits',max(map(len,splits.values()))==1)
    gb=grouping(b,['split','policy'])
    for record in load('b_summary.json')['aggregate']:
        selected=gb[(record['split'],record['policy'])]
        close('B aggregate true usable time',mean(selected,'true_seconds'),record['mean_true_seconds'])
        native={r['route_id']:float(r['true_seconds']) for r in gb[(record['split'],'native')]}
        gain=statistics.fmean(float(r['true_seconds'])-native[r['route_id']] for r in selected)
        close('B aggregate paired native difference',gain,record['mean_gain_vs_native_seconds'])

    c=rows('c_route_metrics.csv')
    check('C row count',len(c)==51200,len(c))
    check('C original test routes',len({r['test_route'] for r in c})==80)
    check('C fitted-design seed clusters',len({r['seed'] for r in c})==5)
    gc=grouping(c,['condition','method'])
    for record in load('c_summary.json')['results']:
        selected=gc[(record['condition'],record['method'])]
        perseed=grouping(selected,['seed'])
        for metric in ['prediction_mse','corrected_measurement_mse']:
            value=statistics.fmean(mean(items,metric) for items in perseed.values())
            close('C seed-weighted '+metric,value,record[metric])

    ra=rows('rgbd_a_pair_results.csv')
    check('RGBD A all rows present',len(ra)==198*3*9,len(ra))
    check('RGBD A distinct test pairs',len({r['index'] for r in ra})==198)
    defined=[r for r in ra if r['pose_loss']]
    check('RGBD A loss from physical errors',max(abs(float(r['pose_loss'])-(float(r['position_error_m'])**2+.1*float(r['rotation_error_rad'])**2)) for r in defined)<1e-12)
    gra=grouping(ra,['contamination_px','method'])
    for record in load('rgbd_a_summary.json')['results']:
        selected=gra[(str(record['contamination_px']),record['method'])]
        valid=[r for r in selected if r['pose_loss']]
        close('RGBD A conditional mean pose loss',mean(valid,'pose_loss'),record['mean_pose_loss_on_valid'])
        close('RGBD A qualified fraction all-pair denominator',statistics.fmean(r['qualified_5cm_5deg']=='True' for r in selected),record['qualified_fraction_all_pairs'])
        check('RGBD A failed-pair count',sum(r['valid']!='True' for r in selected)==record['estimation_failures'])
    initial=root/'revisions/rgbd_a_350iter/rgbd_a_frozen_model.json'
    if initial.is_file():
        check('RGBD A numerical revision preserved identical frozen model',
              hashlib.sha256(initial.read_bytes()).digest()==hashlib.sha256((root/'rgbd_a_frozen_model.json').read_bytes()).digest())

    rb=rows('rgbd_b_route_results.csv')
    frames=rows('rgbd_b_frame_results.csv')
    grb=grouping(frames,['sequence','policy'])
    check('RGBD B all policy/sequence evaluations',len(rb)==15,len(rb))
    for record in rb:
        selected=sorted(grb[(record['sequence'],record['policy'])],key=lambda r:int(r['frame']))
        timestamps=[float(r['timestamp']) for r in selected]
        duration=float(record['duration_seconds'])
        intervals=[duration-(timestamps[-1]-timestamps[0])]+[b-a for a,b in zip(timestamps,timestamps[1:])]
        check('RGBD B strictly positive measured intervals',min(intervals)>0)
        close('RGBD B common full-route duration',math.fsum(intervals),duration)
        qualified=[r['valid']=='True' and float(r['position_error_m'])<=.05 and float(r['rotation_error_deg'])<=5. for r in selected]
        close('RGBD B qualified time reconstructed from frame events',math.fsum(dt for dt,ok in zip(intervals,qualified) if ok),float(record['point_seconds']))
        check('RGBD B failures retained',sum(r['valid']!='True' for r in selected)==int(record['failed_pose_count']))
        check('RGBD B total evaluated frames',len(selected)==int(record['frames'])-1)

    rc=rows('rgbd_c_pair_metrics.csv')
    check('RGBD C all pair/seed/condition/method rows',len(rc)==11880,len(rc))
    grc=grouping(rc,['condition','method'])
    for record in load('rgbd_c_summary.json')['results']:
        selected=grc[(record['condition'],record['method'])]
        valid=[r for r in selected if r['pose_valid']=='True' and r['reference_valid']=='True']
        close('RGBD C pixel-component MSE',mean(selected,'injected_component_pixel_mse'),record['injected_component_pixel_mse'])
        close('RGBD C translation RMSE',math.sqrt(statistics.fmean(float(r['translation_error_m'])**2 for r in valid)),record['relative_translation_rmse_m'])
        close('RGBD C rotation RMSE',math.sqrt(statistics.fmean(float(r['rotation_error_deg'])**2 for r in valid)),record['relative_rotation_rmse_deg'])
        check('RGBD C failures retained',sum(r['pose_valid']!='True' for r in selected)==record['pose_failure_count'])
    output={'status':'passed','checks':checks,'check_count':len(checks),
        'scope':'Independent raw-row/aggregate bookkeeping audit; not independent dataset replication or statistical certification'}
    (root/'validation_summary.json').write_text(json.dumps(output,indent=2)+'\n')
    print(json.dumps({'status':'passed','checks':len(checks),'output':str(root/'validation_summary.json')}))


if __name__=='__main__':
    main()
