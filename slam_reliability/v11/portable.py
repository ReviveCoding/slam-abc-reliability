"""Verify relocated raw inputs without changing their frozen provenance."""
from __future__ import annotations

from copy import deepcopy
import hashlib
import json
import os
from pathlib import Path, PurePosixPath, PureWindowsPath
import re

from slam_reliability.contracts.dataset import read_split, verified
from slam_reliability.contracts.pose import digest
from slam_reliability.evaluation.recordings import frames

ROOT = Path(__file__).resolve().parents[2]
FROZEN_SPLIT = "63ae668b8a4cf50f8e2d3ede15d57e175eb5c47628e3f22339ddbfd48f8dc3cd"
PATH_FIELDS = ("root", "source_root", "source_archive")


def file_digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def safe_path(base, relative, *, directory=False):
    """Resolve an existing path while rejecting escapes and link redirection."""
    name = PurePosixPath(relative)
    if (not relative or name.is_absolute() or ".." in name.parts
            or "\\" in relative or ":" in relative):
        raise ValueError("Unsafe portable data path: " + relative)
    candidate = base.joinpath(*name.parts).resolve(strict=True)
    if not candidate.is_relative_to(base):
        raise ValueError("Portable data path escapes its root.")
    if not (candidate.is_dir() if directory else candidate.is_file()):
        raise ValueError("Portable data path has the wrong file type.")
    return candidate


def source_name(value):
    # Original Windows provenance remains unchanged when the drive is relocated.
    return PureWindowsPath(str(value)).name


def verify_and_relocate_record(record, data_root):
    """Map three path fields in memory, retaining every identity and hash check."""
    cid = record["canonical_id"]
    if not isinstance(cid, str) or not re.fullmatch(r"rgbd_dataset_freiburg[123]_[a-z0-9_]+", cid):
        raise ValueError("Unsafe or unknown canonical recording identity.")
    if any(source_name(record[field]) != cid for field in ("root", "source_root")):
        raise ValueError("Original recording path has a different identity.")
    if source_name(record["source_archive"]) != cid + ".tgz":
        raise ValueError("Original archive path has a different identity.")
    base = Path(data_root).resolve(strict=True)
    if base != Path(os.path.abspath(data_root)):
        raise ValueError("Portable data root must not redirect to another location.")
    if not base.is_dir():
        raise ValueError("Portable data root must be a directory.")
    root = safe_path(base, "recordings/" + cid, directory=True)
    archive = safe_path(base, "archives/" + cid + ".tgz")
    if file_digest(archive) != record["archive_sha256"]:
        raise ValueError("Portable archive SHA-256 mismatch: " + cid)
    subset_path = safe_path(root, "subset_manifest.json")
    subset = json.loads(subset_path.read_text(encoding="utf-8"))
    verified(subset)
    if (subset.get("sha256") != record["subset_manifest_sha256"]
            or subset.get("canonical_recording_id") != cid
            or subset.get("archive_sha256") != record["archive_sha256"]
            or subset.get("source_archive") != record["source_archive"]
            or subset.get("created_before_model_evaluation") is not True):
        raise ValueError("Portable subset provenance differs: " + cid)
    hashes = {}
    for field in ("subset_metadata_sha256", "selected_file_sha256"):
        expected = subset.get(field)
        if not isinstance(expected, dict) or not expected:
            raise ValueError("Portable subset file inventory is missing.")
        for name, checksum in expected.items():
            path = safe_path(root, name)
            observed = hashes.setdefault(name, file_digest(path))
            if observed != checksum:
                raise ValueError("Portable subset file SHA-256 mismatch: " + name)
    selected = frames(root)
    if len(selected) != subset.get("selection", {}).get("selected_frames"):
        raise ValueError("Portable frame count differs from the sealed subset.")
    used = {"rgb.txt", "depth.txt", "groundtruth.txt"}
    for _, rgb, depth in selected:
        used.update((rgb, depth))
    content = {}
    for name in sorted(used):
        path = safe_path(root, name)
        content[name] = hashes[name] if name in hashes else file_digest(path)
    if digest(content) != record["source_content_sha256"]:
        raise ValueError("Portable source content differs from the sealed split.")
    relocated = deepcopy(record)
    relocated.update(root=str(root), source_root=str(root), source_archive=str(archive))
    return relocated


def load_portable_records(data_root, split_path=None, *, expected_split_sha256=FROZEN_SPLIT):
    """Verify the original split first, then return (seal, relocated records).

    The original split and subset files are never rewritten. The returned records
    can be passed to a separately identified development replay. This function
    does not run a model, change data roles or authorize downstream experiments.
    """
    split_path = Path(split_path) if split_path is not None else ROOT / "results/v10_baselines/split/manifest.json"
    rows = []
    for role in ("calibration", "blind"):
        seal, selected = read_split(split_path, role)
        if seal != expected_split_sha256:
            raise ValueError("Portable source split is not the expected frozen split.")
        rows.extend(selected)
    return expected_split_sha256, [
        verify_and_relocate_record(record, data_root) for record in rows
    ]
