#!/usr/bin/env python3
"""Build a path-redacted compact v10 result summary for Git history."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "results" / "v10_baselines"


def read(relative: str) -> dict:
    return json.loads((OUTPUT / relative).read_text(encoding="utf-8"))


def main() -> None:
    split = read("split/manifest.json")
    calibration = read("calibration/calibration.json")
    freeze = read("freeze/BASELINE_FREEZE_RECEIPT.json")
    direct_calibration = read("open3d_calibration/calibration.json")
    direct_freeze = read("open3d_freeze/OPEN3D_FREEZE_RECEIPT.json")
    sparse = read("sparse_blind/completion.json")
    direct = read("open3d_blind/completion.json")
    audit = read("audit.json")
    readiness = read("readiness/DOWNSTREAM_READINESS.json")
    environment = read("data/V10_ENVIRONMENT_VALIDATION.json")
    raw_manifest_path = OUTPUT / "data/RAW_ARTIFACT_MANIFEST.json"
    raw_manifest = json.loads(raw_manifest_path.read_text(encoding="utf-8")) if raw_manifest_path.exists() else None
    cross_path = OUTPUT / "cross_family/CROSS_FAMILY_DECISION.json"
    cross = json.loads(cross_path.read_text(encoding="utf-8")) if cross_path.exists() else None

    records = []
    for record in split["records"]:
        records.append({
            "name": record["name"],
            "role": record["role"],
            "canonical_id": record["canonical_id"],
            "archive_sha256": record["archive_sha256"],
            "source_content_sha256": record["source_content_sha256"],
            "subset_manifest_sha256": record["subset_manifest_sha256"],
            "readiness": record["readiness"],
        })

    env = environment["environment"]
    payload = {
        "schema": "slam-abc-v10-compact-summary-1",
        "version": "v0.10.0-alpha.1",
        "split": {
            "original_sha256": split["sha256"],
            "records": records,
            "counts": {
                "calibration": sum(r["role"] == "calibration" for r in records),
                "blind": sum(r["role"] == "blind" for r in records),
            },
        },
        "calibration": {
            "sha256": calibration["sha256"],
            "records": calibration["records"],
            "grid_candidates": calibration.get("grid_candidates"),
            "sparse_freeze_sha256": freeze["sha256"],
            "primary_tier1": freeze["primary_tier1"],
            "direct_calibration_sha256": direct_calibration["sha256"],
            "direct_freeze_sha256": direct_freeze["sha256"],
            "primary_direct": direct_freeze["primary_direct"],
        },
        "blind": {
            "sparse_completion_sha256": sparse["sha256"],
            "direct_completion_sha256": direct["sha256"],
            "gate": sparse["gate"],
            "standard_pnp_gate": sparse.get("standard_pnp_gate"),
            "cross_family": cross,
            "downstream": readiness["decisions"],
        },
        "audit": {
            "status": audit["status"],
            "audited": audit["audited"],
            "environment_sha256": audit["environment"]["sha256"],
        },
        "environment": {
            "python_version": env["python_version"],
            "packages": env["packages"],
            "opencv_runtime_version": env["opencv_runtime_version"],
            "lock_sha256": env["lock_sha256"],
            "receipt_sha256": env["sha256"],
            "thread_variables": env["thread_variables"],
        },
        "raw_artifacts": raw_manifest,
        "claim_boundary": (
            "Independent controlled-bias baseline evidence. No natural-bias, local-BA, "
            "ORB-SLAM, real-time, or safety claim."
        ),
    }
    canonical = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()
    payload["sha256"] = hashlib.sha256(canonical).hexdigest()
    destination = OUTPUT / "compact" / "V10_COMPACT_SUMMARY.json"
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text(
        json.dumps(payload, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
        newline="\n",
    )
    print(json.dumps({"path": str(destination), "sha256": payload["sha256"]}, indent=2))


if __name__ == "__main__":
    main()
