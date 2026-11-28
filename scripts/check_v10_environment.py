#!/usr/bin/env python3
"""Validate and optionally bind the frozen v10 environment to exported artifacts."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from slam_reliability.contracts.environment import assert_v10_environment
from slam_reliability.dataset_v9 import sha256_file

OUTPUT = ROOT / "results" / "v10_baselines"


def _registry_libraries(path: Path) -> list[str]:
    data = json.loads(path.read_text(encoding="utf-8"))
    return sorted({
        str(value["library"])
        for value in data.values()
        if isinstance(value, dict) and value.get("library")
    })


def _artifact(path: Path) -> dict:
    return {
        "path": path.relative_to(ROOT).as_posix(),
        "bytes": path.stat().st_size,
        "sha256": sha256_file(path),
    }


def validate() -> dict:
    environment = assert_v10_environment()
    registries = {
        "calibration": OUTPUT / "calibration" / "BASELINE_REGISTRY.json",
        "open3d_calibration": OUTPUT / "open3d_calibration" / "BASELINE_REGISTRY.json",
        "smoke": OUTPUT / "smoke" / "BASELINE_REGISTRY.json",
    }
    expected = {
        "calibration": {"opencv-4.10.0", "open3d-0.19.0"},
        "open3d_calibration": {"open3d-0.19.0"},
        "smoke": {"opencv-4.10.0", "open3d-0.19.0"},
    }
    observed = {}
    for name, path in registries.items():
        if not path.is_file():
            raise RuntimeError(f"missing v10 registry: {path}")
        libraries = set(_registry_libraries(path))
        if libraries != expected[name]:
            raise RuntimeError(
                f"{name} registry libraries {sorted(libraries)} != {sorted(expected[name])}"
            )
        observed[name] = sorted(libraries)

    artifacts = []
    for relative in (
        "split/manifest.json",
        "calibration/calibration.json",
        "freeze/BASELINE_FREEZE_RECEIPT.json",
        "open3d_calibration/calibration.json",
        "open3d_freeze/OPEN3D_FREEZE_RECEIPT.json",
        "sparse_blind/completion.json",
        "open3d_blind/completion.json",
        "audit.json",
    ):
        path = OUTPUT / relative
        if not path.is_file():
            raise RuntimeError(f"missing v10 artifact: {path}")
        artifacts.append(_artifact(path))

    payload = {
        "schema": "slam-abc-v10-environment-validation-1",
        "scope": (
            "Exact-lock readback and registry compatibility validation. This binds the "
            "current audited artifacts to the frozen environment but does not retroactively "
            "prove the original process executable beyond the stored library receipts."
        ),
        "environment": environment,
        "registry_libraries": observed,
        "artifacts": artifacts,
    }
    canonical = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()
    payload["sha256"] = hashlib.sha256(canonical).hexdigest()
    return payload


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--write", action="store_true")
    parser.add_argument(
        "--environment-only",
        action="store_true",
        help="validate the exact lock without requiring local result artifacts",
    )
    args = parser.parse_args()
    payload = assert_v10_environment() if args.environment_only else validate()
    if args.write:
        destination = OUTPUT / "data" / "V10_ENVIRONMENT_VALIDATION.json"
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_text(
            json.dumps(payload, indent=2, sort_keys=True) + "\n",
            encoding="utf-8",
            newline="\n",
        )
    print(json.dumps(payload, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
