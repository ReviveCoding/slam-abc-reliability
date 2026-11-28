"""Minimal v8 native-adapter contracts.

This is an interface and contract layer only. It prevents double correction and
records the mode/correction metadata required by a future local-BA integration.
It is not an ORB-SLAM3 implementation and does not claim native performance.
"""
from __future__ import annotations

from dataclasses import dataclass
import numpy as np


VALID_MODES = {"N", "H", "F"}


@dataclass(frozen=True)
class CorrectedObservation:
    raw_uv: np.ndarray
    corrected_uv: np.ndarray
    correction_uv: np.ndarray
    strength: float
    mode: str
    weight: float
    correction_applied: bool = True

    def __post_init__(self):
        raw = np.asarray(self.raw_uv, dtype=float)
        corrected = np.asarray(self.corrected_uv, dtype=float)
        corr = np.asarray(self.correction_uv, dtype=float)
        if raw.shape != (2,) or corrected.shape != (2,) or corr.shape != (2,):
            raise ValueError("pixel observations must be finite 2-vectors")
        if not np.isfinite(np.r_[raw, corrected, corr]).all():
            raise ValueError("pixel observations must be finite")
        if self.mode not in VALID_MODES:
            raise ValueError("invalid correction mode")
        if not 0.0 <= self.strength <= 1.0:
            raise ValueError("strength must be in [0,1]")
        if not np.isfinite(self.weight) or self.weight < 0:
            raise ValueError("weight must be finite and nonnegative")
        expected = raw - self.strength * corr
        if self.mode == "N":
            expected = raw
        if not np.allclose(corrected, expected, atol=1e-10, rtol=0):
            raise ValueError("corrected observation violates one-shot correction contract")


def apply_correction_once(raw_uv, correction_uv, strength: float, mode: str, *, weight: float = 1.0):
    raw = np.asarray(raw_uv, dtype=float)
    corr = np.asarray(correction_uv, dtype=float)
    if mode == "N":
        strength = 0.0
    corrected = raw - float(strength) * corr
    return CorrectedObservation(raw, corrected, corr, float(strength), mode, float(weight), True)


def ba_measurement(obs: CorrectedObservation) -> np.ndarray:
    """Return the already-corrected measurement without applying correction again."""
    if not obs.correction_applied:
        raise ValueError("BA requires a finalized frontend observation")
    return np.asarray(obs.corrected_uv, dtype=float).copy()


@dataclass(frozen=True)
class NativeReadiness:
    blind_records_available: bool
    balanced_go_passed: bool
    pregate_compute_reduction: float
    pregate_target: float = 0.50

    @property
    def local_ba_go(self) -> bool:
        return bool(
            self.blind_records_available
            and self.balanced_go_passed
            and self.pregate_compute_reduction >= self.pregate_target
        )

    def reasons(self) -> list[str]:
        out = []
        if not self.blind_records_available:
            out.append("independent blind recordings unavailable")
        if not self.balanced_go_passed:
            out.append("Balanced blind Go criteria not evaluated/passed")
        if self.pregate_compute_reduction < self.pregate_target:
            out.append("pre-gate full-computation reduction below target")
        return out
