"""Frozen v9 dual-mode profiles and evaluation gates."""
from __future__ import annotations

from dataclasses import asdict, dataclass
import hashlib
import json
from typing import Iterable, Mapping

import numpy as np

from .c_v7 import DualModeConfig, run_dual_mode


@dataclass(frozen=True)
class FrozenProfile:
    name: str
    translation_threshold_m: float
    rotation_threshold_deg: float
    cosine_threshold: float
    enter_full_frames: int = 3
    leave_full_frames: int = 2
    ema_beta: float = 0.8

    def config(self) -> DualModeConfig:
        return DualModeConfig(
            self.name,
            float(self.translation_threshold_m),
            float(np.deg2rad(self.rotation_threshold_deg)),
            float(self.cosine_threshold),
            int(self.enter_full_frames),
            int(self.leave_full_frames),
            float(self.ema_beta),
        )

    def canonical_json(self) -> str:
        return json.dumps(asdict(self), sort_keys=True, separators=(",", ":"))

    def sha256(self) -> str:
        return hashlib.sha256(self.canonical_json().encode()).hexdigest()


PROFILES: Mapping[str, FrozenProfile] = {
    "conservative": FrozenProfile("conservative", 0.0103, 0.218, 0.0),
    "balanced": FrozenProfile("balanced", 0.0070, 0.262, 0.9),
    "gain": FrozenProfile("gain", 0.0070, 0.287, 0.0),
}
EXPECTED_HASHES = {
    "conservative": "ff573538d38fdc47165b13a5e6676a5205c39577366f2153411655beb9208ddd",
    "balanced": "ab1de8c992a2748bc733fece89f6fb260873729ed1a7fe6b0ef614ca4b12368f",
    "gain": "b6192e401870538d2824d5052ce7915f18f49edfaf4d888e6725955675285095",
}
PRIMARY_PROFILE = "balanced"
SECONDARY_PROFILES = ("conservative", "gain")


def assert_frozen_profiles() -> None:
    got = {k: v.sha256() for k, v in PROFILES.items()}
    if got != EXPECTED_HASHES:
        raise RuntimeError(f"frozen profile drift: {got}")


def frozen_receipt() -> dict:
    assert_frozen_profiles()
    return {
        "primary": PRIMARY_PROFILE,
        "secondary": list(SECONDARY_PROFILES),
        "profiles": {k: {**asdict(v), "sha256": v.sha256()} for k, v in PROFILES.items()},
    }


def run_profile(half, full, name: str):
    assert_frozen_profiles()
    return run_dual_mode(half, full, PROFILES[name].config())


@dataclass(frozen=True)
class AccuracyGateResult:
    passed: bool
    checks: Mapping[str, bool]
    details: Mapping[str, float | int | bool]


def evaluate_accuracy_gate(
    balanced_records: Iterable[dict],
    half_records: Iterable[dict],
    full_records: Iterable[dict],
    *,
    pair_advantage_pp: float = 2.0,
    max_harm_increase_pp: float = 3.0,
    retain_full_fraction: float = 0.80,
) -> AccuracyGateResult:
    b, h, f = list(balanced_records), list(half_records), list(full_records)
    if not b or len(b) != len(h) or len(b) != len(f):
        raise ValueError("aligned non-empty record rows required")
    by = {x["sequence"]: x for x in b}
    hy = {x["sequence"]: x for x in h}
    fy = {x["sequence"]: x for x in f}
    if set(by) != set(hy) or set(by) != set(fy):
        raise ValueError("record sets differ")

    b_gain = np.asarray([by[k]["pair_gain"] for k in sorted(by)], float)
    h_gain = np.asarray([hy[k]["pair_gain"] for k in sorted(by)], float)
    b_harm = np.asarray([by[k]["pair_harm"] for k in sorted(by)], float)
    h_harm = np.asarray([hy[k]["pair_harm"] for k in sorted(by)], float)
    b_tr = np.asarray([by[k]["translation_drift_reduction"] for k in sorted(by)], float)
    f_tr = np.asarray([fy[k]["translation_drift_reduction"] for k in sorted(by)], float)
    b_rr = np.asarray([by[k]["rotation_drift_reduction"] for k in sorted(by)], float)
    f_rr = np.asarray([fy[k]["rotation_drift_reduction"] for k in sorted(by)], float)
    b_severe = np.asarray([by[k].get("pair_severe", 0.0) for k in sorted(by)], float)
    b_fail = np.asarray([by[k].get("estimator_failures", 0) for k in sorted(by)], float)
    h_fail = np.asarray([hy[k].get("estimator_failures", 0) for k in sorted(by)], float)

    details = {
        "records": len(by),
        "mean_balanced_pair_gain": float(b_gain.mean()),
        "mean_half_pair_gain": float(h_gain.mean()),
        "pair_gain_advantage_percentage_points": float(100 * (b_gain.mean() - h_gain.mean())),
        "worst_balanced_pair_gain": float(b_gain.min()),
        "worst_half_pair_gain": float(h_gain.min()),
        "pair_harm_increase_percentage_points": float(100 * (b_harm.mean() - h_harm.mean())),
        "translation_retention": float(b_tr.mean() / max(f_tr.mean(), 1e-12)),
        "rotation_retention": float(b_rr.mean() / max(f_rr.mean(), 1e-12)),
        "max_pair_severe": float(b_severe.max()),
        "failure_increase": float((b_fail - h_fail).sum()),
    }
    checks = {
        "all_record_pair_gain_nonnegative": bool(np.all(b_gain >= -1e-12)),
        "pair_advantage_over_half": details["pair_gain_advantage_percentage_points"] >= pair_advantage_pp,
        "worst_record_better_than_half": details["worst_balanced_pair_gain"] > details["worst_half_pair_gain"],
        "harm_increase_within_limit": details["pair_harm_increase_percentage_points"] <= max_harm_increase_pp,
        "severe_pair_harm_zero": details["max_pair_severe"] <= 1e-12,
        "failure_increase_zero": details["failure_increase"] <= 1e-12,
        "translation_retention": details["translation_retention"] >= retain_full_fraction,
        "rotation_retention": details["rotation_retention"] >= retain_full_fraction,
    }
    return AccuracyGateResult(all(checks.values()), checks, details)
