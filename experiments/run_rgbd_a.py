"""A integration pilot on held-out TUM RGB-D image geometry.

The estimator sees RGB-D matches, never reference poses. References provide
offline training/calibration labels and evaluation. A fixed image ROI replaces
a semantic exclusion detector in this mechanism test; this is not native SLAM.
"""
from __future__ import annotations
import argparse
import csv
import hashlib
import json
from pathlib import Path
import time

import numpy as np
from slam_reliability.a_recovery import estimate_joint_moments, solve_recovery
from slam_reliability.rgbd_backend import (
    RGBDSequence, invert_pose, pose_error, product_update,
    recovery_problem, reference_poses,
)

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'results'
DATA = ROOT / 'data'
W = np.diag([1., 1., 1., .1, .1, .1])
LEVELS = [0., 3., 9.]
SPLITS = {'train': 'xyz', 'calibration': 'rpy', 'test': 'desk'}
METHODS = {
    'nominal_scalar': ('scalar_pose_subspace', False),
    'nominal_diagonal': ('diagonal', False),
    'nominal_full': ('full', False),
    'robust_scalar': ('scalar_pose_subspace', True),
    'robust_diagonal': ('diagonal', True),
    'robust_full': ('full', True),
}


def write_json(path, value):
    path.write_text(json.dumps(value, indent=2, allow_nan=False) + '\n')


def collect(tag, split):
    sequence = RGBDSequence(DATA / ('rgbd_dataset_freiburg1_' + tag))
    references = reference_poses(sequence.path, [f.timestamp for f in sequence.features])
    rows = []
    for index in range(1, len(sequence.features)):
        matches = sequence.matches(index - 1, index)
        ref = (None if references[index-1] is None or references[index] is None
               else invert_pose(references[index-1]) @ references[index])
        for level in LEVELS:
            started = time.perf_counter()
            problem, details, full, full_details = recovery_problem(matches, level, seed=100003 + index)
            geometry_seconds = time.perf_counter() - started
            row = {'sequence': tag, 'split': split, 'index': index,
                   'timestamp': sequence.features[index].timestamp,
                   'contamination_px': level, 'reference': ref, 'problem': problem,
                   'baseline_details': details, 'full_pose': full, 'full_details': full_details,
                   'pair_geometry_including_comparator_seconds': geometry_seconds}
            if problem is not None and ref is not None:
                row['e0'] = pose_error(problem['baseline'], ref)
            rows.append(row)
    print(json.dumps({'stage': 'collected', 'split': split, 'rows': len(rows),
                      'baseline_failures': sum(r['problem'] is None for r in rows)}), flush=True)
    return rows


def moments(rows, context=None):
    good = [r for r in rows if 'e0' in r and (context is None or r['problem']['context'] == context)]
    if not good:
        raise ValueError('No usable labels in this training/calibration selection')
    result = estimate_joint_moments(np.stack([r['e0'] for r in good]),
                                    np.stack([r['problem']['z'] for r in good]))
    result['count'] = len(good)
    return result


def fit(train_rows, calibration_rows):
    """Frozen context moments; cross-route discrepancies are empirical radii.

    There is only one route per split. We intentionally do not call the
    independent-route bootstrap calibrator or manufacture route confidence.
    """
    fitted = {}
    for context in [0, 1]:
        n_train = sum('e0' in r and r['problem']['context'] == context for r in train_rows)
        n_cal = sum('e0' in r and r['problem']['context'] == context for r in calibration_rows)
        train = moments(train_rows, context if n_train >= 20 else None)
        calibration = moments(calibration_rows, context if n_cal >= 20 else None)
        fitted[context] = {
            'c': train['c'], 'm': train['m'],
            'delta_c': float(np.linalg.norm(calibration['c'] - train['c'], 2)),
            'delta_m': float(np.linalg.norm(calibration['m'] - train['m'], 2)),
            'train_count': train['count'], 'calibration_count': calibration['count'],
            'train_global_fallback': n_train < 20, 'calibration_global_fallback': n_cal < 20,
        }
    return fitted


def metrics(estimate, reference):
    if reference is None:
        return {'reference_available': False, 'valid': estimate is not None,
                'position_error_m': None, 'rotation_error_rad': None, 'pose_loss': None,
                'qualified_5cm_5deg': False}
    if estimate is None or not np.isfinite(estimate).all():
        return {'reference_available': True, 'valid': False,
                'position_error_m': None, 'rotation_error_rad': None, 'pose_loss': None,
                'qualified_5cm_5deg': False}
    e = pose_error(estimate, reference)
    position, angle = float(np.linalg.norm(e[:3])), float(np.linalg.norm(e[3:]))
    return {'reference_available': True, 'valid': True, 'position_error_m': position,
            'rotation_error_rad': angle, 'pose_loss': float(e @ W @ e),
            'qualified_5cm_5deg': position <= .05 and angle <= np.deg2rad(5)}


def evaluate(rows, fitted):
    output = []
    raw = {}
    for row in rows:
        problem = row['problem']
        base = {k: row[k] for k in ('sequence', 'split', 'index', 'timestamp', 'contamination_px',
                                   'pair_geometry_including_comparator_seconds')}
        base['context'] = None if problem is None else problem['context']
        base['candidate_count'] = 0 if problem is None else problem['candidate_count']
        base['trusted_count'] = row['baseline_details']['matches']
        ref = row['reference']
        baseline = None if problem is None else problem['baseline']
        estimates = {'masked_baseline': baseline, 'unmasked_pnp': row['full_pose']}
        diagnostics = {}
        if problem is not None:
            g, z = problem['g'], problem['z']
            head = fitted[problem['context']]
            # This operator-norm inequality is valid if delta_c really bounds
            # the unknown conditional cross moment. Here delta_c is empirical.
            epsilon_a = head['delta_c'] * np.linalg.norm(W @ g, 2)
            for name, (method, robust) in METHODS.items():
                solution = solve_recovery(head['c'], head['m'], g, W,
                    epsilon_a=epsilon_a if robust else 0.,
                    epsilon_m=head['delta_m'] if robust else 0.,
                    budget=4., method=method, max_iter=2500, tol=1e-9)
                delta = g @ solution.q @ z
                # Fixed deployment cap, chosen without test outcomes. Uniform
                # scaling preserves feasibility but this is not a map-level bound.
                alpha = min(1., .03/max(float(np.linalg.norm(delta[:3])), 1e-15),
                            .05/max(float(np.linalg.norm(delta[3:])), 1e-15))
                q = alpha * solution.q
                delta *= alpha
                estimates[name] = product_update(baseline, delta)
                a = -(head['c'] @ W @ g + g.T @ W @ head['c'].T)/2
                if robust: a -= epsilon_a*np.eye(8)
                mm = head['m'] + (head['delta_m'] if robust else 0.)*np.eye(8)
                gain_proxy = 2*np.trace(a@q)-np.trace((g.T@W@g)@q@mm@q)
                diagnostics[name] = {
                    'solver_seconds': solution.seconds, 'fw_gap_before_cap': solution.fw_gap,
                    'iterations': solution.iterations, 'cap_alpha': alpha,
                    'abstained': bool(np.linalg.norm(delta) < 1e-12),
                    'estimated_gain_proxy_after_cap': float(gain_proxy),
                    'epsilon_a': float(epsilon_a if robust else 0.),
                    'epsilon_m': float(head['delta_m'] if robust else 0.),
                    'q_trace': float(np.trace(q)),
                    'q_feasible': bool(solution.diagnostics['feasible']),
                    'reduction_preservation_error': solution.diagnostics['preservation_error'],
                }
            # One unfiltered feasible recovery using trace budget four.
            raw_delta = g @ (.5*np.eye(8)) @ z
            alpha = min(1., .03/max(float(np.linalg.norm(raw_delta[:3])), 1e-15),
                        .05/max(float(np.linalg.norm(raw_delta[3:])), 1e-15))
            estimates['fixed_half_recovery'] = product_update(baseline, alpha*raw_delta)
            diagnostics['fixed_half_recovery'] = {'cap_alpha': alpha,
                'abstained': bool(np.linalg.norm(raw_delta)<1e-12), 'q_trace': 4*alpha}
            prefix = f"p{row['index']}_l{int(row['contamination_px'])}_"
            for name, value in [('g', g), ('z', z), ('baseline', baseline), ('reference', ref)]:
                if value is not None: raw[prefix+name] = value
        else:
            estimates.update({name: None for name in METHODS})
            estimates['fixed_half_recovery'] = None
        for method, pose in estimates.items():
            output.append({**base, 'method': method, **metrics(pose, ref),
                           **diagnostics.get(method, {})})
    return output, raw


def summarize(rows):
    output = []
    for level in LEVELS:
        selection = [r for r in rows if r['contamination_px'] == level]
        base_values = [r['pose_loss'] for r in selection if r['method'] == 'masked_baseline' and r['pose_loss'] is not None]
        baseline_mean = float(np.mean(base_values)) if base_values else None
        for method in sorted(set(r['method'] for r in selection)):
            items = [r for r in selection if r['method'] == method]
            valid = [r for r in items if r['pose_loss'] is not None]
            mean = float(np.mean([r['pose_loss'] for r in valid])) if valid else None
            solved = [r for r in items if 'solver_seconds' in r]
            output.append({'contamination_px': level, 'method': method,
                'pairs': len(items), 'reference_unavailable': sum(not r['reference_available'] for r in items),
                'estimation_failures': sum(not r['valid'] for r in items),
                'qualified_fraction_all_pairs': float(np.mean([r['qualified_5cm_5deg'] for r in items])),
                'position_rmse_m_on_valid': float(np.sqrt(np.mean([r['position_error_m']**2 for r in valid]))) if valid else None,
                'rotation_rmse_rad_on_valid': float(np.sqrt(np.mean([r['rotation_error_rad']**2 for r in valid]))) if valid else None,
                'mean_pose_loss_on_valid': mean,
                'loss_reduction_pct_vs_masked': 100*(baseline_mean-mean)/baseline_mean if mean is not None and baseline_mean else None,
                'abstention_fraction_on_estimated': float(np.mean([r.get('abstained', False) for r in valid])) if method in METHODS else None,
                'cap_fraction_on_estimated': float(np.mean([r.get('cap_alpha', 1.) < 1.-1e-12 for r in valid])) if method in METHODS else None,
                'solver_mean_seconds': float(np.mean([r['solver_seconds'] for r in solved])) if solved else None,
                'solver_p95_seconds': float(np.quantile([r['solver_seconds'] for r in solved], .95)) if solved else None,
                'maximum_fw_gap_before_cap': max((r['fw_gap_before_cap'] for r in solved), default=None),
                'q_feasibility_failures': sum(not r['q_feasible'] for r in solved),
            })
    return output


def main():
    global OUT, DATA
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, default=OUT)
    parser.add_argument('--data-root', type=Path, default=DATA)
    args = parser.parse_args()
    OUT, DATA = args.output, args.data_root
    OUT.mkdir(exist_ok=True)
    protocol = {
        'scope': 'Real TUM RGB-D image geometry, fixed synthetic ROI/corruptions, adjacent-pair pose-only pilot; not ORB-SLAM3 or full SLAM',
        'split_routes': SPLITS, 'corruption_levels_px': LEVELS,
        'corruption': 'Four groupwise Gaussian 2D shifts of excluded ROI observations, same seed/direction across amplitudes',
        'loss_metric_diagonal': np.diag(W).tolist(), 'trace_budget': 4.,
        'increment_cap': {'translation_m': .03, 'right_rotation_rad': .05},
        'solver': {'max_iter': 2500, 'absolute_fw_gap_target': 1e-9},
        'numerical_revision': 'Initial 350-iteration run is retained under results/revisions/rgbd_a_350iter. Raised cap only to address predeclared solver gap; model, split, radii and policy unchanged.',
        'context': 'observed grouped innovation norm/sqrt(candidate count) greater than 3 pixels',
        'calibration': 'Operator norm of train-vs-calibration raw moment differences; no claimed coverage',
        'reference_uncertainty': 'No verified pointwise ground-truth error bound supplied; results are reference-relative',
        'method_names': ['masked_baseline', 'unmasked_pnp', 'fixed_half_recovery']+list(METHODS),
        'failed_pairs': 'Retained with invalid flag; all-pair qualified fraction reports failures. Conditional RMSE has explicit denominator.',
        'alignment': 'Each pair evaluated in its reference camera coordinate frame; no optimized trajectory alignment',
        'independent_test_routes': 1, 'confidence_interval': 'None: temporally dependent frames are not independent routes',
        'source_sha256': hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        'features_seen_before_protocol': 'Four smoke-test pairs from training xyz only',
        'model_test_tuning': False,
    }
    write_json(OUT/'rgbd_a_protocol.json', protocol)
    started = time.perf_counter()
    train = collect('xyz', 'train')
    calibration = collect('rpy', 'calibration')
    fitted = fit(train, calibration)
    serialized = {str(key): {name: value.tolist() if isinstance(value, np.ndarray) else value
                             for name, value in head.items()} for key, head in fitted.items()}
    write_json(OUT/'rgbd_a_frozen_model.json', serialized)
    model_hash = hashlib.sha256((OUT/'rgbd_a_frozen_model.json').read_bytes()).hexdigest()
    # Only after persisting the model do we estimate/evaluate the locked route.
    test = collect('desk', 'test')
    rows, raw = evaluate(test, fitted)
    fields = sorted(set().union(*(row.keys() for row in rows)))
    with (OUT/'rgbd_a_pair_results.csv').open('w', newline='') as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader(); writer.writerows(rows)
    np.savez_compressed(OUT/'rgbd_a_test_geometry.npz', **raw)
    # Retain train/calibration sufficient sample arrays, without copying images.
    evidence = {}
    for split, data in [('train', train), ('calibration', calibration)]:
        valid = [r for r in data if 'e0' in r]
        evidence[split+'_errors'] = np.stack([r['e0'] for r in valid])
        evidence[split+'_innovations'] = np.stack([r['problem']['z'] for r in valid])
        evidence[split+'_contexts'] = np.array([r['problem']['context'] for r in valid])
        evidence[split+'_pair_index'] = np.array([r['index'] for r in valid])
        evidence[split+'_corruption_px'] = np.array([r['contamination_px'] for r in valid])
    np.savez_compressed(OUT/'rgbd_a_training_evidence.npz', **evidence)
    summary = {'protocol': protocol, 'frozen_model_sha256': model_hash,
        'heldout_pairs_distinct': len(test)//len(LEVELS), 'corruption_variants_not_independent_routes': True,
        'rows': len(rows), 'results': summarize(rows),
        'total_run_seconds': time.perf_counter()-started,
        'limitations': [
            'One test route, short stride-3 subsets, no multi-environment inference.',
            'Fixed artificial ROI is not a trained semantic/motion segmentation model.',
            'Train/calibration context moments pool variable G; validity conditional on exact h and G is unverified.',
            'Empirical moment discrepancy does not certify future uncertainty or reference error.',
            'No map, BA, IMU, loop closure or feedback of recovered pose into future matching.',
            'Solver timing excludes upstream image extraction/matching and does not establish real-time performance.',
        ]}
    write_json(OUT/'rgbd_a_summary.json', summary)
    print(json.dumps({'status': 'complete', 'seconds': summary['total_run_seconds'],
                      'test_pairs': summary['heldout_pairs_distinct'], 'rows': len(rows)}), flush=True)


if __name__ == '__main__':
    main()
