#!/usr/bin/env python3
"""C v6 scale-adaptive / soft / temporal branch-preserving experiments.

This is retrospective on the existing recordings.  Development uses the
pre-existing rpy slice; the six previously observed records are diagnostics,
not blind generalization tests.
"""
from __future__ import annotations

import argparse
from concurrent.futures import ProcessPoolExecutor, as_completed
import csv
import gzip
import json
import os
from pathlib import Path
import sys
import time

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from experiments.run_c_v3 import load_pairs, pair_seed, corrupt_pair, LABEL_SEEDS, W
from slam_reliability.c_v2 import correction_features
from slam_reliability.c_v3 import subset_schedule
from slam_reliability.c_v5 import score_schedule
from slam_reliability.c_v6 import (
    adaptive_thresholds,
    choose_strength_by_crossing,
    choose_strength_by_replay,
    exponential_smooth,
    hard_hysteresis_refinement,
    robust_component_scale,
    soft_hysteresis_refinement,
    residuals_at_pose,
)
from slam_reliability.rgbd_backend import pose_error

HISTORY = ["desk2", "room", "plant"]
PROSPECTIVE = ["fr1_teddy", "fr2_xyz", "fr2_desk"]
SAMPLERS = [101, 211]

# Development pair list already fixed in v3 before v6 design.
DEV_PAIRS = None
p = ROOT / "results" / "v3_c" / "development_fixed_branch_pairs.csv"
if p.exists():
    DEV_PAIRS = set(pd.read_csv(p).pair.astype(int).tolist())

METHODS = [
    "v5_fixed_hyst_a05",
    "scale_hard_25_35_a05",
    "scale_hard_30_40_a025",
    "scale_hard_30_40_a05",
    "scale_hard_30_40_a075",
    "scale_hard_35_45_a05",
    "scale_soft_30_40_a05_t025",
    "scale_soft_30_40_a05_t05",
    "temporal_hard_30_40_a05_b08",
    "temporal_soft_30_40_a05_b08_t05",
    "cross_hard_f005",
    "cross_hard_f01",
    "cross_hard_f02",
    "temporal_cross_f01_step025",
    "replay_k8_g0",
    "replay_k16_g001",
    "replay_k16_g005",
]


def sanitize(v):
    if isinstance(v, dict): return {str(k): sanitize(x) for k, x in v.items()}
    if isinstance(v, (list, tuple)): return [sanitize(x) for x in v]
    if isinstance(v, np.ndarray): return sanitize(v.tolist())
    if isinstance(v, np.generic): return sanitize(v.item())
    if isinstance(v, float) and not np.isfinite(v): return None
    return v


def write_json(path, obj):
    path = Path(path); path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(sanitize(obj), indent=2, allow_nan=False) + "\n")


def write_csv(path, rows):
    path = Path(path); path.parent.mkdir(parents=True, exist_ok=True)
    if not rows:
        return
    fields = []
    seen = set()
    for row in rows:
        for k in row:
            if k not in seen:
                seen.add(k); fields.append(k)
    with path.open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields); w.writeheader(); w.writerows(rows)


def read_trace(path):
    out = {}
    with gzip.open(path, "rt") as f:
        for line in f:
            r = json.loads(line); out[r["pose_key"]] = r
    return out


def cache_spec(tag):
    if tag == "rpy":
        return "development", "development_rpy", "no_action", 0.0
    if tag in HISTORY:
        return "historical", f"history_{tag}", "no_correction", 1.0
    if tag in PROSPECTIVE:
        return "prospective_replay", f"prospective_{tag}", "no_correction", 1.0
    raise ValueError(tag)


def pair_path(tag):
    if tag in PROSPECTIVE:
        return ROOT / "results" / "v3_shared" / f"correspondences_{tag}.npz"
    return ROOT / "results" / "v2_shared" / f"correspondences_{tag}.npz"


def load_cache(tag):
    split, prefix, _, _ = cache_spec(tag)
    root = ROOT / "results" / "v3_c"
    metrics = pd.read_csv(root / f"{prefix}_metrics.csv")
    poses = np.load(root / f"{prefix}_poses.npz")["poses"]
    traces = read_trace(root / f"{prefix}_traces.jsonl.gz")
    return split, metrics, poses, traces


def row_lookup(metrics, poses, traces, pair, seed, sampler, method, strength):
    q = metrics[(metrics.pair == pair) & (metrics.label_seed == seed) &
                (metrics.sampler_seed == sampler) & (metrics.method == method) &
                np.isclose(metrics.strength.astype(float), strength)]
    if len(q) != 1:
        raise ValueError((pair, seed, sampler, method, strength, len(q)))
    r = q.iloc[0]
    pose = poses[int(r.pose_array_index)]
    pose = None if not bool(r.pose_valid) else pose
    tr = traces[r.pose_key]
    mask = np.zeros(int(r.matches), dtype=bool)
    mask[np.asarray(tr["inlier_ids"], dtype=int)] = True
    info = {
        "valid": bool(r.pose_valid),
        "selected_hypothesis": int(r.selected_hypothesis),
        "inliers": int(r.inliers),
        "seconds": float(r.pnp_seconds),
        "online_one_candidate_seconds": float(getattr(r, "online_one_candidate_seconds", r.pnp_seconds)),
    }
    return pose, mask, info


def load_models():
    out = {}
    for seed in LABEL_SEEDS:
        with np.load(ROOT / "results" / "v3_c" / f"frozen_models_seed_{seed}.npz", allow_pickle=False) as a:
            out[seed] = {k: a[k] for k in a.files}
    return out


def correction_pixels(pair, model, alpha):
    injected = corrupt_pair(pair, 1.0)
    if float(alpha) == 0.0:
        return injected.copy()
    f = correction_features(pair["source_pixels"], pair["points"], 1.0)
    return injected - float(alpha) * (f @ model["beta_functional_nominal"])


def pose_loss(pose, reference):
    if pose is None or not np.isfinite(reference).all():
        return None, None, None
    e = pose_error(pose, reference)
    return float(e @ W @ e), float(np.linalg.norm(e[:3])), float(np.rad2deg(np.linalg.norm(e[3:])))


def result_row(tag, split, pair, seed, sampler, method, alpha, pose, mask, info,
               baseline_loss, seconds, **extra):
    loss, te, re = pose_loss(pose, pair["reference"])
    row = {
        "sequence": tag, "split": split, "pair": int(pair["index"]),
        "label_seed": int(seed), "sampler_seed": int(sampler), "method": method,
        "alpha": float(alpha), "pose_valid": pose is not None,
        "reference_valid": bool(np.isfinite(pair["reference"]).all()),
        "pose_loss": loss, "baseline_loss": baseline_loss,
        "selection_loss": 1.0 if loss is None else min(float(loss), 1.0),
        "translation_error_m": te, "rotation_error_deg": re,
        "inliers": 0 if mask is None else int(np.sum(mask)),
        "seconds": float(seconds),
        "failure_reason": None if info is None else info.get("failure_reason"),
    }
    row.update(extra)
    return row


def _evaluate_hard(pair, corrected, bpose, bmask, tin, tout):
    started = time.perf_counter()
    pose, mask, info = hard_hysteresis_refinement(pair["points"], corrected, bpose, bmask,
                                                  tau_in=tin, tau_out=tout)
    return pose, mask, info, time.perf_counter() - started


def _evaluate_soft(pair, corrected, bpose, bmask, tin, tout, temp):
    started = time.perf_counter()
    pose, mask, info, weights = soft_hysteresis_refinement(
        pair["points"], corrected, bpose, bmask, tau_in=tin, tau_out=tout,
        temperature=temp)
    info = {**info, "mean_soft_weight": float(np.mean(weights))}
    return pose, mask, info, time.perf_counter() - started


def process_record(tag):
    os.environ["OPENBLAS_NUM_THREADS"] = "1"; os.environ["OMP_NUM_THREADS"] = "1"
    split, metrics, poses, traces = load_cache(tag)
    _, _, base_method, base_strength = cache_spec(tag)
    pairs = load_pairs(pair_path(tag))
    if tag == "rpy" and DEV_PAIRS:
        pairs = [p for p in pairs if int(p["index"]) in DEV_PAIRS]
    pairs = sorted(pairs, key=lambda x: int(x["index"]))
    models = load_models()
    rows = []
    previous_scale = {s: None for s in SAMPLERS}
    previous_alpha = {(seed, s): None for seed in LABEL_SEEDS for s in SAMPLERS}
    for pnum, pair in enumerate(pairs, 1):
        injected = corrupt_pair(pair, 1.0)
        ids = np.arange(len(pair["points"]), dtype=np.int64)
        for sampler in SAMPLERS:
            sched = subset_schedule(ids, pair_seed(tag, pair["index"], sampler), hypotheses=48, sample_size=6)
            hypotheses = score_schedule(pair["points"], injected, sched, correspondence_ids=ids)
            # Baseline is identical across label seeds but stored per seed.
            bp0, bm0, bi0 = row_lookup(metrics, poses, traces, pair["index"], LABEL_SEEDS[0], sampler,
                                        base_method, base_strength)
            if bp0 is not None:
                base_residual = residuals_at_pose(pair["points"], injected, bp0)
                raw_scale = robust_component_scale(base_residual, bm0)
                smooth_scale = exponential_smooth(raw_scale, previous_scale[sampler], beta=.8)
                previous_scale[sampler] = smooth_scale
            else:
                raw_scale = smooth_scale = 1.0
            for seed in LABEL_SEEDS:
                model = models[seed]
                bpose, bmask, binfo = row_lookup(metrics, poses, traces, pair["index"], seed, sampler,
                                                 base_method, base_strength)
                base_loss, _, _ = pose_loss(bpose, pair["reference"])
                base_seconds = float(binfo.get("online_one_candidate_seconds", binfo.get("seconds", 0.0)))
                rows.append(result_row(tag, split, pair, seed, sampler, "no_correction", 0.0,
                                       bpose, bmask, binfo, base_loss, base_seconds,
                                       raw_scale=raw_scale, smooth_scale=smooth_scale))
                if bpose is None:
                    for method in METHODS:
                        rows.append(result_row(tag, split, pair, seed, sampler, method, 0.0,
                                               None, None, {"failure_reason": "invalid_baseline"},
                                               base_loss, base_seconds,
                                               raw_scale=raw_scale, smooth_scale=smooth_scale))
                    continue
                corrected = {a: correction_pixels(pair, model, a) for a in (0.0, .25, .5, .75, 1.0)}

                def add(method, alpha, result, **extra):
                    pose, mask, info, sec = result
                    rows.append(result_row(tag, split, pair, seed, sampler, method, alpha,
                                           pose, mask, info, base_loss, base_seconds + sec,
                                           raw_scale=raw_scale, smooth_scale=smooth_scale,
                                           tau_in=extra.pop("tau_in", None),
                                           tau_out=extra.pop("tau_out", None), **extra))

                # v5 fixed reference method.
                add("v5_fixed_hyst_a05", .5, _evaluate_hard(pair, corrected[.5], bpose, bmask, 3.0, 4.0),
                    tau_in=3.0, tau_out=4.0)

                for method, ain, aout, alpha in (
                    ("scale_hard_25_35_a05", 2.5, 3.5, .5),
                    ("scale_hard_30_40_a025", 3.0, 4.0, .25),
                    ("scale_hard_30_40_a05", 3.0, 4.0, .5),
                    ("scale_hard_30_40_a075", 3.0, 4.0, .75),
                    ("scale_hard_35_45_a05", 3.5, 4.5, .5),
                ):
                    tin, tout = adaptive_thresholds(raw_scale, ain, aout)
                    add(method, alpha, _evaluate_hard(pair, corrected[alpha], bpose, bmask, tin, tout),
                        tau_in=tin, tau_out=tout)

                tin, tout = adaptive_thresholds(raw_scale, 3.0, 4.0)
                add("scale_soft_30_40_a05_t025", .5,
                    _evaluate_soft(pair, corrected[.5], bpose, bmask, tin, tout, .25),
                    tau_in=tin, tau_out=tout, temperature=.25)
                add("scale_soft_30_40_a05_t05", .5,
                    _evaluate_soft(pair, corrected[.5], bpose, bmask, tin, tout, .5),
                    tau_in=tin, tau_out=tout, temperature=.5)

                tin_t, tout_t = adaptive_thresholds(smooth_scale, 3.0, 4.0)
                add("temporal_hard_30_40_a05_b08", .5,
                    _evaluate_hard(pair, corrected[.5], bpose, bmask, tin_t, tout_t),
                    tau_in=tin_t, tau_out=tout_t, temporal_beta=.8)
                add("temporal_soft_30_40_a05_b08_t05", .5,
                    _evaluate_soft(pair, corrected[.5], bpose, bmask, tin_t, tout_t, .5),
                    tau_in=tin_t, tau_out=tout_t, temperature=.5, temporal_beta=.8)

                for frac, method in ((.005, "cross_hard_f005"), (.01, "cross_hard_f01"), (.02, "cross_hard_f02")):
                    alpha, diag = choose_strength_by_crossing(
                        pair["points"], injected, corrected, bpose,
                        max_hard_fraction=frac)
                    tin, tout = adaptive_thresholds(raw_scale, 3.0, 4.0)
                    if alpha == 0.0:
                        rows.append(result_row(tag, split, pair, seed, sampler, method, 0.0,
                                               bpose, bmask, binfo, base_loss, base_seconds,
                                               raw_scale=raw_scale, smooth_scale=smooth_scale,
                                               tau_in=tin, tau_out=tout,
                                               hard_crossing_fraction=diag[str(alpha)]["hard_crossing_fraction"],
                                               soft_crossing_fraction=diag[str(alpha)]["soft_crossing_fraction"]))
                    else:
                        add(method, alpha, _evaluate_hard(pair, corrected[alpha], bpose, bmask, tin, tout),
                            tau_in=tin, tau_out=tout,
                            hard_crossing_fraction=diag[str(alpha)]["hard_crossing_fraction"],
                            soft_crossing_fraction=diag[str(alpha)]["soft_crossing_fraction"])

                raw_alpha, diag = choose_strength_by_crossing(
                    pair["points"], injected, corrected, bpose,
                    max_hard_fraction=.01)
                prev = previous_alpha[(seed, sampler)]
                if prev is None:
                    temporal_alpha = raw_alpha
                else:
                    temporal_alpha = float(np.clip(raw_alpha, prev - .25, prev + .25))
                    temporal_alpha = min((0., .25, .5, .75, 1.), key=lambda x: abs(x - temporal_alpha))
                previous_alpha[(seed, sampler)] = temporal_alpha
                tin, tout = adaptive_thresholds(smooth_scale, 3.0, 4.0)
                if temporal_alpha == 0.0:
                    rows.append(result_row(tag, split, pair, seed, sampler, "temporal_cross_f01_step025", 0.0,
                                           bpose, bmask, binfo, base_loss, base_seconds,
                                           raw_scale=raw_scale, smooth_scale=smooth_scale,
                                           tau_in=tin, tau_out=tout, raw_alpha=raw_alpha, previous_alpha=prev,
                                           hard_crossing_fraction=diag[str(raw_alpha)]["hard_crossing_fraction"]))
                else:
                    add("temporal_cross_f01_step025", temporal_alpha,
                        _evaluate_hard(pair, corrected[temporal_alpha], bpose, bmask, tin, tout),
                        tau_in=tin, tau_out=tout, raw_alpha=raw_alpha, previous_alpha=prev,
                        hard_crossing_fraction=diag[str(raw_alpha)]["hard_crossing_fraction"])

                for topk, margin, method in ((8, 0.0, "replay_k8_g0"),
                                              (16, .01, "replay_k16_g001"),
                                              (16, .05, "replay_k16_g005")):
                    alpha, diag = choose_strength_by_replay(
                        hypotheses, pair["points"], corrected,
                        binfo["selected_hypothesis"], top_k=topk, minimum_margin=margin)
                    tin, tout = adaptive_thresholds(raw_scale, 3.0, 4.0)
                    selected_diag = diag.get(str(alpha), {})
                    if alpha == 0.0:
                        rows.append(result_row(tag, split, pair, seed, sampler, method, 0.0,
                                               bpose, bmask, binfo, base_loss, base_seconds,
                                               raw_scale=raw_scale, smooth_scale=smooth_scale,
                                               tau_in=tin, tau_out=tout, replay_topk=topk,
                                               replay_minimum_margin=margin, replay_margin=None,
                                               replay_same_hypothesis=False))
                    else:
                        add(method, alpha, _evaluate_hard(pair, corrected[alpha], bpose, bmask, tin, tout),
                            tau_in=tin, tau_out=tout, replay_topk=topk,
                            replay_minimum_margin=margin,
                            replay_margin=selected_diag.get("margin"),
                            replay_same_hypothesis=(selected_diag.get("selected_hypothesis") == binfo["selected_hypothesis"]) if selected_diag else False)
        if pnum % 24 == 0:
            print(json.dumps({"c_v6": tag, "pairs": pnum, "total": len(pairs)}), flush=True)
    return tag, rows


def aggregate(rows):
    df = pd.DataFrame(rows)
    df["eff_loss"] = df["pose_loss"].fillna(1.0)
    df["eff_base"] = df["baseline_loss"].fillna(1.0)
    df["gain"] = df["eff_base"] - df["eff_loss"]
    df["harm"] = df["gain"] < -1e-12
    df["severe"] = df["gain"] < -.001
    df["acted"] = df["alpha"] > 0
    pair = df[df.reference_valid.astype(bool)].groupby(["sequence", "split", "method", "pair"], as_index=False).agg(
        pair_loss=("eff_loss", "mean"), pair_base=("eff_base", "mean"),
        pair_gain=("gain", "mean"), pair_seconds=("seconds", "mean"),
        action_fraction=("acted", "mean"), pose_valid_fraction=("pose_valid", "mean"))
    pair["pair_harm"] = pair.pair_gain < -1e-12
    pair["pair_severe"] = pair.pair_gain < -.001
    summary = []
    for (seq, split, method), g in pair.groupby(["sequence", "split", "method"]):
        summary.append({
            "sequence": seq, "split": split, "method": method, "physical_pairs": len(g),
            "mean_pair_loss": float(g.pair_loss.mean()),
            "loss_reduction_fraction": float(g.pair_gain.sum() / max(g.pair_base.sum(), 1e-30)),
            "pair_harm_fraction": float(g.pair_harm.mean()),
            "pair_severe_fraction": float(g.pair_severe.mean()),
            "mean_action_fraction": float(g.action_fraction.mean()),
            "mean_seconds": float(g.pair_seconds.mean()),
            "pose_valid_fraction": float(g.pose_valid_fraction.mean()),
        })
    return df, pair, pd.DataFrame(summary)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--records", nargs="*", default=["rpy"] + HISTORY + PROSPECTIVE)
    ap.add_argument("--workers", type=int, default=6)
    ap.add_argument("--output", type=Path, default=ROOT / "results" / "v6_c")
    args = ap.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    all_rows = []
    with ProcessPoolExecutor(max_workers=min(args.workers, len(args.records))) as ex:
        futures = {ex.submit(process_record, r): r for r in args.records}
        for fut in as_completed(futures):
            tag, rows = fut.result()
            write_csv(args.output / f"{tag}_rows.csv", rows)
            all_rows.extend(rows)
            print(json.dumps({"c_v6_complete": tag, "rows": len(rows)}), flush=True)
    raw, pair, summary = aggregate(all_rows)
    raw.to_csv(args.output / "all_rows.csv", index=False)
    pair.to_csv(args.output / "pair_metrics.csv", index=False)
    summary.to_csv(args.output / "summary.csv", index=False)
    write_json(args.output / "completion.json", {
        "records": args.records, "rows": len(raw), "pair_rows": len(pair),
        "methods": METHODS, "retrospective": True,
    })


if __name__ == "__main__":
    main()
