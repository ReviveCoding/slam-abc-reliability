#!/usr/bin/env python3
"""Regret-weighted nested record-LORO pre-gate for v9.

The target is the frozen Balanced post-gate. False negatives on Full frames are
weighted by the offline cost of replacing Full with Half over a five-step
teacher horizon. The script remains development-only and makes no blind claim.
"""
from __future__ import annotations

import argparse
from dataclasses import dataclass
from itertools import product
import json
from pathlib import Path
import sys

import numpy as np
import pandas as pd
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from experiments.run_v7_trajectory import compose
from slam_reliability.c_v7 import TeacherConfig, pose_loss, sequence_objective, valid_pose

RECORDS = ["desk2", "room", "plant", "fr1_teddy", "fr2_xyz", "fr2_desk"]
STATIC = [
    "baseline_inliers", "half_inliers", "half_baseline_jaccard", "half_retained",
    "half_added", "half_removed", "half_p95_residual", "baseline_reprojection_rmse",
    "matches", "depth_mean", "depth_cv", "image_spread", "correction_mean_px",
    "correction_max_px", "b2h_translation_m", "b2h_rotation_deg",
]
TREND = [
    "baseline_inliers", "half_inliers", "half_baseline_jaccard",
    "baseline_reprojection_rmse", "correction_mean_px", "correction_max_px",
    "b2h_translation_m", "b2h_rotation_deg", "depth_cv", "image_spread",
]
THRESHOLDS = np.round(np.arange(0.1, 0.901, 0.1), 2)
SENTINELS = [0, 5, 10, 20]


@dataclass(frozen=True)
class Spec:
    name: str
    c: float
    gamma: float


SPECS = [
    Spec(f"logistic_c{c:g}_g{g:g}", c, g)
    for c in (0.05, 0.2, 1.0)
    for g in (0.0, 2.0, 5.0, 10.0)
]


def engineer(d: pd.DataFrame):
    out = []
    for _, g in d.groupby("sequence", sort=False):
        g = g.sort_values("pair_position").copy()
        g["log_pair_position"] = np.log1p(g.pair_position.astype(float))
        for col in TREND:
            lag = g[col].shift(1)
            prior = g[col].shift(1).rolling(3, min_periods=1).mean()
            g[f"{col}_lag1"] = lag
            g[f"{col}_delta1"] = g[col] - lag
            g[f"{col}_prior3"] = prior
            g[f"{col}_vs_prior3"] = g[col] - prior
        out.append(g)
    temporal = ["log_pair_position"] + [f"{c}_{s}" for c in TREND for s in ("lag1", "delta1", "prior3", "vs_prior3")]
    return pd.concat(out, ignore_index=True), STATIC + temporal


def make_model(spec: Spec):
    return Pipeline([
        ("i", SimpleImputer(strategy="median")),
        ("z", StandardScaler()),
        ("m", LogisticRegression(C=spec.c, class_weight="balanced", max_iter=4000)),
    ])


def fit_model(model, x, y, weights):
    model.fit(x, y, m__sample_weight=np.asarray(weights, float))
    return model


def sentinel_mask(prob, threshold, sentinel):
    mask = np.asarray(prob >= threshold, bool).copy()
    if sentinel <= 0:
        return mask
    age = 0
    for i in range(len(mask)):
        if mask[i] or age >= sentinel - 1:
            mask[i] = True
            age = 0
        else:
            age += 1
    return mask


def load_balanced_data():
    f = pd.read_csv(ROOT / "results/v7_pair_cache/all_features.csv")
    f = f[(f.label_seed == 11) & (f.sampler_seed == 101)].copy()
    t = pd.read_csv(ROOT / "results/v7_trajectory/pair_rows.csv")
    t = t[(t.label_seed == 11) & (t.sampler_seed == 101) & (t.method == "dual_balanced")][
        ["sequence", "pair", "mode"]
    ]
    d = f.merge(t, on=["sequence", "pair"], validate="one_to_one")
    d["target"] = (d["mode"] == "F").astype(int)
    return engineer(d)


def record_arrays(tag: str):
    z = np.load(ROOT / f"results/v7_pair_cache/{tag}.npz")
    si = int(np.flatnonzero(z["label_seeds"] == 11)[0])
    ki = int(np.flatnonzero(z["sampler_seeds"] == 101)[0])
    return {
        "refs": z["references"],
        "base": z["baseline"][si, ki],
        "half": z["half"][si, ki],
        "full": z["full"][si, ki],
    }


def best_forced_first(half, full, base, refs, first: str) -> float:
    h = len(half)
    cfg = TeacherConfig(horizon=h, pair_weight=.5, trajectory_weight=.5, switch_penalty=.01, full_penalty=.005)
    best = np.inf
    for tail in product(("H", "F"), repeat=max(h - 1, 0)):
        modes = (first,) + tail
        obj, _ = sequence_objective(modes, half, full, base, refs, cfg)
        best = min(best, obj)
    return float(best)


def compute_importance(d: pd.DataFrame) -> pd.DataFrame:
    """Combine immediate Full-vs-Half gain with the stored H=5 teacher regret.

    The teacher regret is the difference between an all-H sequence and the
    already audited best balanced teacher sequence. This avoids re-enumerating
    all 32 sequences for every nested fit while preserving a short-horizon
    signal for important Full decisions.
    """
    teacher = pd.read_csv(ROOT / "results/v7_teacher/all_teacher.csv")
    teacher = teacher[(teacher.horizon == 5) & (teacher.profile == "balanced")].copy()
    teacher = teacher[["sequence", "start_position", "teacher_first", "objective"]]
    lookup = {(r.sequence, int(r.start_position)): r for r in teacher.itertuples(index=False)}
    rows = []
    for tag in RECORDS:
        a = record_arrays(tag)
        g = d[d.sequence == tag].sort_values("pair_position")
        n = len(g)
        for j, row in enumerate(g.itertuples(index=False)):
            base_loss = max(float(row.baseline_loss), 1e-9)
            pair_regret = max(0.0, float(row.half_loss - row.full_loss) / base_loss)
            traj_regret = 0.0
            tr = lookup.get((tag, j))
            if tr is not None and tr.teacher_first == "F" and j + 5 <= n:
                sl = slice(j, j + 5)
                cfg = TeacherConfig(horizon=5, pair_weight=.5, trajectory_weight=.5, switch_penalty=.01, full_penalty=.005)
                all_h, _ = sequence_objective(("H",) * 5, a["half"][sl], a["full"][sl], a["base"][sl], a["refs"][sl], cfg)
                if np.isfinite(all_h) and np.isfinite(float(tr.objective)):
                    traj_regret = max(0.0, float(all_h - tr.objective))
            rows.append({
                "sequence": tag,
                "pair": int(row.pair),
                "pair_position": int(row.pair_position),
                "pair_regret": pair_regret,
                "trajectory_regret": traj_regret,
                "importance_raw": pair_regret + traj_regret,
            })
    r = pd.DataFrame(rows)
    positive = r.importance_raw.to_numpy(float)
    order = pd.Series(positive).rank(method="average", pct=True).to_numpy(float)
    r["importance_norm"] = np.where(positive > 0, order, 0.0)
    return r


def make_cache(tag: str, frame: pd.DataFrame):
    a = record_arrays(tag)
    refs, base, half, full = a["refs"], a["base"], a["half"], a["full"]
    target = frame.sort_values("pair_position").target.to_numpy(int)
    target_poses = np.where(target[:, None, None] == 1, full, half)
    target_modes = np.where(target == 1, "F", "H")
    valid = np.asarray([valid_pose(x) for x in refs])
    bl = np.asarray([pose_loss(x, r) for x, r in zip(base, refs)])
    hl = np.asarray([pose_loss(x, r) for x, r in zip(half, refs)])
    fl = np.asarray([pose_loss(x, r) for x, r in zip(full, refs)])
    den = max(float(bl[valid].sum()), 1e-30)
    target_loss = np.where(target == 1, fl, hl)
    target_pair_gain = float((bl[valid] - target_loss[valid]).sum() / den)
    base_traj, _ = compose(list(base), refs, None, None)
    target_traj, _ = compose(list(target_poses), refs, target_modes, None)
    return {
        **a,
        "target": target,
        "valid": valid,
        "bl": bl,
        "hl": hl,
        "fl": fl,
        "den": den,
        "target_pair_gain": target_pair_gain,
        "base_traj": base_traj,
        "target_tr": float(1 - target_traj["translation_rmse_m"] / base_traj["translation_rmse_m"]),
        "target_rr": float(1 - target_traj["rotation_rmse_deg"] / base_traj["rotation_rmse_deg"]),
    }


def cheap_eval(cache, prob, threshold, sentinel, importance):
    compute = sentinel_mask(prob, threshold, sentinel)
    selected_full = compute & (cache["target"] == 1)
    loss = np.where(selected_full, cache["fl"], cache["hl"])
    v = cache["valid"]
    gain = float((cache["bl"][v] - loss[v]).sum() / cache["den"])
    delta = loss[v] - cache["bl"][v]
    target_full = cache["target"] == 1
    imp = 1.0 + 10.0 * np.asarray(importance, float)
    denom = float(np.sum(imp[target_full]))
    weighted_recall = float(np.sum(imp[target_full] * compute[target_full]) / denom) if denom else 1.0
    positive_regret = np.asarray(importance, float) * target_full
    regret_total = float(positive_regret.sum())
    captured = float((positive_regret * compute).sum() / regret_total) if regret_total > 0 else 1.0
    return {
        "compute_fraction": float(compute.mean()),
        "compute_reduction": float(1 - compute.mean()),
        "mode_agreement": float(np.mean(selected_full == target_full)),
        "important_full_recall": weighted_recall,
        "regret_capture": captured,
        "pair_gain": gain,
        "pair_retention": gain / max(cache["target_pair_gain"], 1e-12),
        "pair_harm": float(np.mean(delta > 1e-12)),
        "pair_severe": float(np.mean(delta > 1e-3)),
        "worst_pair_gain_degradation": float(cache["target_pair_gain"] - gain),
        "mask": selected_full,
    }


def trajectory_eval(cache, mask):
    poses = [cache["full"][i] if mask[i] and valid_pose(cache["full"][i]) else cache["half"][i] for i in range(len(mask))]
    modes = np.where(mask, "F", "H")
    traj, _ = compose(poses, cache["refs"], modes, None)
    tr = float(1 - traj["translation_rmse_m"] / cache["base_traj"]["translation_rmse_m"])
    rr = float(1 - traj["rotation_rmse_deg"] / cache["base_traj"]["rotation_rmse_deg"])
    return {
        "translation_drift_reduction": tr,
        "rotation_drift_reduction": rr,
        "translation_retention": tr / max(cache["target_tr"], 1e-12),
        "rotation_retention": rr / max(cache["target_rr"], 1e-12),
    }


def summarize(rows, trajectory=False):
    d = pd.DataFrame(rows)
    mean_cols = [
        "compute_fraction", "compute_reduction", "mode_agreement", "important_full_recall",
        "regret_capture", "pair_gain", "pair_retention", "pair_harm", "pair_severe",
    ]
    out = {k: float(d[k].mean()) for k in mean_cols}
    out.update({
        "min_important_full_recall": float(d.important_full_recall.min()),
        "min_regret_capture": float(d.regret_capture.min()),
        "min_pair_retention": float(d.pair_retention.min()),
        "worst_pair_gain": float(d.pair_gain.min()),
        "max_pair_severe": float(d.pair_severe.max()),
        "max_worst_degradation": float(d.worst_pair_gain_degradation.max()),
    })
    if trajectory:
        for k in ["translation_retention", "rotation_retention", "translation_drift_reduction", "rotation_drift_reduction"]:
            out[k] = float(d[k].mean())
        out["min_translation_retention"] = float(d.translation_retention.min())
        out["min_rotation_retention"] = float(d.rotation_retention.min())
    return out


def pass_pair(s):
    return bool(
        s["compute_reduction"] >= .50
        and s["important_full_recall"] >= .95
        and s["regret_capture"] >= .95
        and s["pair_retention"] >= .95
        and s["min_pair_retention"] >= .85
        and s["max_pair_severe"] <= 1e-12
        and s["max_worst_degradation"] <= .01
    )


def pass_traj(s):
    return bool(
        s["translation_retention"] >= .95
        and s["rotation_retention"] >= .95
        and s["min_translation_retention"] >= .85
        and s["min_rotation_retention"] >= .85
    )


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--output", type=Path, default=ROOT / "results/v9_pregate")
    args = ap.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    D, features = load_balanced_data()
    importance = compute_importance(D)
    D = D.merge(importance, on=["sequence", "pair", "pair_position"], validate="one_to_one")
    importance.to_csv(args.output / "full_importance.csv", index=False)
    caches = {r: make_cache(r, D[D.sequence == r]) for r in RECORDS}

    outer_rows, selected_rows, checked_rows = [], [], []
    for outer in RECORDS:
        train_records = [r for r in RECORDS if r != outer]
        oof_by_spec = {}
        for spec in SPECS:
            parts = []
            for inner in train_records:
                tr = D[(D.sequence != outer) & (D.sequence != inner)].copy()
                te = D[D.sequence == inner].sort_values("pair_position").copy()
                weights = 1.0 + spec.gamma * tr.importance_norm.to_numpy(float) * tr.target.to_numpy(float)
                model = fit_model(make_model(spec), tr[features], tr.target, weights)
                te["prob"] = model.predict_proba(te[features])[:, 1]
                parts.append(te[["sequence", "pair_position", "target", "importance_norm", "prob"]])
            oof_by_spec[spec.name] = pd.concat(parts, ignore_index=True)

        candidates = []
        for spec in SPECS:
            oof = oof_by_spec[spec.name]
            for threshold in THRESHOLDS:
                for sentinel in SENTINELS:
                    rows = []
                    for r in train_records:
                        g = oof[oof.sequence == r].sort_values("pair_position")
                        q = cheap_eval(caches[r], g.prob.to_numpy(), threshold, sentinel, g.importance_norm.to_numpy())
                        q["sequence"] = r
                        rows.append(q)
                    s = summarize(rows)
                    candidates.append({
                        "outer": outer, "model": spec.name, "threshold": float(threshold),
                        "sentinel": int(sentinel), "pair_pass": pass_pair(s), **s,
                    })

        pair_good = [c for c in candidates if c["pair_pass"]]
        ranked = sorted(
            pair_good or candidates,
            key=lambda x: (
                not x["pair_pass"],
                -min(x["important_full_recall"], x["regret_capture"], x["pair_retention"]),
                x["compute_fraction"],
                -x["pair_gain"],
            ),
        )[:20]
        checked = []
        for cand in ranked:
            oof = oof_by_spec[cand["model"]]
            rows = []
            for r in train_records:
                g = oof[oof.sequence == r].sort_values("pair_position")
                q = cheap_eval(caches[r], g.prob.to_numpy(), cand["threshold"], cand["sentinel"], g.importance_norm.to_numpy())
                q.update(trajectory_eval(caches[r], q["mask"]))
                q["sequence"] = r
                rows.append(q)
            s = summarize(rows, True)
            z = {**cand, **{f"traj_{k}": v for k, v in s.items()}}
            z["traj_pass"] = pass_traj(s)
            checked.append(z)
        passing = [x for x in checked if x["pair_pass"] and x["traj_pass"]]
        if passing:
            selected = min(passing, key=lambda x: (x["compute_fraction"], -x["important_full_recall"], -x["pair_gain"]))
            reason = "all_inner_efficiency_constraints_passed"
        else:
            def score(x):
                return (
                    min(
                        x.get("traj_important_full_recall", 0),
                        x.get("traj_regret_capture", 0),
                        x.get("traj_pair_retention", 0),
                        x.get("traj_translation_retention", 0),
                        x.get("traj_rotation_retention", 0),
                    ),
                    x.get("traj_pair_gain", -1e9),
                    -x["compute_fraction"],
                )
            selected = max(checked, key=score)
            reason = "no_inner_candidate_passed; selected_maximum_minimum_fidelity"

        spec = next(s for s in SPECS if s.name == selected["model"])
        tr = D[D.sequence != outer].copy()
        te = D[D.sequence == outer].sort_values("pair_position").copy()
        weights = 1.0 + spec.gamma * tr.importance_norm.to_numpy(float) * tr.target.to_numpy(float)
        model = fit_model(make_model(spec), tr[features], tr.target, weights)
        prob = model.predict_proba(te[features])[:, 1]
        q = cheap_eval(caches[outer], prob, selected["threshold"], selected["sentinel"], te.importance_norm.to_numpy())
        q.update(trajectory_eval(caches[outer], q["mask"]))
        q.update({
            "sequence": outer, "model": spec.name, "threshold": selected["threshold"],
            "sentinel": selected["sentinel"], "selection_reason": reason,
            "inner_pair_pass": bool(selected["pair_pass"]), "inner_traj_pass": bool(selected["traj_pass"]),
        })
        q.pop("mask")
        outer_rows.append(q)
        selected_rows.append({k: q[k] for k in ["sequence", "model", "threshold", "sentinel", "selection_reason", "inner_pair_pass", "inner_traj_pass"]})
        checked_rows.extend(checked)

    O = pd.DataFrame(outer_rows)
    O.to_csv(args.output / "outer_record_results.csv", index=False)
    pd.DataFrame(selected_rows).to_csv(args.output / "outer_selected_configs.csv", index=False)
    pd.DataFrame(checked_rows).to_csv(args.output / "inner_checked_candidates.csv", index=False)
    summary = summarize(outer_rows, True)
    checks = {
        "full_computation_reduction": summary["compute_reduction"] >= .50,
        "important_full_recall": summary["important_full_recall"] >= .95,
        "regret_capture": summary["regret_capture"] >= .95,
        "pair_gain_retention": summary["pair_retention"] >= .95,
        "translation_gain_retention": summary["translation_retention"] >= .95,
        "rotation_gain_retention": summary["rotation_retention"] >= .95,
        "severe_harm_zero": summary["max_pair_severe"] <= 1e-12,
        "worst_record_degradation": summary["max_worst_degradation"] <= .01,
    }
    payload = {
        "status": "pass" if all(checks.values()) else "no-go",
        "development_only": True,
        "blind_test": False,
        "method": "regret-weighted nested record-LORO logistic pre-gate",
        "records": RECORDS,
        "features": features,
        "forbidden_features_absent": all(x not in features for x in ["remaining_episode_fraction", "reference_pose", "future_loss", "future_mode"]),
        "summary": summary,
        "checks": checks,
        "selected_configs": selected_rows,
    }
    (args.output / "summary.json").write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    print(O.to_string(index=False))
    print(json.dumps(payload, indent=2))


if __name__ == "__main__":
    main()
