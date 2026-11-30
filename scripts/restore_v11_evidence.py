#!/usr/bin/env python3
"""Restore and verify immutable inputs required by the v11 artifact audits."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import shutil
import subprocess
import tempfile
import zipfile

ROOT = Path(__file__).resolve().parents[1]
REPOSITORY = "ReviveCoding/slam-abc-reliability"
HISTORICAL_COMMIT = "acd8693c4925bb2584985db0ff2fb978f673a9b4"
FIRST_ARCHIVE = "SLAM_ABC_v0.9.0-alpha.1_Reproducibility_Bundle.zip"
MANIFESTS = (
    "SLAM_ABC_v0.9.0-alpha.1_SHA256.txt",
    "SLAM_ABC_v0.9.0-alpha.2_SHA256.txt",
    "SLAM_ABC_v0.10.0-alpha.1_SHA256.txt",
)
DOWNLOADS = (
    ("v0.9.0-alpha.2", "SLAM_ABC_v0.9.0-alpha.2_Reproducibility_Bundle.zip"),
    ("v0.10.0-alpha.1", "SLAM_ABC_v0.10.0-alpha.1_Full_Results.zip"),
)


def sha256(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def github_cli():
    found = shutil.which("gh")
    fallback = Path(os.environ.get("ProgramFiles", "C:/Program Files")) / "GitHub CLI/gh.exe"
    if found:
        return found
    if fallback.is_file():
        return str(fallback)
    raise RuntimeError("Install GitHub CLI and authenticate to the private repository.")


def restore(root=ROOT):
    assets = root / "release/assets"
    expected_assets = {}
    for name in MANIFESTS:
        for line in (assets / name).read_text(encoding="utf-8").splitlines():
            digest, asset = line.split()
            if Path(asset).name != asset or len(digest) != 64 or asset in expected_assets:
                raise ValueError("Invalid or duplicate historical release asset.")
            expected_assets[asset] = digest

    restored_assets = []
    first = assets / FIRST_ARCHIVE
    if not first.exists():
        data = subprocess.check_output(
            ["git", "show", HISTORICAL_COMMIT + ":release/assets/" + FIRST_ARCHIVE], cwd=root
        )
        if hashlib.sha256(data).hexdigest() != expected_assets[FIRST_ARCHIVE]:
            raise ValueError("Historical Git archive hash differs.")
        with first.open("xb") as stream:
            stream.write(data)
        restored_assets.append(FIRST_ARCHIVE)

    for tag, name in DOWNLOADS:
        destination = assets / name
        if not destination.exists():
            temporary = root / ".tmp"
            temporary.mkdir(exist_ok=True)
            with tempfile.TemporaryDirectory(prefix="release-inputs-", dir=temporary) as work:
                subprocess.run(
                    [github_cli(), "release", "download", tag, "--repo", REPOSITORY,
                     "--pattern", name, "--dir", work], check=True, cwd=root
                )
                incoming = Path(work) / name
                if sha256(incoming) != expected_assets[name]:
                    raise ValueError("Downloaded release asset hash differs: " + name)
                with incoming.open("rb") as source, destination.open("xb") as target:
                    shutil.copyfileobj(source, target)
            restored_assets.append(name)

    for name, digest in expected_assets.items():
        if sha256(assets / name) != digest:
            raise ValueError("Historical release asset hash differs: " + name)

    archive = assets / "SLAM_ABC_v0.10.0-alpha.1_Full_Results.zip"
    expected_paths = set()
    restored = 0
    with zipfile.ZipFile(archive) as source:
        for item in source.infolist():
            if item.is_dir() or not item.filename.startswith("results/v10_baselines/"):
                continue
            name = PurePosixPath(item.filename)
            if (name.is_absolute() or ".." in name.parts or "\\" in item.filename
                    or any(":" in part for part in name.parts) or item.filename in expected_paths):
                raise ValueError("Invalid historical result archive member.")
            expected_paths.add(item.filename)
            destination = root.joinpath(*name.parts)
            with source.open(item) as stream:
                expected = hashlib.file_digest(stream, "sha256").hexdigest()
            if not destination.exists():
                destination.parent.mkdir(parents=True, exist_ok=True)
                with source.open(item) as incoming, destination.open("xb") as outgoing:
                    shutil.copyfileobj(incoming, outgoing)
                restored += 1
            if sha256(destination) != expected:
                raise ValueError("Existing or restored result hash differs: " + item.filename)
    actual = {path.relative_to(root).as_posix()
              for path in (root / "results/v10_baselines").rglob("*") if path.is_file()}
    if actual != expected_paths or len(expected_paths) != 55:
        raise ValueError("Historical v10 result inventory differs.")
    return dict(status="verified", historical_manifests=len(MANIFESTS),
                historical_assets=len(expected_assets), v10_files=len(expected_paths),
                restored_files=restored, restored_assets=restored_assets)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=ROOT)
    args = parser.parse_args()
    print(json.dumps(restore(args.root.resolve()), indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
