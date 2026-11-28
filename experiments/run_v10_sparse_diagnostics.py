#!/usr/bin/env python3
"""Record-level statistics and failure diagnostics for the frozen sparse blind matrix."""
from __future__ import annotations

from itertools import product
import json
from pathlib import Path
import sys

import numpy as np
import pandas as pd
from scipy.stats import binomtest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from slam_reliability.contracts.environment import assert_v10_environment

from slam_reliability.evaluation.artifacts import OUTPUT, bundle, manifest, read_receipt, write_json

COMPARATORS = ("half", "full", "mask_lm_frozen", "iterative_frozen", "extra_ransac")
METRICS = (
    "pair_gain", "mean_loss", "pair_harm", "pair_severe",
    "translation_rmse_m", "rotation_rmse_deg", "end_to_end_seconds",
)
HIGHER_IS_BETTER = {"pair_gain"}
BOOTSTRAP_DRAWS = 50000
BOOTSTRAP_SEED = 20261128


def exact_permutation(values: np.ndarray) -> float:
    observed = abs(float(values.mean()))
    null = np.asarray([
        np.mean(values * np.asarray(signs, float))
        for signs in product((-1, 1), repeat=len(values))
    ])
    return float(np.mean(np.abs(null) >= observed - 1e-15))


def bootstrap_interval(values: np.ndarray) -> tuple[float, float]:
    rng = np.random.default_rng(BOOTSTRAP_SEED)
    indices = rng.integers(0, len(values), size=(BOOTSTRAP_DRAWS, len(values)))
    means = values[indices].mean(axis=1)
    return tuple(float(x) for x in np.quantile(means, [.025, .975]))


def holm(pvalues: list[float]) -> list[float]:
    order = np.argsort(pvalues)
    adjusted = np.empty(len(pvalues), float)
    running = 0.0
    n = len(pvalues)
    for rank, index in enumerate(order):
        running = max(running, min(1.0, (n - rank) * pvalues[index]))
        adjusted[index] = running
    return adjusted.tolist()


def main() -> None:
    folder = OUTPUT / "sparse_blind"
    receipt = read_receipt(folder, "completion.json")
    if not receipt.get("blind_test"):
        raise SystemExit("v10 refused: independent blind sparse matrix required")
    records = pd.read_csv(folder / "record_metrics.csv", float_precision="round_trip")
    pairs = pd.read_csv(folder / "physical_pairs.csv", float_precision="round_trip")
    pivot = records.pivot(index="sequence", columns="method")
    rows = []
    for comparator in COMPARATORS:
        for metric in METRICS:
            values = (
                pivot[metric]["dual_balanced"] - pivot[metric][comparator]
            ).to_numpy(float)
            if metric not in HIGHER_IS_BETTER:
                values = -values
            nonzero = values[np.abs(values) > 1e-12]
            sign_p = float(binomtest(int((nonzero > 0).sum()), len(nonzero), .5).pvalue) if len(nonzero) else 1.0
            low, high = bootstrap_interval(values)
            rows.append({
                "comparator": comparator,
                "metric": metric,
                "oriented_mean_difference": float(values.mean()),
                "bootstrap_95_low": low,
                "bootstrap_95_high": high,
                "balanced_better_records": int((nonzero > 0).sum()),
                "nonzero_records": int(len(nonzero)),
                "exact_sign_p": sign_p,
                "exact_permutation_p": exact_permutation(values),
            })
    stats = pd.DataFrame(rows)
    secondary = ~((stats.comparator == "mask_lm_frozen") & (stats.metric == "pair_gain"))
    stats["holm_secondary_permutation_p"] = np.nan
    stats.loc[secondary, "holm_secondary_permutation_p"] = holm(
        stats.loc[secondary, "exact_permutation_p"].tolist()
    )

    methods = ["no_correction", "half", "full", "dual_balanced", "dual_gain",
               "iterative_frozen", "mask_lm_frozen", "extra_ransac"]
    pair_counts = pairs[pairs.method.isin(methods)].groupby("method", as_index=False).agg(
        physical_pairs=("pair", "size"), harm_pairs=("harm", "sum"),
        severe_pairs=("severe", "sum"), mean_failure_fraction=("failure", "mean"),
    )
    balanced = records[records.method == "dual_balanced"]
    diagnostic = {
        "independent_records": int(balanced.sequence.nunique()),
        "balanced_nonnegative_records": int((balanced.pair_gain >= 0).sum()),
        "balanced_negative_records": int((balanced.pair_gain < 0).sum()),
        "balanced_mean_pair_gain": float(balanced.pair_gain.mean()),
        "balanced_median_pair_gain": float(balanced.pair_gain.median()),
        "balanced_worst_pair_gain": float(balanced.pair_gain.min()),
        "balanced_best_pair_gain": float(balanced.pair_gain.max()),
        "balanced_leave_best_record_mean_pair_gain": float(
            balanced.loc[balanced.pair_gain.idxmax() != balanced.index, "pair_gain"].mean()
        ),
        "balanced_best_record": str(balanced.loc[balanced.pair_gain.idxmax(), "sequence"]),
        "bootstrap_draws": BOOTSTRAP_DRAWS,
        "bootstrap_seed": BOOTSTRAP_SEED,
        "primary_comparison": "dual_balanced versus calibration-selected mask_lm_frozen on pair_gain",
        "primary_exact_permutation_p": float(stats.loc[
            (stats.comparator == "mask_lm_frozen") & (stats.metric == "pair_gain"),
            "exact_permutation_p",
        ].iloc[0]),
        "claim_boundary": (
            "Six independent recordings support only this frozen blind comparison. "
            "The sparse controlled-bias family is not a natural-bias or full-SLAM result."
        ),
    }
    destination = OUTPUT / "sparse_diagnostics"
    if destination.exists():
        import shutil
        shutil.rmtree(destination)
    with bundle(destination) as stage:
        stats.to_csv(stage / "paired_record_statistics.csv", index=False, lineterminator="\n")
        pair_counts.to_csv(stage / "physical_pair_counts.csv", index=False, lineterminator="\n")
        records[records.method.isin(methods)].to_csv(
            stage / "selected_record_metrics.csv", index=False, lineterminator="\n"
        )
        write_json(stage / "diagnostic_summary.json", diagnostic)
        write_json(stage / "completion.json", manifest(
            stage,
            blind_test=True,
            split_sha256=receipt["split_sha256"],
            sparse_completion_sha256=receipt["sha256"],
            records=sorted(balanced.sequence.unique()),
            comparisons=len(stats),
            diagnostic=diagnostic,
        ))
    print(json.dumps(diagnostic, indent=2))


if __name__ == "__main__":
    assert_v10_environment()
    main()
