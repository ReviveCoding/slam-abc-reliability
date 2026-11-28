"""Independent readback of exported denominators, pose losses and record-equal summaries."""
from collections import defaultdict
import json
from math import isclose, sqrt
from statistics import mean, median

import numpy as np
import pandas as pd

from ..contracts.pose import FAILURE_LOSS, digest, rigid
from ..rgbd_backend import pose_error
from .artifacts import read_receipt
from .metrics import runtime_complete


def close(actual, expected, label):
    if not isclose(float(actual), float(expected), rel_tol=1e-9, abs_tol=1e-12):
        raise ValueError(f"{label}: {actual} differs from {expected}")


def loss(p, r):
    if p is None or r is None:
        return FAILURE_LOSS
    e = pose_error(p, r)
    return float(np.dot(e[:3], e[:3]) + .1 * np.dot(e[3:], e[3:]))


def check_trajectories(tracks, records):
    """Independently compose contiguous segments and compare run-equal record metrics."""
    run_rmse = {}
    for key, observations in tracks.items():
        pose = ref = np.eye(4)
        last = None
        squared = []
        for pair, step, target in sorted(observations, key=lambda row: row[0]):
            if step is None or target is None or last != pair - 1:
                pose = ref = np.eye(4)
            last = pair
            if step is None or target is None:
                continue
            pose, ref = pose @ step, ref @ target
            err = pose_error(pose, ref)
            squared.append((sum(err[:3] ** 2), sum(np.rad2deg(err[3:]) ** 2)))
        run_rmse[key] = [sqrt(mean(col)) for col in zip(*squared)] if squared else [np.nan, np.nan]
    for (seq, method), record in records.iterrows():
        runs = {repeat: v for (s, m, repeat), v in run_rmse.items() if (s, m) == (seq, method)}
        for i, col in enumerate(("translation_rmse_m", "rotation_rmse_deg")):
            metrics = {col: mean(v[i] for v in runs.values())}
            if (seq, "no_correction") in records.index:
                reductions = []
                for repeat, value in runs.items():
                    base = run_rmse[seq, "no_correction", repeat][i]
                    reductions.append(1 - value[i] / base if base > 0 else np.nan)
                metrics[col.split("_")[0] + "_drift_reduction"] = mean(reductions)
            for metric, value in metrics.items():
                if np.isfinite(value):
                    close(record[metric], value, metric)
                elif record[metric] != "":
                    raise ValueError("undefined trajectory metric must remain missing")


def audit_matrix(folder, expected_methods, repeats, *, expected_physical=None):
    receipt = read_receipt(folder, "completion.json")
    def read(name):
        return pd.read_csv(folder / name, float_precision="round_trip", keep_default_na=False,
                           low_memory=False)
    raw = read("pair_rows.csv")
    records = read("record_metrics.csv").set_index(["sequence", "method"], verify_integrity=True)
    summary = read("summary.csv").set_index("method", verify_integrity=True)
    pairs = read("physical_pairs.csv").set_index(["sequence", "method", "pair"], verify_integrity=True)
    seen = defaultdict(set)
    values = defaultdict(list)
    identities = {}
    tracks = defaultdict(list)
    times = defaultdict(list)
    for r in raw.itertuples():
        key = (r.sequence, r.method, r.pair)
        repeat = (r.label_seed, r.sampler_seed)
        if digest(json.loads(r.config_json)) != r.config_sha256:
            raise ValueError("configuration hash mismatch")
        if repeat in seen[key] or not runtime_complete(r):
            raise ValueError("duplicate repeat or incomplete runtime")
        seen[key].add(repeat)
        physical = (r.sequence, r.pair, repeat)
        fingerprint = (r.input_sha256, r.reference, r.baseline_loss)
        if identities.setdefault(physical, fingerprint) != fingerprint:
            raise ValueError("unaligned physical inputs")
        p = np.asarray(json.loads(r.pose)) if r.pose else None
        ref = np.asarray(json.loads(r.reference)) if r.reference else None
        if (r.pose_valid != (p is not None) or r.reference_valid != (ref is not None)
                or bool(r.pose_valid) != bool(rigid(p)) or bool(r.reference_valid) != bool(rigid(ref))
                or (p is None) != bool(r.failure_reason)):
            raise ValueError("invalid pose or failure receipt")
        close(r.pose_loss, loss(p, ref), "pose loss")
        tracks[r.sequence, r.method, repeat].append((r.pair, p, ref))
        times[r.sequence, r.method].append(r.end_to_end_seconds)
        if r.method == "no_correction":
            close(r.baseline_loss, r.pose_loss, "baseline loss")
        if hasattr(r, "baseline_pose"):
            base = np.asarray(json.loads(r.baseline_pose)) if r.baseline_pose else None
            close(r.baseline_loss, loss(base, ref), "dense reference baseline")
        if r.reference_valid:
            values[key].append((r.pose_loss, r.baseline_loss, int(not r.pose_valid)))
    physical_keys = {(s, p) for s, _, p in seen}
    if expected_physical is not None and expected_physical != physical_keys:
        raise ValueError("matrix differs from sealed physical-pair schedule")
    if set(seen) != {(s, m, p) for s, p in physical_keys for m in expected_methods} or any(
            obs != set(repeats) for obs in seen.values()):
        raise ValueError("missing expected method or repeat")
    if set(values) != set(pairs.index):
        raise ValueError("physical-pair denominator differs")
    by_record = defaultdict(list)
    for key, rows in values.items():
        pl, bl, fail = map(mean, zip(*rows))
        harm, severe = pl > bl + 1e-12, pl > bl + .001
        for name, value in dict(loss=pl, base=bl, failure=fail, harm=harm, severe=severe).items():
            close(pairs.loc[key, name], value, name)
        by_record[key[:2]].append((pl, bl, fail, harm, severe))
    if set(by_record) != set(records.index) or set(summary.index) != set(expected_methods):
        raise ValueError("record or method denominator differs")
    check_trajectories(tracks, records)
    by_method = defaultdict(list)
    for key, rows in by_record.items():
        pl, bl, fail, harm, severe = map(mean, zip(*rows))
        metrics = {"mean_loss": pl, "baseline_loss": bl, "estimator_failures": fail * len(rows),
                   "failure_rate": fail, "pair_harm": harm, "pair_severe": severe,
                   "pair_gain": (bl - pl) / max(bl, 1e-30), "end_to_end_seconds": mean(times[key])}
        close(records.loc[key, "physical_pairs"], len(rows), "physical count")
        for name, v in metrics.items():
            close(records.loc[key, name], v, name)
        by_method[key[1]].append(metrics)
    for method, rows in by_method.items():
        for name in rows[0]:
            close(summary.loc[method, name], mean(r[name] for r in rows), "summary " + name)
        gains = [r["pair_gain"] for r in rows]
        close(summary.loc[method, "worst_pair_gain"], min(gains), "worst gain")
        close(summary.loc[method, "median_pair_gain"], median(gains), "median gain")
        close(summary.loc[method, "records"], len(rows), "record count")
    return {"family": receipt["family"], "observations": len(raw), "physical_method_pairs": len(values),
            "retained_failures": int((~raw.pose_valid).sum()), "methods": len(summary)}
