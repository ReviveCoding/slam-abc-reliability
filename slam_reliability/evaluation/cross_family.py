"""Blind, record-aligned comparison across sparse PnP and direct RGB-D families.

This is not a same-correspondence ablation. Sparse methods receive the controlled
post-matching pixel perturbation; Open3D receives the sealed raw RGB-D frames.
The comparison therefore supports only cross-family competitiveness claims.
"""
from __future__ import annotations

from dataclasses import dataclass, asdict
from typing import Mapping

import numpy as np
import pandas as pd


@dataclass(frozen=True)
class CrossFamilyDecision:
    competitive: bool
    accuracy_dominance: bool
    reliability_efficiency_pareto: bool
    checks: Mapping[str, bool]
    details: Mapping[str, float | int | str | bool]

    def to_dict(self) -> dict:
        return asdict(self)


def _finite_positive(frame: pd.DataFrame, columns: list[str]) -> bool:
    values = frame[columns].to_numpy(float)
    return bool(np.isfinite(values).all() and (values >= 0).all())


def compare_cross_family(
    sparse_records: pd.DataFrame,
    direct_records: pd.DataFrame,
    *,
    sparse_method: str = "dual_balanced",
    direct_method: str = "open3d_hybrid_frozen",
    minimum_records: int = 6,
    accuracy_fraction: float = 0.95,
) -> CrossFamilyDecision:
    """Apply the preregistered dominance-or-Pareto interpretation contract.

    Error metrics are lower-is-better. Accuracy fraction is direct_error /
    sparse_error, so a value of 0.95 means the sparse method's error is at most
    1 / 0.95 times the direct method's error.
    """
    if not 0 < accuracy_fraction <= 1 or minimum_records < 1:
        raise ValueError("invalid cross-family thresholds")
    sparse = sparse_records[sparse_records.method == sparse_method].copy()
    direct = direct_records[direct_records.method == direct_method].copy()
    if sparse.sequence.duplicated().any() or direct.sequence.duplicated().any():
        raise ValueError("cross-family record metrics must be unique")
    sparse = sparse.set_index("sequence").sort_index()
    direct = direct.set_index("sequence").sort_index()
    if len(sparse) < minimum_records or not sparse.index.equals(direct.index):
        raise ValueError("aligned independent record metrics required")

    error_cols = ["mean_loss", "translation_rmse_m", "rotation_rmse_deg"]
    risk_cols = ["pair_harm", "pair_severe", "failure_rate", "end_to_end_seconds"]
    required = [*error_cols, *risk_cols]
    missing = [c for c in required if c not in sparse or c not in direct]
    if missing:
        raise ValueError(f"missing cross-family metrics: {missing}")
    if not _finite_positive(sparse, required) or not _finite_positive(direct, required):
        raise ValueError("cross-family metrics must be finite and nonnegative")

    eps = 1e-30
    record_equal = {}
    for column in required:
        record_equal[f"sparse_{column}"] = float(sparse[column].mean())
        record_equal[f"direct_{column}"] = float(direct[column].mean())
    for column in error_cols:
        record_equal[f"{column}_accuracy_fraction"] = float(
            direct[column].mean() / max(sparse[column].mean(), eps)
        )

    dominance_checks = {
        f"dominates_{column}": bool((sparse[column] <= direct[column] + 1e-12).all())
        for column in error_cols
    }
    dominance_checks.update(
        severe_noninferior=bool((sparse.pair_severe <= direct.pair_severe + 1e-12).all()),
        failure_noninferior=bool((sparse.failure_rate <= direct.failure_rate + 1e-12).all()),
    )
    dominance = bool(all(dominance_checks.values()))

    accuracy_checks = {
        f"retains_{column}": record_equal[f"{column}_accuracy_fraction"] >= accuracy_fraction - 1e-12
        for column in error_cols
    }
    reliability_prerequisites = {
        "severe_harm_noninferior": record_equal["sparse_pair_severe"]
        <= record_equal["direct_pair_severe"] + 1e-12,
        "failure_rate_noninferior": record_equal["sparse_failure_rate"]
        <= record_equal["direct_failure_rate"] + 1e-12,
    }
    advantages = {
        "better_worst_record_loss": float(sparse.mean_loss.max()) <= float(direct.mean_loss.max()) + 1e-12,
        "lower_pair_harm": record_equal["sparse_pair_harm"] <= record_equal["direct_pair_harm"] + 1e-12,
        "lower_runtime": record_equal["sparse_end_to_end_seconds"]
        <= record_equal["direct_end_to_end_seconds"] + 1e-12,
    }
    pareto = bool(
        all(accuracy_checks.values())
        and all(reliability_prerequisites.values())
        and sum(bool(v) for v in advantages.values()) >= 2
    )
    checks = {
        **dominance_checks,
        **accuracy_checks,
        **reliability_prerequisites,
        **advantages,
        "at_least_two_pareto_advantages": sum(bool(v) for v in advantages.values()) >= 2,
    }
    details = {
        "records": int(len(sparse)),
        "sparse_method": sparse_method,
        "direct_method": direct_method,
        "accuracy_fraction_threshold": float(accuracy_fraction),
        "pareto_advantage_count": int(sum(bool(v) for v in advantages.values())),
        "sparse_worst_record_loss": float(sparse.mean_loss.max()),
        "direct_worst_record_loss": float(direct.mean_loss.max()),
        **record_equal,
        "measurement_family_warning": (
            "Sparse uses controlled post-matching pixel bias; direct Open3D uses sealed raw RGB-D. "
            "This is a cross-family comparison, not a same-correspondence ablation."
        ),
    }
    return CrossFamilyDecision(
        competitive=bool(dominance or pareto),
        accuracy_dominance=dominance,
        reliability_efficiency_pareto=pareto,
        checks={k: bool(v) for k, v in checks.items()},
        details=details,
    )
