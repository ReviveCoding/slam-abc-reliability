"""Frozen v8 reliability profiles and native-integration contracts.

The v8 profiles are intentionally identical to the v7 preregistered policies.
This module adds immutable profile serialization, policy hashing, and a small
interface for downstream audit code. It does not retune thresholds.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass
import hashlib
import json
from typing import Mapping

import numpy as np

from .c_v7 import DualModeConfig, DualModeState, run_dual_mode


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
        return hashlib.sha256(self.canonical_json().encode("utf-8")).hexdigest()


PROFILES: Mapping[str, FrozenProfile] = {
    "conservative": FrozenProfile("conservative", 0.0103, 0.218, 0.0),
    "balanced": FrozenProfile("balanced", 0.0070, 0.262, 0.9),
    "gain": FrozenProfile("gain", 0.0070, 0.287, 0.0),
}

PRIMARY_PROFILE = "balanced"
SECONDARY_PROFILES = ("conservative", "gain")


def frozen_receipt() -> dict:
    return {
        "primary": PRIMARY_PROFILE,
        "secondary": list(SECONDARY_PROFILES),
        "profiles": {
            name: {**asdict(profile), "sha256": profile.sha256()}
            for name, profile in PROFILES.items()
        },
    }


def run_profile(half, full, name: str):
    if name not in PROFILES:
        raise KeyError(f"unknown frozen profile: {name}")
    return run_dual_mode(half, full, PROFILES[name].config())
