"""Dataset and split contracts for SLAM-ABC v9.

The module deliberately separates acquisition, quality screening, split sealing,
and evaluation. It never converts a development recording into calibration or
blind data when acquisition fails.
"""
from __future__ import annotations

from dataclasses import dataclass, asdict
import hashlib
import json
from pathlib import Path
from typing import Iterable, Sequence

import numpy as np


DEVELOPMENT_RECORDS = {
    "desk2", "room", "plant", "fr1_teddy", "fr2_xyz", "fr2_desk",
    "fr1_rpy", "fr1_xyz", "floor", "360",
}


def sha256_file(path: Path, chunk_size: int = 1 << 20) -> str:
    h = hashlib.sha256()
    with Path(path).open("rb") as f:
        for chunk in iter(lambda: f.read(chunk_size), b""):
            h.update(chunk)
    return h.hexdigest()


def _read_index(path: Path) -> list[tuple[float, str]]:
    rows: list[tuple[float, str]] = []
    with Path(path).open("r", encoding="utf-8", errors="replace") as f:
        for line in f:
            s = line.strip()
            if not s or s.startswith("#"):
                continue
            parts = s.split()
            if len(parts) < 2:
                continue
            rows.append((float(parts[0]), parts[1]))
    return rows


def _read_groundtruth(path: Path) -> np.ndarray:
    rows = []
    with Path(path).open("r", encoding="utf-8", errors="replace") as f:
        for line in f:
            s = line.strip()
            if not s or s.startswith("#"):
                continue
            p = s.split()
            if len(p) >= 8:
                rows.append([float(x) for x in p[:8]])
    return np.asarray(rows, dtype=float)


def nearest_associations(a: Sequence[tuple[float, str]], b: Sequence[tuple[float, str]], max_delta: float) -> list[tuple[int, int, float]]:
    """Greedy one-to-one timestamp association."""
    candidates = []
    for i, (ta, _) in enumerate(a):
        for j, (tb, _) in enumerate(b):
            d = abs(ta - tb)
            if d <= max_delta:
                candidates.append((d, i, j))
    used_a: set[int] = set()
    used_b: set[int] = set()
    out = []
    for d, i, j in sorted(candidates):
        if i in used_a or j in used_b:
            continue
        used_a.add(i)
        used_b.add(j)
        out.append((i, j, d))
    return sorted(out)


@dataclass(frozen=True)
class SequenceQuality:
    name: str
    root: str
    rgb_rows: int
    depth_rows: int
    groundtruth_rows: int
    associated_rows: int
    rgb_depth_association: float
    groundtruth_coverage: float
    timestamp_monotonic: bool
    missing_rgb_files: int
    missing_depth_files: int
    duplicate_rgb_hashes: int
    eligible: bool
    reasons: tuple[str, ...]

    def to_dict(self) -> dict:
        d = asdict(self)
        d["reasons"] = list(self.reasons)
        return d


def inspect_tum_sequence(root: Path, name: str | None = None, *, association_tolerance: float = 0.02, gt_tolerance: float = 0.03) -> SequenceQuality:
    root = Path(root)
    name = name or root.name
    rgb_txt, depth_txt, gt_txt = root / "rgb.txt", root / "depth.txt", root / "groundtruth.txt"
    reasons: list[str] = []
    for p in (rgb_txt, depth_txt, gt_txt):
        if not p.exists():
            reasons.append(f"missing {p.name}")
    if reasons:
        return SequenceQuality(name, str(root), 0, 0, 0, 0, 0.0, 0.0, False, 0, 0, 0, False, tuple(reasons))

    rgb = _read_index(rgb_txt)
    depth = _read_index(depth_txt)
    gt = _read_groundtruth(gt_txt)
    assoc = nearest_associations(rgb, depth, association_tolerance)
    associated_ts = np.asarray([rgb[i][0] for i, _, _ in assoc], dtype=float)
    gt_ts = gt[:, 0] if len(gt) else np.asarray([], dtype=float)
    if len(associated_ts) and len(gt_ts):
        # A pair is ground-truth covered if any reference timestamp is sufficiently close.
        idx = np.searchsorted(gt_ts, associated_ts)
        dist = np.full(len(associated_ts), np.inf)
        for offset in (0, -1):
            j = np.clip(idx + offset, 0, len(gt_ts) - 1)
            dist = np.minimum(dist, np.abs(gt_ts[j] - associated_ts))
        gt_cov = float(np.mean(dist <= gt_tolerance))
    else:
        gt_cov = 0.0

    missing_rgb = sum(not (root / rel).exists() for _, rel in rgb)
    missing_depth = sum(not (root / rel).exists() for _, rel in depth)
    monotonic = bool(
        all(rgb[i][0] < rgb[i + 1][0] for i in range(max(0, len(rgb) - 1)))
        and all(depth[i][0] < depth[i + 1][0] for i in range(max(0, len(depth) - 1)))
        and (len(gt_ts) < 2 or bool(np.all(np.diff(gt_ts) > 0)))
    )

    # Duplicate detection is limited to indexed RGB files and deliberately reads bytes.
    hashes = []
    for _, rel in rgb:
        p = root / rel
        if p.exists():
            hashes.append(sha256_file(p))
    dup_hashes = len(hashes) - len(set(hashes))

    rgb_depth_rate = float(len(assoc) / max(len(rgb), 1))
    if rgb_depth_rate < 0.90:
        reasons.append("rgb-depth association below 0.90")
    if gt_cov < 0.90:
        reasons.append("ground-truth coverage below 0.90")
    if len(assoc) < 101:
        reasons.append("fewer than 101 associated frames")
    if not monotonic:
        reasons.append("non-monotonic timestamps")
    if missing_rgb:
        reasons.append("missing RGB files")
    if missing_depth:
        reasons.append("missing depth files")
    if dup_hashes:
        reasons.append("duplicate RGB frame hashes")

    return SequenceQuality(
        name=name,
        root=str(root),
        rgb_rows=len(rgb),
        depth_rows=len(depth),
        groundtruth_rows=len(gt),
        associated_rows=len(assoc),
        rgb_depth_association=rgb_depth_rate,
        groundtruth_coverage=gt_cov,
        timestamp_monotonic=monotonic,
        missing_rgb_files=int(missing_rgb),
        missing_depth_files=int(missing_depth),
        duplicate_rgb_hashes=int(dup_hashes),
        eligible=not reasons,
        reasons=tuple(reasons),
    )


def seal_split_manifest(records: Iterable[dict], output: Path) -> dict:
    rows = [dict(r) for r in records]
    names = [r["name"] for r in rows]
    if len(names) != len(set(names)):
        raise ValueError("duplicate recording name")
    for r in rows:
        if r.get("role") in {"calibration", "blind"} and r["name"] in DEVELOPMENT_RECORDS:
            raise ValueError(f"development recording cannot be {r['role']}: {r['name']}")
    roots = [str(Path(r["root"]).resolve()) for r in rows]
    if len(roots) != len(set(roots)):
        raise ValueError("same recording root assigned more than once")
    source_ids = [r.get("source_recording_id", r["name"]) for r in rows]
    role_by_source: dict[str, set[str]] = {}
    for source, row in zip(source_ids, rows):
        role_by_source.setdefault(source, set()).add(row.get("role", "unassigned"))
    leaking = {k: sorted(v) for k, v in role_by_source.items() if len(v) > 1}
    if leaking:
        raise ValueError(f"source recording split leakage: {leaking}")
    payload = {
        "records": rows,
        "counts": {
            "calibration": sum(r.get("role") == "calibration" for r in rows),
            "blind": sum(r.get("role") == "blind" for r in rows),
            "external": sum(r.get("role") == "external" for r in rows),
        },
        "development_records_excluded": True,
        "same_source_corruptions_share_split": True,
    }
    canonical = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()
    payload["sha256"] = hashlib.sha256(canonical).hexdigest()
    output = Path(output)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    return payload
