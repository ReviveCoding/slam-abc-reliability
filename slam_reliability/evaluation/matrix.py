"""Aligned sparse evaluation with measured prerequisite costs and frozen temporal state."""
from __future__ import annotations

from dataclasses import replace
from pathlib import Path
import json
from time import perf_counter

import cv2
import numpy as np
import pandas as pd

from ..baselines.opencv import OpenCVAdapter, SOLVERS
from ..contracts.pose import ConfigReceipt, PoseEstimate, RuntimeTrace, array_hash
from ..c_v3 import scheduled_pnp, subset_schedule
from ..c_v5 import hysteresis_refinement
from ..c_v7 import DualModeState, dual_mode_step, pose_loss
from ..c_v9 import PROFILES, assert_frozen_profiles
from ..dataset_v9 import sha256_file
from .metrics import SEED_SCHEDULE, aligned, observation
from .recordings import iter_sparse

REPEATS = SEED_SCHEDULE
ROOT = Path(__file__).resolve().parents[2]
CONTROLS = ("no_correction", "half", "full", "extra_ransac", *("dual_" + p for p in PROFILES))


def models():
    assert_frozen_profiles()
    folder = ROOT / "results/v9_models"
    manifest = json.loads((folder / "MODEL_MANIFEST.json").read_text())
    out = {}
    for row in manifest["models"]:
        path = folder / f"frozen_functional_seed_{row['seed']}.npz"
        if sha256_file(path) != row["sha256"]:
            raise ValueError("frozen model hash mismatch")
        with np.load(path, allow_pickle=False) as z:
            out[row["seed"]] = z["beta_functional_nominal"]
    return out


def defaults():
    return {s + "_default": OpenCVAdapter(s) for s in SOLVERS}


def control_estimate(method, p, seed, result, stages, incremental, solver, **settings):
    pose, mask, info = result
    reason = None if pose is not None else (info.get("failure_reason") or "invalid_endpoint")
    config = ConfigReceipt.create(method, "v9_frozen", "opencv-" + cv2.__version__, **settings)
    return PoseEstimate(pose, reason, RuntimeTrace(stages, incremental, solver),
                        p.input_sha256, config, seed, mask, info.get("reprojection_rmse_px"))


def scheduled(method, p, seed, hypotheses, *, features=None, model=None):
    start = perf_counter()
    pixels = p.image_points if model is None else p.image_points - features @ model
    schedule = subset_schedule(np.arange(len(pixels)), seed, hypotheses=hypotheses)
    if (not np.isfinite(p.object_points).all() or not np.isfinite(pixels).all()
            or np.any(p.object_points[:, 2] <= 0)):
        result = (None, np.zeros(len(pixels), bool),
                  {"failure_reason": "invalid_correspondence_depth_or_coordinate", "seconds": None})
    else:
        result = scheduled_pnp(p.object_points, pixels, schedule)
    elapsed = perf_counter() - start
    stage = "baseline" if method == "no_correction" else method
    return control_estimate(method, p, seed, result, ((stage, elapsed),), elapsed, result[2]["seconds"],
                            hypotheses=hypotheses, sample_size=6, threshold_px=3., lm_iterations=20,
                            minimum_inliers=8, model_sha256=array_hash(model) if model is not None else None)


def evaluate_pair(p, features, model, seed, states, adapters, frontend_seconds, *, controls=True):
    base = scheduled("no_correction", p, seed, 48)
    results = {"no_correction": (base, "", False)}
    if controls:
        full = scheduled("full", p, seed, 48, features=features, model=model)
        results["full"] = (full, "F", False)
        results["extra_ransac"] = (scheduled("extra_ransac", p, seed, 144), "", False)
        start = perf_counter()
        corrected = p.image_points - .5 * (features @ model)
        if base.pose is None:
            result = (None, base.mask, {"failure_reason": "invalid_baseline"})
            half_solver = None
        else:
            begin = perf_counter()
            result = hysteresis_refinement(p.object_points, corrected, base.pose, base.mask, tau_in=3., tau_out=4.)
            half_solver = perf_counter() - begin
        elapsed = perf_counter() - start
        stages = base.runtime.stages + (("half", elapsed),)
        half = control_estimate("half", p, seed, result, stages, elapsed, half_solver,
                                alpha=.5, tau_in=3., tau_out=4., model_sha256=array_hash(model))
        results["half"] = (half, "H", False)
        for name, profile in PROFILES.items():
            state = states[name]
            switches = state.switches
            start = perf_counter()
            mode, pose, _, _ = dual_mode_step(half.pose, full.pose, state, profile.config())
            select = perf_counter() - start
            selected = full if mode == "F" else half
            stages = half.runtime.stages + full.runtime.stages + (("disagreement_state_selection", select),)
            trace = RuntimeTrace(stages, elapsed + full.runtime.end_to_end_seconds + select,
                                 sum(v or 0. for v in (base.runtime.solver_seconds, half_solver,
                                                       full.runtime.solver_seconds)) or None)
            config = ConfigReceipt.create("dual_" + name, "v9_frozen", "opencv-" + cv2.__version__,
                                          profile_sha256=profile.sha256(), half_sha256=half.config.sha256,
                                          full_sha256=full.config.sha256)
            results["dual_" + name] = (replace(selected, pose=pose, config=config, runtime=trace),
                                        mode, switches != state.switches)
    for key, adapter in adapters.items():
        prior = base if adapter.solver == "mask_lm" else None
        results[key] = (adapter.estimate(p, seed, baseline=prior), "", False)
    return {k: (replace(e, runtime=e.runtime.with_prefix((("frontend", frontend_seconds),))), mode, switched)
            for k, (e, mode, switched) in results.items()}


def sparse_matrix(records, adapters, *, controls=True, inputs=iter_sparse):
    model = models()
    rows = []
    for record in records:
        states = {repeat: {name: DualModeState() for name in PROFILES} for repeat in REPEATS}
        for i, p, f, ref, frontend in inputs(record):
            for label, sampler in REPEATS:
                outputs = evaluate_pair(p, f, model[label], sampler * 1000003 + i, states[label, sampler],
                                        adapters, frontend, controls=controls)
                base = pose_loss(outputs["no_correction"][0].pose, ref)
                for method, (estimate, mode, switched) in outputs.items():
                    rows.append({"sequence": record["canonical_id"], "pair": i, "label_seed": label,
                                 "sampler_seed": sampler, "method": method,
                                 **observation(estimate, ref, base, mode=mode, switched=switched)})
    raw = pd.DataFrame(rows)
    aligned(raw, {*adapters, *(CONTROLS if controls else ("no_correction",))}, REPEATS)
    return raw
