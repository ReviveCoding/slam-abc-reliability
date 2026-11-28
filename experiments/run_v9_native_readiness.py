#!/usr/bin/env python3
"""Separate v9 accuracy-integration and real-time deployment readiness."""
from __future__ import annotations

import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from slam_reliability.local_ba_v9 import AccuracyReadiness, DeploymentReadiness


def read_json(path: Path, default):
    return json.loads(path.read_text()) if path.exists() else default


def main():
    out = ROOT / "results/v9_native"; out.mkdir(parents=True, exist_ok=True)
    acquisition = read_json(ROOT / "results/v9_data/acquisition.json", {})
    split = read_json(ROOT / "data_v9/split_manifest.json", {"counts": {}})
    blind_result = read_json(ROOT / "results/v9_blind/completion.json", {})
    pregate = read_json(ROOT / "results/v9_pregate/summary.json", {})
    blind_count = int(split.get("counts", {}).get("blind", 0))
    accuracy = AccuracyReadiness(
        independent_blind_records=blind_count,
        required_blind_records=6,
        balanced_accuracy_passed=bool(blind_result.get("blind_test") and blind_result.get("status") == "pass"),
        trajectory_gate_passed=bool(blind_result.get("blind_test") and blind_result.get("status") == "pass"),
    )
    efficiency_checks = pregate.get("checks", {})
    efficiency_pass = bool(pregate.get("status") == "pass" and all(efficiency_checks.values()))
    deployment = DeploymentReadiness(accuracy.local_ba_accuracy_go, efficiency_pass)
    payload = {
        "independent_data_acquisition": {
            "eligible_recordings": int(acquisition.get("available_eligible_recordings", 0)),
            "blind_test_ready": bool(acquisition.get("blind_test_ready", False)),
            "blind_records": blind_count,
        },
        "accuracy_integration": {
            "local_ba_accuracy_go": accuracy.local_ba_accuracy_go,
            "reasons": accuracy.reasons(),
            "balanced_blind_status": blind_result.get("status", "not_run"),
        },
        "efficiency": {
            "pregate_efficiency_passed": efficiency_pass,
            "pregate_status": pregate.get("status", "not_run"),
            "checks": efficiency_checks,
        },
        "deployment": {
            "realtime_go": deployment.realtime_go,
            "reasons": deployment.reasons(),
        },
        "native_actions": {
            "local_ba_experiment_executed": False,
            "orb_slam3_integration_executed": False,
            "loop_closure_executed": False,
            "imu_executed": False,
        },
        "decision": "no-go" if not accuracy.local_ba_accuracy_go else ("accuracy-only-go" if not efficiency_pass else "accuracy-and-deployment-go"),
        "contract": "Accuracy integration requires independent blind success. Real-time deployment additionally requires the efficiency gate.",
    }
    (out / "readiness.json").write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(payload, indent=2))


if __name__ == "__main__":
    main()
