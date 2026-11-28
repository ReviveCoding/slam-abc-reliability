#!/usr/bin/env python3
"""Create a fixed subset manifest and ORB feature cache for one TUM recording."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from slam_reliability.dataset_v9 import inspect_tum_sequence
from slam_reliability.rgbd_backend import RGBDSequence


def entries(path: Path):
    out = []
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        s = line.strip()
        if not s or s.startswith("#"):
            continue
        p = s.split()
        if len(p) >= 2:
            out.append((float(p[0]), p[1]))
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("sequence_root", type=Path)
    ap.add_argument("--max-frames", type=int, default=240)
    ap.add_argument("--stride", type=int, default=3)
    ap.add_argument("--association-tolerance", type=float, default=.02)
    ap.add_argument("--build-cache", action="store_true")
    args = ap.parse_args()
    root = args.sequence_root.resolve()
    q = inspect_tum_sequence(root)
    if not q.eligible:
        raise SystemExit(f"sequence failed structural quality gate: {q.reasons}")
    rgb = entries(root / "rgb.txt")[:: args.stride][: args.max_frames]
    depth = entries(root / "depth.txt")
    pairs = []
    for t, rgb_path in rgb:
        dt, depth_path = min(depth, key=lambda row: abs(row[0] - t))
        if abs(dt - t) <= args.association_tolerance:
            pairs.append({"timestamp": t, "rgb": rgb_path, "depth_timestamp": dt, "depth": depth_path})
    if len(pairs) < 101:
        raise SystemExit("fewer than 101 subset pairs")
    selected = []
    for row in pairs:
        for key in ("rgb", "depth"):
            p = root / row[key]
            selected.append({"path": row[key], "sha256": hashlib.sha256(p.read_bytes()).hexdigest()})
    manifest = {
        "sequence": root.name,
        "source_root": str(root),
        "max_frames": args.max_frames,
        "rgb_stride": args.stride,
        "association_tolerance_seconds": args.association_tolerance,
        "pairs": pairs,
        "selected_files": selected,
        "structural_quality": q.to_dict(),
    }
    manifest_bytes = json.dumps(manifest, sort_keys=True, separators=(",", ":")).encode()
    manifest["sha256"] = hashlib.sha256(manifest_bytes).hexdigest()
    (root / "subset_manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    if args.build_cache:
        RGBDSequence(root, use_cache=False)
    print(json.dumps({"root": str(root), "pairs": len(pairs), "cache": (root / "pilot_features_v1.npz").exists(), "manifest_sha256": manifest["sha256"]}, indent=2))


if __name__ == "__main__":
    main()
