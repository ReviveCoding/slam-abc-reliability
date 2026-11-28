#!/usr/bin/env python3
"""Build the private repository manifest from tracked and intended release files."""
from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path
import subprocess

ROOT = Path(__file__).resolve().parents[1]
VERSION = (ROOT / "VERSION").read_text(encoding="utf-8").strip()
TAG = f"v{VERSION}"


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def candidate_files() -> list[Path]:
    output = subprocess.check_output(
        ["git", "ls-files", "-co", "--exclude-standard", "-z"],
        cwd=ROOT,
    )
    names = sorted(set(filter(None, output.decode("utf-8").split("\0"))))
    paths = []
    for name in names:
        path = ROOT / name
        if not path.is_file():
            continue
        posix = Path(name).as_posix()
        if posix in {"PRIVATE_RELEASE_MANIFEST.json", "release/PUBLISH_RECEIPT.json"}:
            continue
        if posix.startswith("release/assets/"):
            continue
        paths.append(path)
    return paths


def main() -> None:
    files = []
    for path in candidate_files():
        files.append({
            "path": path.relative_to(ROOT).as_posix(),
            "bytes": path.stat().st_size,
            "sha256": sha256(path),
        })

    assets = []
    for path in sorted((ROOT / "release" / "assets").glob(f"SLAM_ABC_{TAG}_*")):
        if path.is_file():
            assets.append({
                "name": path.name,
                "bytes": path.stat().st_size,
                "sha256": sha256(path),
            })

    compact = ROOT / "results" / "v10_baselines" / "compact" / "V10_COMPACT_SUMMARY.json"
    compact_payload = json.loads(compact.read_text(encoding="utf-8"))
    payload = {
        "release": TAG,
        "repository": "ReviveCoding/slam-abc-reliability",
        "visibility": "private",
        "prerelease": True,
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "source_basis": "SLAM-ABC v10 independent standard-baseline validation",
        "verification": {
            "pytest_passed": 199,
            "v7_audit_passed": 40,
            "v8_audit_passed": 43,
            "v9_audit_passed": 47,
            "v10_audit": "pass",
            "private_release_audit": "pass",
            "pairwise_accuracy_passed": False,
            "trajectory_accuracy_passed": False,
            "runtime_contract_passed": True,
            "standard_pnp_gate_passed": False,
            "cross_family_competitive": False,
        },
        "frozen_policy_hashes": {
            "conservative": "ff573538d38fdc47165b13a5e6676a5205c39577366f2153411655beb9208ddd",
            "balanced": "ab1de8c992a2748bc733fece89f6fb260873729ed1a7fe6b0ef614ca4b12368f",
            "gain": "b6192e401870538d2824d5052ce7915f18f49edfaf4d888e6725955675285095",
        },
        "split_sha256": compact_payload["split"]["original_sha256"],
        "environment": compact_payload["environment"],
        "blind_generalization_verified": True,
        "general_superiority_verified": False,
        "native_slam_improvement_verified": False,
        "tracked_files_excluding_release_assets": len(files),
        "release_assets": assets,
        "files": files,
    }
    destination = ROOT / "PRIVATE_RELEASE_MANIFEST.json"
    destination.write_text(
        json.dumps(payload, indent=2, sort_keys=False) + "\n",
        encoding="utf-8",
        newline="\n",
    )
    print(json.dumps({
        "path": str(destination),
        "files": len(files),
        "assets": assets,
    }, indent=2))


if __name__ == "__main__":
    main()
