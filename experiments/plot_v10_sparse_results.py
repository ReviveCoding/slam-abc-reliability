#!/usr/bin/env python3
"""Generate non-decision figures from the frozen v10 sparse blind tables."""
from pathlib import Path
import sys

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from slam_reliability.contracts.environment import assert_v10_environment
assert_v10_environment()
FOLDER = ROOT / "results" / "v10_baselines" / "sparse_blind"
OUTPUT = ROOT / "results" / "v10_baselines" / "figures"
OUTPUT.mkdir(parents=True, exist_ok=True)

records = pd.read_csv(FOLDER / "record_metrics.csv")
summary = pd.read_csv(FOLDER / "summary.csv")
methods = ["half", "full", "dual_balanced", "dual_gain", "iterative_frozen", "mask_lm_frozen"]
labels = {
    "half": "Half",
    "full": "Full",
    "dual_balanced": "Balanced",
    "dual_gain": "Gain",
    "iterative_frozen": "Iterative PnP",
    "mask_lm_frozen": "Mask LM",
}

# Record-level gains. A zero line makes the generalization failure visible.
pivot = records[records.method.isin(methods)].pivot(index="sequence", columns="method", values="pair_gain")
x = np.arange(len(pivot))
width = .12
fig, ax = plt.subplots(figsize=(12, 6))
for index, method in enumerate(methods):
    ax.bar(x + (index - (len(methods) - 1) / 2) * width, 100 * pivot[method], width, label=labels[method])
ax.axhline(0, linewidth=1)
ax.set_xticks(x, [name.replace("rgbd_dataset_freiburg3_", "") for name in pivot.index], rotation=25, ha="right")
ax.set_ylabel("Pair-loss gain vs no correction (%)")
ax.set_title("Independent blind record-level pair-loss gain")
ax.legend(ncol=3)
fig.tight_layout()
fig.savefig(OUTPUT / "v10_blind_record_pair_gain.png", dpi=180)
plt.close(fig)

# Method-level pairwise reliability Pareto plot.
selected = summary[summary.method.isin(methods)].copy()
fig, ax = plt.subplots(figsize=(8, 6))
ax.scatter(100 * selected.pair_harm, 100 * selected.pair_gain, s=60)
for row in selected.itertuples():
    ax.annotate(labels[row.method], (100 * row.pair_harm, 100 * row.pair_gain), xytext=(4, 4), textcoords="offset points")
ax.axhline(0, linewidth=1)
ax.set_xlabel("Physical-pair harm rate (%)")
ax.set_ylabel("Record-equal pair-loss gain (%)")
ax.set_title("Pairwise gain and harm trade-off")
fig.tight_layout()
fig.savefig(OUTPUT / "v10_blind_pair_gain_harm_pareto.png", dpi=180)
plt.close(fig)

# Sequential trajectory absolute RMSE.
fig, ax = plt.subplots(figsize=(8, 6))
ax.scatter(selected.translation_rmse_m, selected.rotation_rmse_deg, s=60)
for row in selected.itertuples():
    ax.annotate(labels[row.method], (row.translation_rmse_m, row.rotation_rmse_deg), xytext=(4, 4), textcoords="offset points")
ax.set_xlabel("Segment-relative translation RMSE (m)")
ax.set_ylabel("Segment-relative rotation RMSE (deg)")
ax.set_title("Independent blind sequential trajectory error")
fig.tight_layout()
fig.savefig(OUTPUT / "v10_blind_trajectory_rmse.png", dpi=180)
plt.close(fig)

print({"figures": sorted(path.name for path in OUTPUT.glob("v10_blind_*.png"))})
