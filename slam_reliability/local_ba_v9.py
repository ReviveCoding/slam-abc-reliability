"""v9 accuracy and deployment readiness contracts for local BA/native integration."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable

import numpy as np

from .native_v8 import CorrectedObservation, apply_correction_once, ba_measurement


@dataclass(frozen=True)
class FactorMeasurement:
    corrected_uv: np.ndarray
    raw_uv: np.ndarray
    mode: str
    strength: float
    inlier_state: str
    confidence: float
    source_frame: int
    correction_hash: str
    correction_applied: bool = True

    def __post_init__(self):
        if self.mode not in {"N", "H", "F"}:
            raise ValueError("invalid mode")
        if self.inlier_state not in {"retained", "entered", "rejected"}:
            raise ValueError("invalid inlier state")
        if not 0 <= self.strength <= 1:
            raise ValueError("invalid strength")
        if not np.isfinite(self.confidence):
            raise ValueError("confidence must be finite")
        if not self.correction_applied:
            raise ValueError("factor must contain a finalized one-shot observation")
        if np.asarray(self.corrected_uv).shape != (2,) or np.asarray(self.raw_uv).shape != (2,):
            raise ValueError("uv must be 2-vectors")


def make_factor(
    raw_uv,
    correction_uv,
    *,
    strength: float,
    mode: str,
    inlier_state: str,
    confidence: float,
    source_frame: int,
    correction_hash: str,
) -> FactorMeasurement:
    obs: CorrectedObservation = apply_correction_once(raw_uv, correction_uv, strength, mode)
    return FactorMeasurement(
        corrected_uv=ba_measurement(obs),
        raw_uv=np.asarray(raw_uv, float),
        mode=mode,
        strength=obs.strength,
        inlier_state=inlier_state,
        confidence=float(confidence),
        source_frame=int(source_frame),
        correction_hash=str(correction_hash),
        correction_applied=True,
    )


def ba_uv(factor: FactorMeasurement) -> np.ndarray:
    """Return the finalized measurement. No correction is applied in BA."""
    if not factor.correction_applied:
        raise ValueError("double-correction contract violation")
    return np.asarray(factor.corrected_uv, float).copy()


@dataclass(frozen=True)
class AccuracyReadiness:
    independent_blind_records: int
    required_blind_records: int
    balanced_accuracy_passed: bool
    trajectory_gate_passed: bool

    @property
    def local_ba_accuracy_go(self) -> bool:
        return bool(
            self.independent_blind_records >= self.required_blind_records
            and self.balanced_accuracy_passed
            and self.trajectory_gate_passed
        )

    def reasons(self) -> list[str]:
        out = []
        if self.independent_blind_records < self.required_blind_records:
            out.append("insufficient independent blind recordings")
        if not self.balanced_accuracy_passed:
            out.append("Balanced accuracy gate not passed")
        if not self.trajectory_gate_passed:
            out.append("trajectory gate not passed")
        return out


@dataclass(frozen=True)
class DeploymentReadiness:
    local_ba_accuracy_passed: bool
    pregate_efficiency_passed: bool

    @property
    def realtime_go(self) -> bool:
        return bool(self.local_ba_accuracy_passed and self.pregate_efficiency_passed)

    def reasons(self) -> list[str]:
        out = []
        if not self.local_ba_accuracy_passed:
            out.append("local BA accuracy gate not passed")
        if not self.pregate_efficiency_passed:
            out.append("pre-gate efficiency gate not passed")
        return out
