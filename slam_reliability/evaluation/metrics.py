"""Reduce repetitions before classifying physical-pair harm, then weight records equally."""
from __future__ import annotations

import json
import math
from itertools import product
from dataclasses import asdict
from collections import deque
import numpy as np
import pandas as pd

from ..contracts.pose import FAILURE_LOSS, canonical
from ..c_v7 import pose_loss
from ..rgbd_backend import invert_pose, pose_error

KEY = ["sequence", "pair", "label_seed", "sampler_seed"]
REPEATS = ["label_seed", "sampler_seed"]
SEED_SCHEDULE = tuple(product((11, 23, 37), (101, 211)))


def observation(estimate, reference, baseline_loss, *, mode="", switched=False):
    trace = estimate.runtime
    error = pose_error(estimate.pose, reference) if estimate.pose is not None and reference is not None else None
    return {
        "input_sha256": estimate.input_sha256, "config_sha256": estimate.config.sha256,
        "config_json": canonical(asdict(estimate.config)),
        "prerequisite_sha256": estimate.prerequisite_sha256, "rng_seed": estimate.seed,
        "pose": canonical(estimate.pose.tolist()) if estimate.pose is not None else "",
        "reference": canonical(reference.tolist()) if reference is not None else "",
        "reference_valid": reference is not None, "pose_valid": estimate.pose is not None,
        "failure_reason": estimate.reason or "", "pose_loss": pose_loss(estimate.pose, reference),
        "baseline_loss": baseline_loss, "inliers": estimate.inlier_count,
        "translation_error_m": None if error is None else float(np.linalg.norm(error[:3])),
        "rotation_error_deg": None if error is None else float(np.rad2deg(np.linalg.norm(error[3:]))),
        "inlier_fraction": estimate.inlier_fraction, "reprojection_rmse_px": estimate.reprojection_rmse_px,
        "end_to_end_seconds": trace.end_to_end_seconds, "incremental_seconds": trace.incremental_seconds,
        "solver_seconds": trace.solver_seconds, "stages": canonical(dict(trace.stages)),
        "mode": mode, "switched": switched,
    }


def aligned(raw, methods=None, repeats=None):
    if raw.empty or raw.duplicated(KEY + ["method"]).any():
        raise ValueError("empty or duplicate evaluation rows")
    methods = set(raw.method) if methods is None else set(methods)
    if set(raw.method) != methods or not raw.groupby(KEY).size().eq(len(methods)).all():
        raise ValueError("unaligned methods")
    for _, block in raw.groupby("sequence"):
        expected = set(map(tuple, block[REPEATS].values)) if repeats is None else set(repeats)
        if set(map(tuple, block[REPEATS].values)) != expected or not (
                block.groupby(["pair", "method"]).size() == len(expected)).all():
            raise ValueError("missing seed/sampler repetitions")
    if not raw.groupby(KEY)[["input_sha256", "reference", "baseline_loss"]].nunique(dropna=False).eq(1).all().all():
        raise ValueError("different physical inputs, references or baseline losses")
    if (not np.isfinite(raw[["pose_loss", "baseline_loss"]]).all().all()
            or (raw[["pose_loss", "baseline_loss"]] < 0).any().any()
            or not raw.loc[~raw.pose_valid, "pose_loss"].eq(FAILURE_LOSS).all()
            or raw.loc[~raw.pose_valid, "failure_reason"].fillna("").eq("").any()):
        raise ValueError("invalid loss or missing failure reason")


def trajectory(raw):
    horizons = (3, 5, 10)
    columns = ["translation_rmse_m", "rotation_rmse_deg"]
    for h in horizons:
        columns.extend([f"h{h}_translation_rmse_m", f"h{h}_rotation_rmse_deg"])
    tr = []
    for keys, d in raw.groupby(["sequence", "method", *REPEATS]):
        est = truth = np.eye(4)
        prior = None
        errors = []
        windows = {h: [] for h in horizons}
        history = deque([(est, truth)], maxlen=max(horizons) + 1)
        for row in d.sort_values("pair").itertuples():
            if prior is not None and row.pair != prior + 1:
                est = truth = np.eye(4)
                history = deque([(est, truth)], maxlen=max(horizons) + 1)
            prior = row.pair
            if not row.pose_valid or not row.reference_valid:
                est = truth = np.eye(4)
                history = deque([(est, truth)], maxlen=max(horizons) + 1)
                continue
            est = est @ np.asarray(json.loads(row.pose))
            truth = truth @ np.asarray(json.loads(row.reference))
            e = pose_error(est, truth)
            errors.append([np.linalg.norm(e[:3]), np.rad2deg(np.linalg.norm(e[3:]))])
            history.append((est, truth))
            for h in horizons:
                if len(history) > h:
                    start, ref_start = history[-h - 1]
                    relative = pose_error(invert_pose(start) @ est, invert_pose(ref_start) @ truth)
                    windows[h].append([np.linalg.norm(relative[:3]), np.rad2deg(np.linalg.norm(relative[3:]))])
        metrics = []
        for samples in (errors, *windows.values()):
            metrics.extend(np.sqrt(np.mean(np.square(samples), axis=0)) if samples else (np.nan, np.nan))
        tr.append((*keys, *metrics))
    return pd.DataFrame(tr, columns=["sequence", "method", *REPEATS, *columns])


def aggregate(raw):
    aligned(raw)
    valid = raw[raw.reference_valid].copy()
    if set(valid.sequence) != set(raw.sequence):
        raise ValueError("record lacks reference-covered physical pairs")
    valid["failure"] = (~valid.pose_valid).astype(int)
    valid["full_fraction"] = valid["mode"].eq("F").astype(float)
    pair = valid.groupby(["sequence", "method", "pair"], as_index=False).agg(
        loss=("pose_loss", "mean"), base=("baseline_loss", "mean"), failure=("failure", "mean"),
        full_fraction=("full_fraction", "mean"), switches=("switched", "mean"))
    gain = pair.base - pair.loss
    pair["harm"] = gain < -1e-12
    pair["severe"] = gain < -.001
    rec = pair.groupby(["sequence", "method"], as_index=False).agg(
        physical_pairs=("pair", "size"), mean_loss=("loss", "mean"), baseline_loss=("base", "mean"),
        pair_harm=("harm", "mean"), pair_severe=("severe", "mean"), estimator_failures=("failure", "sum"),
        failure_rate=("failure", "mean"), full_fraction=("full_fraction", "mean"), mode_switches=("switches", "sum"))
    rec["pair_gain"] = (rec.baseline_loss - rec.mean_loss) / rec.baseline_loss.clip(lower=1e-30)
    runtime = raw.groupby(["sequence", "method"], as_index=False).end_to_end_seconds.mean()
    rec = rec.merge(runtime, validate="one_to_one")
    runs = trajectory(raw)
    if "no_correction" in set(raw.method):
        base = runs[runs.method == "no_correction"].drop(columns="method")
        runs = runs.merge(base, on=["sequence", *REPEATS], suffixes=("", "_base"), validate="many_to_one")
        for axis, col in (("translation", "translation_rmse_m"), ("rotation", "rotation_rmse_deg")):
            denominator = runs[col + "_base"].replace(0, np.nan)
            runs[axis + "_drift_reduction"] = 1 - runs[col] / denominator
    # Propagate any undefined trajectory run through its record metric.
    rec = rec.merge(runs.drop(columns=REPEATS).groupby(["sequence", "method"]).agg(
        lambda x: x.mean(skipna=False)).reset_index(), validate="one_to_one")
    groups = rec.groupby("method")
    summary = groups.mean(numeric_only=True).drop(columns="physical_pairs")
    summary = summary.where(groups[summary.columns.tolist()].count().eq(groups.size(), axis=0))
    summary["records"] = rec.groupby("method").size()
    summary["worst_pair_gain"] = rec.groupby("method").pair_gain.min()
    summary["median_pair_gain"] = rec.groupby("method").pair_gain.median()
    return pair, rec, summary.reset_index()


def runtime_complete(row):
    try:
        stages = json.loads(row.stages)
        inc, total = row.incremental_seconds, row.end_to_end_seconds
        if (not stages or any(not math.isfinite(v) or v <= 0 for v in stages.values())
                or not 0 < inc <= total or not math.isclose(sum(stages.values()), total, rel_tol=1e-9)):
            return False
        method = row.method
        if method.startswith("dual_"):
            required = {"frontend", "baseline", "half", "full", "disagreement_state_selection"}
        elif method.startswith("open3d_"):
            required = {"rgbd_input", "odometry"}
            if method.endswith("_pnp"):
                required.add("pnp_initialization")
        elif method == "half":
            required = {"frontend", "baseline", "half"}
        elif method in {"no_correction", "full", "extra_ransac"}:
            required = {"frontend", {"no_correction": "baseline"}.get(method, method)}
        else:
            required = {"frontend", "opencv"}
            if method.startswith("mask_lm"):
                required.add("baseline")
        return required <= stages.keys()
    except (AttributeError, ValueError, TypeError):
        return False


def efficiency_checks(evidence, sequences):
    if evidence is None:
        return {"independent_efficiency_evidence": False}
    d = evidence.set_index("sequence", verify_integrity=True)
    limits = {"mode_agreement": .90, "important_full_recall": .95, "pair_gain_retention": .95,
              "translation_gain_retention": .95, "rotation_gain_retention": .95,
              "full_computation_reduction": .50, "runtime_reduction": .30}
    checks = {"aligned_efficiency_records": set(d.index) == set(sequences)}
    for metric, limit in limits.items():
        checks[metric] = metric in d and np.isfinite(d[metric]).all() and d[metric].mean() >= limit
    for metric, limit in (("severe_harm", 0.), ("degradation_percentage_points", 1.)):
        checks[metric] = metric in d and np.isfinite(d[metric]).all() and d[metric].max() <= limit
    return checks


def gate(record, raw, *, independent_blind, efficiency_records=None):
    """Gate the frozen Balanced primary. All undefined comparisons fail closed."""
    aligned(raw)
    rows = record.set_index(["method", "sequence"], verify_integrity=True)
    b, h, f = [rows.loc[m].sort_index() for m in ("dual_balanced", "half", "full")]
    if not b.index.equals(h.index) or not b.index.equals(f.index) or set(b.index) != set(raw.sequence):
        raise ValueError("gate requires aligned records")
    independent = independent_blind is True and len(b) >= 6
    pair = {
        "all_record_pair_gain_nonnegative": (b.pair_gain >= -1e-12).all(),
        "pair_advantage_over_half": (b.pair_gain - h.pair_gain).mean() >= .02 - 1e-12,
        "worst_record_better_than_half": b.pair_gain.min() > h.pair_gain.min(),
        "harm_increase_within_limit": (b.pair_harm - h.pair_harm).mean() <= .03 + 1e-12,
        "severe_pair_harm_zero": (b.pair_severe == 0).all(),
        "failure_increase_zero": b.estimator_failures.sum() <= h.estimator_failures.sum(),
    }
    traj = {}
    for axis in ("translation", "rotation"):
        col = axis + "_drift_reduction"
        finite = np.isfinite([b[col], h[col], f[col]]).all()
        traj[axis + "_retention"] = finite and f[col].mean() > 0 and b[col].mean() >= .8 * f[col].mean() - 1e-12
        traj[axis + "_worst_record"] = finite and b[col].min() >= h[col].min() - 1e-12
    times = raw.groupby(["method", "sequence"]).end_to_end_seconds.mean().groupby("method").mean()
    runtime = {"complete_end_to_end": all(runtime_complete(r) for r in raw.itertuples()),
               "runtime_repeats_complete": set(map(tuple, raw[REPEATS].values)) == set(SEED_SCHEDULE)
               and raw.groupby(["sequence", "method", "pair"]).size().eq(len(SEED_SCHEDULE)).all(),
               "balanced_within_2x_full": times["dual_balanced"] <= 2 * times["full"]}
    fields = ["pair_gain", "pair_harm", "pair_severe", "estimator_failures"]
    pair["finite_pair_metrics"] = np.isfinite(b[fields]).all().all() and np.isfinite(h[fields]).all().all()
    pair_go = bool(independent and all(pair.values()))
    traj_go = bool(independent and all(traj.values()))
    time_go = bool(all(runtime.values()))
    local = pair_go and traj_go and time_go
    efficiency = efficiency_checks(efficiency_records, b.index)
    return {"checks": {k: bool(v) for k, v in {**pair, **traj, **runtime}.items()},
            "efficiency_checks": {k: bool(v) for k, v in efficiency.items()},
            "independent_blind": independent, "pairwise_accuracy_passed": pair_go,
            "trajectory_accuracy_passed": traj_go, "runtime_contract_passed": time_go,
            "local_ba_accuracy_go": local, "realtime_deployment_go": bool(local and all(efficiency.values()))}


def standard_pnp_gate(record, raw, primary_method, *, independent_blind):
    """Compare frozen Balanced with the calibration-selected Tier-1 method."""
    aligned(raw)
    rows = record.set_index(["method", "sequence"], verify_integrity=True)
    if primary_method not in rows.index.get_level_values("method"):
        raise ValueError("primary Tier-1 method absent from blind matrix")
    balanced = rows.loc["dual_balanced"].sort_index()
    standard = rows.loc[primary_method].sort_index()
    if not balanced.index.equals(standard.index) or set(balanced.index) != set(raw.sequence):
        raise ValueError("standard baseline gate requires aligned records")
    independent = independent_blind is True and len(balanced) >= 6
    checks = {
        "all_balanced_record_gains_nonnegative": (balanced.pair_gain >= -1e-12).all(),
        "mean_gain_advantage_at_least_2pp": (balanced.pair_gain - standard.pair_gain).mean() >= .02 - 1e-12,
        "worst_record_noninferior": balanced.pair_gain.min() >= standard.pair_gain.min() - 1e-12,
        "harm_increase_within_3pp": (balanced.pair_harm - standard.pair_harm).mean() <= .03 + 1e-12,
        "severe_harm_zero": (balanced.pair_severe == 0).all(),
        "failure_increase_zero": balanced.estimator_failures.sum() <= standard.estimator_failures.sum(),
        "translation_drift_improved": np.isfinite(balanced.translation_drift_reduction).all()
            and np.isfinite(standard.translation_drift_reduction).all()
            and balanced.translation_drift_reduction.mean() > standard.translation_drift_reduction.mean() + 1e-12,
        "rotation_drift_improved": np.isfinite(balanced.rotation_drift_reduction).all()
            and np.isfinite(standard.rotation_drift_reduction).all()
            and balanced.rotation_drift_reduction.mean() > standard.rotation_drift_reduction.mean() + 1e-12,
        "runtime_complete": all(runtime_complete(r) for r in raw[raw.method.isin(
            ["dual_balanced", primary_method])].itertuples()),
    }
    fields = ["pair_gain", "pair_harm", "pair_severe", "estimator_failures",
              "translation_drift_reduction", "rotation_drift_reduction"]
    checks["finite_metrics"] = np.isfinite(balanced[fields]).all().all() and np.isfinite(standard[fields]).all().all()
    times = raw[raw.method.isin(["dual_balanced", primary_method])].groupby("method").end_to_end_seconds.mean()
    return {
        "primary_tier1_method": primary_method,
        "independent_blind": bool(independent),
        "checks": {key: bool(value) for key, value in checks.items()},
        "passed": bool(independent and all(checks.values())),
        "record_equal_pair_gain_advantage": float((balanced.pair_gain - standard.pair_gain).mean()),
        "balanced_worst_pair_gain": float(balanced.pair_gain.min()),
        "standard_worst_pair_gain": float(standard.pair_gain.min()),
        "balanced_runtime_seconds": float(times["dual_balanced"]),
        "standard_runtime_seconds": float(times[primary_method]),
    }
