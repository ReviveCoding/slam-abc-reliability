#!/usr/bin/env python3
"""Compare frozen Balanced sparse results with frozen Open3D hybrid results."""
from __future__ import annotations

import json
from pathlib import Path
import sys

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from slam_reliability.contracts.environment import assert_v10_environment

from slam_reliability.evaluation.artifacts import OUTPUT, bundle, manifest, read_receipt, write_json
from slam_reliability.evaluation.cross_family import compare_cross_family


def main() -> None:
    sparse_dir = OUTPUT / "sparse_blind"
    direct_dir = OUTPUT / "open3d_blind"
    sparse_receipt = read_receipt(sparse_dir, "completion.json")
    direct_receipt = read_receipt(direct_dir, "completion.json")
    if not sparse_receipt.get("blind_test") or not direct_receipt.get("blind_test"):
        raise SystemExit("v10 refused: cross-family comparison requires blind matrices")
    if sparse_receipt["split_sha256"] != direct_receipt["split_sha256"]:
        raise SystemExit("v10 refused: cross-family matrices use different splits")
    sparse = pd.read_csv(sparse_dir / "record_metrics.csv", float_precision="round_trip")
    direct = pd.read_csv(direct_dir / "record_metrics.csv", float_precision="round_trip")
    decision = compare_cross_family(sparse, direct)
    rows = []
    for method, frame in (("dual_balanced", sparse), ("open3d_hybrid_frozen", direct)):
        part = frame[frame.method == method].copy()
        part["family"] = "sparse_pnp" if method == "dual_balanced" else "direct_rgbd"
        rows.append(part)
    aligned = pd.concat(rows, ignore_index=True).sort_values(["sequence", "method"])
    destination = OUTPUT / "cross_family"
    if destination.exists():
        import shutil
        shutil.rmtree(destination)
    with bundle(destination) as stage:
        aligned.to_csv(stage / "record_comparison.csv", index=False, lineterminator="\n")
        write_json(stage / "CROSS_FAMILY_DECISION.json", decision.to_dict())
        write_json(stage / "completion.json", manifest(
            stage,
            blind_test=True,
            split_sha256=sparse_receipt["split_sha256"],
            sparse_completion_sha256=sparse_receipt["sha256"],
            direct_completion_sha256=direct_receipt["sha256"],
            competitive=decision.competitive,
            accuracy_dominance=decision.accuracy_dominance,
            reliability_efficiency_pareto=decision.reliability_efficiency_pareto,
            interpretation="cross-family only; not a same-correspondence ablation",
        ))
    print(json.dumps(decision.to_dict(), indent=2))


if __name__ == "__main__":
    assert_v10_environment()
    main()
