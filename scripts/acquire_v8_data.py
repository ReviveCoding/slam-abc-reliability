#!/usr/bin/env python3
"""Attempt acquisition of preregistered v8 TUM RGB-D recordings.

This script never substitutes development recordings when acquisition fails. It
records every URL, exception, and byte count in a machine-readable receipt.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import socket
import time
import urllib.request

OFFICIAL = "https://cvg.cit.tum.de/rgbd/dataset"
SEQUENCES = {
    "fr1_floor": f"{OFFICIAL}/freiburg1/rgbd_dataset_freiburg1_floor.tgz",
    "fr1_360": f"{OFFICIAL}/freiburg1/rgbd_dataset_freiburg1_360.tgz",
    "fr1_room": f"{OFFICIAL}/freiburg1/rgbd_dataset_freiburg1_room.tgz",
    "fr2_large_no_loop": f"{OFFICIAL}/freiburg2/rgbd_dataset_freiburg2_large_no_loop.tgz",
    "fr2_pioneer_slam": f"{OFFICIAL}/freiburg2/rgbd_dataset_freiburg2_pioneer_slam.tgz",
    "fr3_long_office": f"{OFFICIAL}/freiburg3/rgbd_dataset_freiburg3_long_office_household.tgz",
    "fr3_sitting_static": f"{OFFICIAL}/freiburg3/rgbd_dataset_freiburg3_sitting_static.tgz",
    "fr3_walking_xyz": f"{OFFICIAL}/freiburg3/rgbd_dataset_freiburg3_walking_xyz.tgz",
    "fr3_nostructure_texture_near": f"{OFFICIAL}/freiburg3/rgbd_dataset_freiburg3_nostructure_texture_near_withloop.tgz",
    "fr3_structure_texture_far": f"{OFFICIAL}/freiburg3/rgbd_dataset_freiburg3_structure_texture_far.tgz",
}


def attempt(name: str, url: str, out_dir: Path, timeout: float, download: bool) -> dict:
    row = {"name": name, "url": url, "success": False, "download_requested": bool(download)}
    started = time.perf_counter()
    try:
        host = urllib.request.urlparse(url).hostname
        row["dns_addresses"] = sorted({x[4][0] for x in socket.getaddrinfo(host, 443)})
        req = urllib.request.Request(url, method="GET", headers={"Range": "bytes=0-0", "User-Agent": "SLAM-ABC-v8/1.0"})
        with urllib.request.urlopen(req, timeout=timeout) as response:
            row["status"] = int(getattr(response, "status", 200))
            row["content_range"] = response.headers.get("Content-Range")
            row["content_length"] = response.headers.get("Content-Length")
            first = response.read(1)
            row["probe_bytes"] = len(first)
        if download:
            destination = out_dir / f"{name}.tgz"
            temporary = destination.with_suffix(".part")
            with urllib.request.urlopen(url, timeout=timeout) as response, temporary.open("wb") as f:
                total = 0
                while True:
                    chunk = response.read(1024 * 1024)
                    if not chunk:
                        break
                    f.write(chunk)
                    total += len(chunk)
                    if total > 2 * 1024**3:
                        raise RuntimeError("archive exceeded 2 GiB safety cap")
            temporary.replace(destination)
            row["bytes"] = destination.stat().st_size
            row["sha256"] = hashlib.file_digest(destination.open("rb"), "sha256").hexdigest()
        row["success"] = True
    except Exception as exc:  # receipt is the desired output on failure
        row["error_type"] = type(exc).__name__
        row["error"] = str(exc)
    row["seconds"] = time.perf_counter() - started
    return row


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--output", type=Path, required=True)
    p.add_argument("--data-root", type=Path, default=Path("data_v8"))
    p.add_argument("--timeout", type=float, default=8.0)
    p.add_argument("--download", action="store_true")
    args = p.parse_args()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.data_root.mkdir(parents=True, exist_ok=True)
    rows = [attempt(k, v, args.data_root, args.timeout, args.download) for k, v in SEQUENCES.items()]
    payload = {
        "attempted_at_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "independent_recordings_required": 10,
        "downloaded": sum(bool(x["success"] and x.get("bytes")) for x in rows),
        "probe_successes": sum(bool(x["success"]) for x in rows),
        "blind_test_ready": sum(bool(x["success"] and x.get("bytes")) for x in rows) >= 10,
        "records": rows,
        "no_substitution_contract": "Previously observed recordings must not be relabeled as v8 blind test data.",
    }
    args.output.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(payload, indent=2))


if __name__ == "__main__":
    main()
