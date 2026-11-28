#!/usr/bin/env python3
"""Acquire, import, verify, and split independent TUM RGB-D recordings.

The script supports official TUM URLs, pinned public mirrors, and an offline
archive directory. It never reuses known development recordings as v9 blind
records. A failure receipt is the expected output when networking is blocked.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import socket
import subprocess
import tarfile
import tempfile
import time
import urllib.request
import urllib.parse
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from slam_reliability.dataset_v9 import DEVELOPMENT_RECORDS, inspect_tum_sequence, seal_split_manifest, sha256_file

OFFICIAL = "https://cvg.cit.tum.de/rgbd/dataset"
WEB_SHARE = "https://webshare.cvg.cit.tum.de/g/rgbd/dataset"
HF_BASE = "https://huggingface.co/lumpin/monst3r_data/resolve/main/tum"

CANDIDATES = {
    "fr1_floor_new": {
        "filename": "rgbd_dataset_freiburg1_floor.tgz",
        "urls": [f"{OFFICIAL}/freiburg1/rgbd_dataset_freiburg1_floor.tgz", f"{WEB_SHARE}/freiburg1/rgbd_dataset_freiburg1_floor.tgz"],
    },
    "fr1_360_new": {
        "filename": "rgbd_dataset_freiburg1_360.tgz",
        "urls": [f"{OFFICIAL}/freiburg1/rgbd_dataset_freiburg1_360.tgz", f"{WEB_SHARE}/freiburg1/rgbd_dataset_freiburg1_360.tgz"],
    },
    "fr1_room_new": {
        "filename": "rgbd_dataset_freiburg1_room.tgz",
        "urls": [f"{OFFICIAL}/freiburg1/rgbd_dataset_freiburg1_room.tgz", f"{WEB_SHARE}/freiburg1/rgbd_dataset_freiburg1_room.tgz"],
    },
    "fr2_large_no_loop": {
        "filename": "rgbd_dataset_freiburg2_large_no_loop.tgz",
        "urls": [f"{OFFICIAL}/freiburg2/rgbd_dataset_freiburg2_large_no_loop.tgz", f"{WEB_SHARE}/freiburg2/rgbd_dataset_freiburg2_large_no_loop.tgz"],
    },
    "fr2_pioneer_slam": {
        "filename": "rgbd_dataset_freiburg2_pioneer_slam.tgz",
        "urls": [f"{OFFICIAL}/freiburg2/rgbd_dataset_freiburg2_pioneer_slam.tgz", f"{WEB_SHARE}/freiburg2/rgbd_dataset_freiburg2_pioneer_slam.tgz"],
    },
    "fr3_long_office": {
        "filename": "rgbd_dataset_freiburg3_long_office_household.tgz",
        "urls": [f"{OFFICIAL}/freiburg3/rgbd_dataset_freiburg3_long_office_household.tgz", f"{WEB_SHARE}/freiburg3/rgbd_dataset_freiburg3_long_office_household.tgz"],
    },
    "fr3_sitting_static": {
        "filename": "rgbd_dataset_freiburg3_sitting_static.tgz",
        "urls": [f"{HF_BASE}/rgbd_dataset_freiburg3_sitting_static.tgz", f"{OFFICIAL}/freiburg3/rgbd_dataset_freiburg3_sitting_static.tgz"],
        "expected_sha256": "6239d4b7f6edcab719b51c76434acdc238d03dad666758b51e6046992a7c3914",
    },
    "fr3_walking_xyz": {
        "filename": "rgbd_dataset_freiburg3_walking_xyz.tgz",
        "urls": [f"{HF_BASE}/rgbd_dataset_freiburg3_walking_xyz.tgz", f"{OFFICIAL}/freiburg3/rgbd_dataset_freiburg3_walking_xyz.tgz"],
        "expected_sha256": "1459e9488ac0e61a2ec80dfbc35cfb77942f6d8eabded1c8d26a70be650d0e1d",
    },
    "fr3_sitting_rpy": {
        "filename": "rgbd_dataset_freiburg3_sitting_rpy.tgz",
        "urls": [f"{HF_BASE}/rgbd_dataset_freiburg3_sitting_rpy.tgz", f"{OFFICIAL}/freiburg3/rgbd_dataset_freiburg3_sitting_rpy.tgz"],
        "expected_sha256": "2ac397fff9e21cbfad707d549bc07b83d27fe02f59f3678072e9a7bba684a67e",
    },
    "fr3_walking_static": {
        "filename": "rgbd_dataset_freiburg3_walking_static.tgz",
        "urls": [f"{HF_BASE}/rgbd_dataset_freiburg3_walking_static.tgz", f"{OFFICIAL}/freiburg3/rgbd_dataset_freiburg3_walking_static.tgz"],
        "expected_sha256": "8aca832bf01746aa95fcc0b15bf42d78ad3bb8edef672ba4cc94a404b194f6c1",
    },
    "fr3_sitting_halfsphere": {
        "filename": "rgbd_dataset_freiburg3_sitting_halfsphere.tgz",
        "urls": [f"{HF_BASE}/rgbd_dataset_freiburg3_sitting_halfsphere.tgz", f"{OFFICIAL}/freiburg3/rgbd_dataset_freiburg3_sitting_halfsphere.tgz"],
        "expected_sha256": "ba9f0fab0d07e22f04fbfae16eb4e3fb44088a32c920ad36c782b5024ed4b767",
    },
}



def resolve_host(host: str, timeout: float) -> list[str]:
    """Resolve a host without allowing libc DNS to block the whole run."""
    if not host:
        raise ValueError("URL has no host")
    try:
        cp = subprocess.run(
            ["getent", "ahosts", host],
            capture_output=True,
            text=True,
            timeout=max(0.5, float(timeout)),
            check=False,
        )
    except subprocess.TimeoutExpired as exc:
        raise TimeoutError(f"DNS resolution timed out for {host}") from exc
    addrs = sorted({line.split()[0] for line in cp.stdout.splitlines() if line.split()})
    if not addrs:
        raise OSError(f"DNS resolution failed for {host}: {cp.stderr.strip()}")
    return addrs

def safe_extract(archive: Path, destination: Path) -> Path:
    destination.mkdir(parents=True, exist_ok=True)
    with tarfile.open(archive, "r:gz") as tf:
        root = destination.resolve()
        for m in tf.getmembers():
            target = (destination / m.name).resolve()
            if root not in target.parents and target != root:
                raise ValueError(f"unsafe archive member: {m.name}")
        tf.extractall(destination)
    dirs = [p for p in destination.iterdir() if p.is_dir() and p.name.startswith("rgbd_dataset_")]
    if len(dirs) != 1:
        raise RuntimeError(f"expected one extracted rgbd_dataset directory, got {dirs}")
    return dirs[0]


def download(url: str, destination: Path, timeout: float) -> dict:
    row = {"url": url, "success": False}
    t0 = time.perf_counter()
    try:
        host = urllib.parse.urlparse(url).hostname
        row["dns_addresses"] = resolve_host(host, timeout)
        request = urllib.request.Request(url, headers={"User-Agent": "SLAM-ABC-v9/1.0"})
        tmp = destination.with_suffix(destination.suffix + ".part")
        with urllib.request.urlopen(request, timeout=timeout) as response, tmp.open("wb") as out:
            total = 0
            while True:
                chunk = response.read(1 << 20)
                if not chunk:
                    break
                out.write(chunk)
                total += len(chunk)
                if total > 3 * 1024**3:
                    raise RuntimeError("archive exceeded 3 GiB safety cap")
        tmp.replace(destination)
        row["bytes"] = destination.stat().st_size
        row["sha256"] = sha256_file(destination)
        row["success"] = True
    except Exception as exc:
        row["error_type"] = type(exc).__name__
        row["error"] = str(exc)
    row["seconds"] = time.perf_counter() - t0
    return row


def locate_offline(directory: Path | None, filename: str) -> Path | None:
    if directory is None:
        return None
    p = directory / filename
    return p if p.exists() else None


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--output-root", type=Path, default=ROOT / "data_v9")
    ap.add_argument("--receipt", type=Path, default=ROOT / "results/v9_data/acquisition.json")
    ap.add_argument("--offline-archive-dir", type=Path)
    ap.add_argument("--download", action="store_true")
    ap.add_argument("--timeout", type=float, default=8.0)
    ap.add_argument("--minimum", type=int, default=10)
    args = ap.parse_args()

    args.output_root.mkdir(parents=True, exist_ok=True)
    args.receipt.parent.mkdir(parents=True, exist_ok=True)
    archive_dir = args.output_root / "archives"
    extracted_dir = args.output_root / "recordings"
    archive_dir.mkdir(exist_ok=True)
    extracted_dir.mkdir(exist_ok=True)

    rows = []
    eligible = []
    for name, spec in CANDIDATES.items():
        row = {"name": name, "filename": spec["filename"], "development_name_collision": name in DEVELOPMENT_RECORDS}
        archive = locate_offline(args.offline_archive_dir, spec["filename"])
        if archive is not None:
            destination = archive_dir / spec["filename"]
            if archive.resolve() != destination.resolve():
                shutil.copy2(archive, destination)
            archive = destination
            row["source"] = "offline_archive"
        elif args.download:
            attempts = []
            archive = archive_dir / spec["filename"]
            for url in spec["urls"]:
                a = download(url, archive, args.timeout)
                attempts.append(a)
                if a["success"]:
                    break
            row["attempts"] = attempts
            row["source"] = "network" if archive.exists() else "unavailable"
        else:
            # Probe only. A zero-byte or failed probe never makes data available.
            attempts = []
            for url in spec["urls"]:
                try:
                    host = urllib.parse.urlparse(url).hostname
                    addrs = resolve_host(host, args.timeout)
                    attempts.append({"url": url, "success": True, "dns_addresses": addrs})
                    break
                except Exception as exc:
                    attempts.append({"url": url, "success": False, "error_type": type(exc).__name__, "error": str(exc)})
            row["attempts"] = attempts
            row["source"] = "probe_only"
            archive = None

        if archive is not None and archive.exists():
            row["archive_bytes"] = archive.stat().st_size
            row["archive_sha256"] = sha256_file(archive)
            expected = spec.get("expected_sha256")
            row["expected_sha256"] = expected
            row["sha256_matches_known_mirror"] = expected is None or expected == row["archive_sha256"]
            try:
                sequence_root = safe_extract(archive, extracted_dir / name)
                quality = inspect_tum_sequence(sequence_root, name)
                row["extracted_root"] = str(sequence_root)
                row["quality"] = quality.to_dict()
                if quality.eligible and not row["development_name_collision"]:
                    eligible.append({
                        "name": name,
                        "root": str(sequence_root),
                        "archive_sha256": row["archive_sha256"],
                        "source_recording_id": name,
                        "eligible": True,
                    })
            except Exception as exc:
                row["extract_error_type"] = type(exc).__name__
                row["extract_error"] = str(exc)
        rows.append(row)

    # Deterministic split: first 4 eligible by candidate order are calibration; next 6 blind.
    split_rows = []
    for i, r in enumerate(eligible):
        q = dict(r)
        q["role"] = "calibration" if i < 4 else "blind" if i < 10 else "external"
        split_rows.append(q)
    split_manifest = None
    if split_rows:
        split_manifest = seal_split_manifest(split_rows, ROOT / "data/manifests/v9_split_manifest.json")

    payload = {
        "attempted_at_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "download_requested": bool(args.download),
        "minimum_independent_recordings": args.minimum,
        "available_eligible_recordings": len(eligible),
        "blind_test_ready": len(eligible) >= args.minimum,
        "records": rows,
        "split_manifest_sha256": split_manifest.get("sha256") if split_manifest else None,
        "no_substitution_contract": "Previously observed development recordings must not be relabeled as v9 calibration or blind data.",
    }
    args.receipt.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(payload, indent=2))


if __name__ == "__main__":
    main()
