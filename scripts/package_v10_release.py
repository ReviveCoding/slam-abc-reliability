#!/usr/bin/env python3
"""Package full v10 result matrices for a private GitHub release asset."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
import shutil
import sys
import zipfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from slam_reliability.contracts.environment import assert_v10_environment
from slam_reliability.dataset_v9 import sha256_file

VERSION = "v0.10.0-alpha.1"
RESULTS = ROOT / "results" / "v10_baselines"
ASSETS = ROOT / "release" / "assets"
RAW = (
    RESULTS / "calibration" / "pair_rows.csv",
    RESULTS / "open3d_calibration" / "pair_rows.csv",
    RESULTS / "sparse_blind" / "pair_rows.csv",
    RESULTS / "open3d_blind" / "pair_rows.csv",
)


def main() -> None:
    environment = assert_v10_environment()
    for path in RAW:
        if not path.is_file():
            raise RuntimeError(f"missing raw v10 result: {path}")
    ASSETS.mkdir(parents=True, exist_ok=True)

    raw_manifest = {
        "schema": "slam-abc-v10-raw-artifacts-1",
        "environment_sha256": environment["sha256"],
        "files": [
            {
                "path": path.relative_to(ROOT).as_posix(),
                "bytes": path.stat().st_size,
                "sha256": sha256_file(path),
            }
            for path in RAW
        ],
    }
    canonical = json.dumps(raw_manifest, sort_keys=True, separators=(",", ":")).encode()
    raw_manifest["sha256"] = hashlib.sha256(canonical).hexdigest()
    manifest_path = RESULTS / "data" / "RAW_ARTIFACT_MANIFEST.json"
    manifest_path.write_text(
        json.dumps(raw_manifest, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
        newline="\n",
    )

    archive = ASSETS / f"SLAM_ABC_{VERSION}_Full_Results.zip"
    if archive.exists():
        archive.unlink()
    with zipfile.ZipFile(archive, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as zf:
        for path in sorted(RESULTS.rglob("*")):
            if path.is_file():
                zf.write(path, (Path("results") / "v10_baselines" / path.relative_to(RESULTS)).as_posix())
        for path in (
            ROOT / "SLAM_ABC_v10_Analysis_KO.md",
            ROOT / "docs" / "V10_BASELINE_PROTOCOL.md",
            ROOT / "docs" / "V10_IMPLEMENTATION_STATUS.md",
            ROOT / "requirements-v10-lock.txt",
            ROOT / "scripts" / "audit_v10_release.py",
        ):
            zf.write(path, path.relative_to(ROOT).as_posix())

    analysis = ASSETS / f"SLAM_ABC_{VERSION}_Analysis_KO.md"
    shutil.copy2(ROOT / "SLAM_ABC_v10_Analysis_KO.md", analysis)
    sha = ASSETS / f"SLAM_ABC_{VERSION}_SHA256.txt"
    sha.write_text(
        f"{sha256_file(archive)}  {archive.name}\n"
        f"{sha256_file(analysis)}  {analysis.name}\n",
        encoding="utf-8",
        newline="\n",
    )
    print(json.dumps({
        "archive": str(archive),
        "archive_bytes": archive.stat().st_size,
        "archive_sha256": sha256_file(archive),
        "analysis_sha256": sha256_file(analysis),
        "raw_manifest_sha256": raw_manifest["sha256"],
    }, indent=2))


if __name__ == "__main__":
    main()
