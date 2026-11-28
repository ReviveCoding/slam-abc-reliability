"""C v7 temporal disagreement and short-horizon teacher utilities.

The module is deliberately independent of ground truth at decision time. Ground
truth is used only for offline evaluation/teacher generation. The online policy
uses half/full endpoint disagreement and temporal persistence.
"""
from __future__ import annotations

from dataclasses import dataclass
from itertools import product
from typing import Iterable, Sequence

import numpy as np
from scipy.spatial.transform import Rotation

from .rgbd_backend import invert_pose, pose_error


EPS = 1e-12


def valid_pose(pose) -> bool:
    if pose is None:
        return False
    a = np.asarray(pose, dtype=float)
    return a.shape == (4, 4) and np.isfinite(a).all()


def pose_difference(half, full) -> np.ndarray:
    """Return a 6D local difference from half to full.

    Translation is expressed in the half-pose local frame and rotation is the
    principal rotvec of half^-1 * full. This is for stability diagnostics, not a
    calibrated covariance coordinate.
    """
    if not valid_pose(half) or not valid_pose(full):
        return np.full(6, np.nan)
    delta = invert_pose(np.asarray(half, float)) @ np.asarray(full, float)
    rot = Rotation.from_matrix(delta[:3, :3]).as_rotvec()
    return np.r_[delta[:3, 3], rot]


def disagreement_stats(half, full, ema=None) -> dict:
    d = pose_difference(half, full)
    if not np.isfinite(d).all():
        return {
            "valid": False,
            "translation_m": np.inf,
            "rotation_rad": np.inf,
            "rotation_deg": np.inf,
            "cosine": -1.0,
            "vector": d,
        }
    t = float(np.linalg.norm(d[:3]))
    r = float(np.linalg.norm(d[3:]))
    if ema is None or not np.isfinite(np.asarray(ema)).all() or np.linalg.norm(ema) <= EPS or np.linalg.norm(d) <= EPS:
        c = 1.0
    else:
        c = float(np.clip(np.dot(d, ema) / (np.linalg.norm(d) * np.linalg.norm(ema) + EPS), -1.0, 1.0))
    return {
        "valid": True,
        "translation_m": t,
        "rotation_rad": r,
        "rotation_deg": float(np.rad2deg(r)),
        "cosine": c,
        "vector": d,
    }


@dataclass(frozen=True)
class DualModeConfig:
    name: str
    translation_threshold_m: float
    rotation_threshold_rad: float
    cosine_threshold: float
    enter_full_frames: int = 1
    leave_full_frames: int = 1
    ema_beta: float = 0.8
    no_correction_on_invalid_half: bool = True

    def __post_init__(self):
        if self.translation_threshold_m <= 0 or self.rotation_threshold_rad <= 0:
            raise ValueError("thresholds must be positive")
        if not -1 <= self.cosine_threshold <= 1:
            raise ValueError("cosine threshold must be in [-1,1]")
        if self.enter_full_frames < 1 or self.leave_full_frames < 1:
            raise ValueError("hysteresis counts must be positive")
        if not 0 <= self.ema_beta < 1:
            raise ValueError("ema_beta must be in [0,1)")


@dataclass
class DualModeState:
    mode: str = "H"
    ema: np.ndarray | None = None
    enter_count: int = 0
    leave_count: int = 0
    mode_duration: int = 0
    switches: int = 0


def _condition(stats: dict, cfg: DualModeConfig) -> bool:
    return bool(
        stats["valid"]
        and stats["translation_m"] <= cfg.translation_threshold_m
        and stats["rotation_rad"] <= cfg.rotation_threshold_rad
        and stats["cosine"] >= cfg.cosine_threshold
    )


def dual_mode_step(half, full, state: DualModeState, cfg: DualModeConfig):
    """Select H/F/N for one relative-pose step and update temporal state."""
    if not valid_pose(half):
        state.mode_duration += 1
        return "N", None, disagreement_stats(half, full, state.ema), state
    stats = disagreement_stats(half, full, state.ema)
    cond = _condition(stats, cfg)

    if state.mode == "F":
        state.leave_count = 0 if cond else state.leave_count + 1
        state.enter_count = 0
        if state.leave_count >= cfg.leave_full_frames:
            state.mode = "H"
            state.switches += 1
            state.mode_duration = 0
            state.leave_count = 0
    else:
        state.enter_count = state.enter_count + 1 if cond else 0
        state.leave_count = 0
        if state.enter_count >= cfg.enter_full_frames and valid_pose(full):
            state.mode = "F"
            state.switches += 1
            state.mode_duration = 0
            state.enter_count = 0

    chosen_mode = state.mode if (state.mode != "F" or valid_pose(full)) else "H"
    chosen = full if chosen_mode == "F" else half
    if stats["valid"]:
        if state.ema is None or not np.isfinite(state.ema).all():
            state.ema = stats["vector"].copy()
        else:
            state.ema = cfg.ema_beta * state.ema + (1.0 - cfg.ema_beta) * stats["vector"]
    state.mode_duration += 1
    return chosen_mode, chosen, stats, state


def run_dual_mode(half_poses: Sequence, full_poses: Sequence, cfg: DualModeConfig):
    if len(half_poses) != len(full_poses):
        raise ValueError("half/full length mismatch")
    state = DualModeState()
    modes, poses, diagnostics = [], [], []
    for i, (h, f) in enumerate(zip(half_poses, full_poses)):
        mode, pose, stats, state = dual_mode_step(h, f, state, cfg)
        modes.append(mode)
        poses.append(pose)
        diagnostics.append({
            "step": i,
            "mode": mode,
            "translation_disagreement_m": stats["translation_m"],
            "rotation_disagreement_deg": stats["rotation_deg"],
            "cosine": stats["cosine"],
            "mode_duration": state.mode_duration,
            "switches_so_far": state.switches,
        })
    return poses, modes, diagnostics, state


def pose_loss(pose, reference, rotation_weight: float = 0.1) -> float:
    if not valid_pose(pose) or not valid_pose(reference):
        return 1.0
    e = pose_error(np.asarray(pose, float), np.asarray(reference, float))
    return float(e[:3] @ e[:3] + rotation_weight * (e[3:] @ e[3:]))


def compose_window(relative: Sequence, references: Sequence):
    if len(relative) != len(references):
        raise ValueError("relative/reference length mismatch")
    est = np.eye(4)
    ref = np.eye(4)
    losses = []
    for p, r in zip(relative, references):
        if not valid_pose(p) or not valid_pose(r):
            return None, None, None
        est = est @ np.asarray(p, float)
        ref = ref @ np.asarray(r, float)
        e = pose_error(est, ref)
        losses.append(float(e[:3] @ e[:3] + 0.1 * (e[3:] @ e[3:])))
    return est, ref, np.asarray(losses, float)


@dataclass(frozen=True)
class TeacherConfig:
    horizon: int
    pair_weight: float = 0.5
    trajectory_weight: float = 0.5
    switch_penalty: float = 0.01
    full_penalty: float = 0.005
    severe_pair_delta: float = 0.001
    beam_width: int = 32


def sequence_objective(
    modes: Sequence[str],
    half: Sequence,
    full: Sequence,
    baseline: Sequence,
    references: Sequence,
    cfg: TeacherConfig,
):
    selected = [f if m == "F" else h for m, h, f in zip(modes, half, full)]
    if any(not valid_pose(p) for p in selected) or any(not valid_pose(r) for r in references):
        return np.inf, {"valid": False, "reason": "invalid_pose"}
    pair = np.asarray([pose_loss(p, r) for p, r in zip(selected, references)], float)
    base = np.asarray([pose_loss(p, r) for p, r in zip(baseline, references)], float)
    if np.any(pair - base > cfg.severe_pair_delta):
        return np.inf, {"valid": False, "reason": "severe_pair_harm"}
    _, _, traj = compose_window(selected, references)
    _, _, base_traj = compose_window(baseline, references)
    if traj is None or base_traj is None:
        return np.inf, {"valid": False, "reason": "invalid_trajectory"}
    pair_ratio = float(np.mean(pair / np.maximum(base, 1e-9)))
    traj_ratio = float(np.mean(traj / np.maximum(base_traj, 1e-9)))
    switches = sum(a != b for a, b in zip(modes[:-1], modes[1:]))
    fulls = sum(m == "F" for m in modes)
    objective = (
        cfg.pair_weight * pair_ratio
        + cfg.trajectory_weight * traj_ratio
        + cfg.switch_penalty * switches
        + cfg.full_penalty * fulls
    )
    return float(objective), {
        "valid": True,
        "pair_ratio": pair_ratio,
        "trajectory_ratio": traj_ratio,
        "switches": int(switches),
        "fulls": int(fulls),
        "pair_mean": float(pair.mean()),
        "trajectory_mean": float(traj.mean()),
    }


def exact_teacher(half, full, baseline, references, cfg: TeacherConfig):
    h = cfg.horizon
    if not (len(half) == len(full) == len(baseline) == len(references) == h):
        raise ValueError("teacher inputs must equal horizon")
    best = None
    for modes in product(("H", "F"), repeat=h):
        obj, details = sequence_objective(modes, half, full, baseline, references, cfg)
        if best is None or obj < best[0]:
            best = (obj, modes, details)
    return best


def beam_teacher(half, full, baseline, references, cfg: TeacherConfig):
    h = cfg.horizon
    if not (len(half) == len(full) == len(baseline) == len(references) == h):
        raise ValueError("teacher inputs must equal horizon")
    beams = [(0.0, tuple())]
    # Use exact partial objective for the prefix. This is not an admissible A*
    # bound, but is deterministic and preserves the best beam_width prefixes.
    for t in range(h):
        cand = []
        prefix_cfg = TeacherConfig(
            horizon=t + 1,
            pair_weight=cfg.pair_weight,
            trajectory_weight=cfg.trajectory_weight,
            switch_penalty=cfg.switch_penalty,
            full_penalty=cfg.full_penalty,
            severe_pair_delta=cfg.severe_pair_delta,
            beam_width=cfg.beam_width,
        )
        for _, modes in beams:
            for m in ("H", "F"):
                nm = modes + (m,)
                obj, details = sequence_objective(
                    nm,
                    half[: t + 1],
                    full[: t + 1],
                    baseline[: t + 1],
                    references[: t + 1],
                    prefix_cfg,
                )
                cand.append((obj, nm, details))
        cand.sort(key=lambda x: (x[0], x[1]))
        beams = [(x[0], x[1]) for x in cand[: cfg.beam_width]]
    best = None
    for _, modes in beams:
        obj, details = sequence_objective(modes, half, full, baseline, references, cfg)
        if best is None or obj < best[0]:
            best = (obj, modes, details)
    return best
