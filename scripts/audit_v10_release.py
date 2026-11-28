#!/usr/bin/env python3
"""Audit the v10 release asset without requiring the original RGB-D archives."""
from __future__ import annotations

import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from slam_reliability.contracts.environment import assert_v10_environment
from slam_reliability.evaluation.artifacts import OUTPUT, read_receipt
from slam_reliability.evaluation.audit import audit_matrix
from slam_reliability.evaluation.calibration import audit_calibration, load_frozen
from slam_reliability.evaluation.matrix import CONTROLS, REPEATS, defaults
from slam_reliability.evaluation.open3d_calibration import (
    audit_calibration as audit_open3d_calibration,
    load_frozen as load_open3d_frozen,
)


def main() -> None:
    environment = assert_v10_environment()
    split = json.loads((OUTPUT / "split" / "manifest.json").read_text(encoding="utf-8"))
    split_sha = split["sha256"]
    audit_calibration(OUTPUT / "calibration")
    audit_open3d_calibration(OUTPUT / "open3d_calibration")
    sparse_frozen, sparse_freeze_sha = load_frozen(OUTPUT, split_sha)
    direct_frozen, direct_freeze_sha, _ = load_open3d_frozen(OUTPUT, split_sha)

    smoke = audit_matrix(OUTPUT / "smoke", defaults(), [(11, 101), (11, 211)])
    sparse_methods = set(CONTROLS) | set(defaults()) | set(sparse_frozen)
    sparse = audit_matrix(OUTPUT / "sparse_blind", sparse_methods, REPEATS)
    direct_methods = {
        "open3d_color_identity",
        "open3d_hybrid_identity",
        *direct_frozen,
    }
    direct = audit_matrix(OUTPUT / "open3d_blind", direct_methods, REPEATS)

    sparse_receipt = read_receipt(OUTPUT / "sparse_blind", "completion.json")
    direct_receipt = read_receipt(OUTPUT / "open3d_blind", "completion.json")
    if sparse_receipt["split_sha256"] != split_sha or direct_receipt["split_sha256"] != split_sha:
        raise RuntimeError("release matrices do not match the sealed split")
    if sparse_receipt["freeze_sha256"] != sparse_freeze_sha:
        raise RuntimeError("release sparse matrix does not match its freeze")
    if direct_receipt["direct_freeze_sha256"] != direct_freeze_sha:
        raise RuntimeError("release direct matrix does not match its freeze")

    payload = {
        "status": "pass",
        "scope": (
            "Artifact-only independent numerical and hash readback. Original RGB-D byte and "
            "physical-pair schedule verification requires the sealed local source archives."
        ),
        "environment_sha256": environment["sha256"],
        "split_sha256": split_sha,
        "sparse_freeze_sha256": sparse_freeze_sha,
        "direct_freeze_sha256": direct_freeze_sha,
        "audited": {"smoke": smoke, "sparse_blind": sparse, "open3d_blind": direct},
    }
    print(json.dumps(payload, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
