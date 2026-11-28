#!/usr/bin/env python3
"""Issue machine-readable v10 Go/No-go receipts for downstream stages."""
from __future__ import annotations

import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from slam_reliability.contracts.environment import assert_v10_environment

from slam_reliability.evaluation.artifacts import OUTPUT, bundle, manifest, read_receipt, write_json


def main() -> None:
    sparse = read_receipt(OUTPUT / "sparse_blind", "completion.json")
    gate = sparse["gate"]
    local_ba_go = bool(gate["local_ba_accuracy_go"])
    pairwise_go = bool(gate["pairwise_accuracy_passed"])
    trajectory_go = bool(gate["trajectory_accuracy_passed"])
    runtime_go = bool(gate["runtime_contract_passed"])
    cross_path = OUTPUT / "cross_family" / "CROSS_FAMILY_DECISION.json"
    cross = json.loads(cross_path.read_text(encoding="utf-8")) if cross_path.exists() else None
    anchor_manifest = ROOT / "data_v10" / "anchor_bias" / "manifest.json"
    natural_bias_ready = anchor_manifest.exists()
    decisions = {
        "pairwise_accuracy_passed": pairwise_go,
        "trajectory_accuracy_passed": trajectory_go,
        "runtime_contract_passed": runtime_go,
        "local_ba_accuracy_go": local_ba_go,
        "orb_slam2_odometry_go": local_ba_go,
        "orb_slam2_full_system_go": False,
        "orb_slam3_go": False,
        "pregate_v10_efficiency_go": False,
        "natural_bias_pilot_go": natural_bias_ready,
        "cross_family_competitive": None if cross is None else bool(cross["competitive"]),
    }
    reasons = {
        "local_ba": "requires frozen independent pairwise, trajectory and runtime gates",
        "orb_slam2_odometry": "requires local BA accuracy go under the v10 protocol",
        "orb_slam2_full_system": "requires successful ORB-SLAM2 odometry integration first",
        "orb_slam3": "requires successful ORB-SLAM2 full-system gate first",
        "pregate_v10_efficiency": "accuracy gate must pass before deployment-efficiency optimization",
        "natural_bias_pilot": "requires an independent AprilGrid/checkerboard anchor manifest",
    }
    destination = OUTPUT / "readiness"
    if destination.exists():
        import shutil
        shutil.rmtree(destination)
    with bundle(destination) as stage:
        write_json(stage / "DOWNSTREAM_READINESS.json", {
            "schema": "slam-abc-v10-downstream-readiness-1",
            "split_sha256": sparse["split_sha256"],
            "sparse_completion_sha256": sparse["sha256"],
            "decisions": decisions,
            "reasons": reasons,
            "no_go_is_protocol_enforcement": True,
        })
        write_json(stage / "completion.json", manifest(
            stage,
            split_sha256=sparse["split_sha256"],
            sparse_completion_sha256=sparse["sha256"],
            decisions=decisions,
            no_go_is_protocol_enforcement=True,
        ))
    print(json.dumps({"decisions": decisions, "reasons": reasons}, indent=2))


if __name__ == "__main__":
    assert_v10_environment()
    main()
