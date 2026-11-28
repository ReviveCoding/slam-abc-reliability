"""Read-only TUM inputs. Hash the exact indexes and frame files used at evaluation."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
import tarfile
from time import perf_counter

import cv2
import numpy as np

from ..baselines.opencv import OpenCVAdapter
from ..contracts.dataset import canonical_id, check_archive, digest, evaluation_ready, verified
from ..contracts.pose import PoseProblem, camera_matrix
from ..dataset_v9 import inspect_tum_sequence, sha256_file
from ..rgbd_backend import Features, RGBDSequence, K, reference_poses, invert_pose
from experiments.run_rgbd_c import inject_pixels


def entries(path):
    return [(float(parts[0]), parts[1]) for line in path.read_text(encoding="utf-8", errors="replace").splitlines()
            if (parts := line.split()) and not parts[0].startswith("#")]


def frames(root):
    # Frozen development roots keep the historical stride. New v10 subset roots
    # contain an explicit, pre-evaluation 240-frame index and are not restrided.
    rgb = entries(root / "rgb.txt")
    if not (root / "subset_manifest.json").is_file():
        rgb = rgb[::3]
    rgb = rgb[:240]
    depth = entries(root / "depth.txt")
    selected = []
    for t, image in rgb:
        dt, z = min(depth, key=lambda row: abs(row[0] - t))
        if abs(dt - t) <= .02:
            selected.append((t, image, z))
    return selected


def content(root, selected):
    files = {"rgb.txt", "depth.txt", "groundtruth.txt"}
    for _, rgb, depth in selected:
        files.update((rgb, depth))
    hashes = {}
    for name in sorted(files):
        p = (root / name).resolve()
        if not p.is_relative_to(root):
            raise ValueError("frame path outside recording")
        hashes[name] = sha256_file(p)
    return hashes


def reference_pairs(root, selected):
    ts = [t for t, _, _ in selected]
    absolute = reference_poses(root, ts)
    gt_times = np.loadtxt(root / "groundtruth.txt", usecols=0)
    for i, t in enumerate(ts):
        if np.min(np.abs(gt_times - t)) > .03:
            absolute[i] = None
    return [invert_pose(a) @ b if a is not None and b is not None else None
            for a, b in zip(absolute, absolute[1:])]


def read_frame(root, frame):
    _, rgb, depth = frame
    color = cv2.imread(str(root / rgb), cv2.IMREAD_COLOR)
    z = cv2.imread(str(root / depth), cv2.IMREAD_UNCHANGED)
    if color is None or z is None or z.dtype != np.uint16 or color.shape[:2] != z.shape:
        raise ValueError("unreadable or unregistered TUM frame")
    return cv2.cvtColor(color, cv2.COLOR_BGR2RGB), z


def features(frame, raw, extractor, depth_scale, intrinsics):
    rgb, depth = raw
    intrinsics = camera_matrix(intrinsics)
    kp, desc = extractor.detectAndCompute(cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY), None)
    uv = np.array([pt.pt for pt in kp], float).reshape(-1, 2)
    xy = np.rint(uv).astype(int)
    inside = ((xy[:, 0] >= 0) & (xy[:, 0] < depth.shape[1])
              & (xy[:, 1] >= 0) & (xy[:, 1] < depth.shape[0]))
    z = np.zeros(len(uv), float)
    z[inside] = depth[xy[inside, 1], xy[inside, 0]].astype(float) / depth_scale
    xyz = np.column_stack(((uv[:, 0] - intrinsics[0, 2]) * z / intrinsics[0, 0],
                           (uv[:, 1] - intrinsics[1, 2]) * z / intrinsics[1, 1], z))
    if desc is None:
        desc = np.empty((0, 32), np.uint8)
    return Features(frame[0], uv, desc, xyz, inside & (z > .2) & (z < 6.), 0.)


class FramePair(RGBDSequence):
    """Use the frozen backend matcher without writing a feature cache into the dataset."""
    def __init__(self, source, target):
        self.features = (source, target)
        self.match_cache = {}


def correction_features_v10(source_pixels, source_points, strength, intrinsics):
    """Frozen injected-bias feature form, parameterized by the PoseProblem camera."""
    source_pixels = np.asarray(source_pixels, dtype=float)
    source_points = np.asarray(source_points, dtype=float)
    intrinsics = camera_matrix(intrinsics)
    k = np.broadcast_to(np.asarray(strength, dtype=float), (len(source_pixels),))
    return np.column_stack((np.ones(len(k)), k,
                            k * (source_pixels[:, 0] - intrinsics[0, 2]) / intrinsics[0, 0],
                            k * (source_pixels[:, 1] - intrinsics[1, 2]) / intrinsics[1, 1],
                            k * source_points[:, 2] / 4.0))


def sparse_problem(a, b, source, target, depth_scale, intrinsics):
    intrinsics = camera_matrix(intrinsics)
    extractor = cv2.ORB_create(nfeatures=1800, fastThreshold=15)
    pair = FramePair(features(a, source, extractor, depth_scale, intrinsics),
                     features(b, target, extractor, depth_scale, intrinsics))
    match = pair.matches(0, 1)
    f = correction_features_v10(match.source_pixels, match.points, 1., intrinsics)
    return PoseProblem(match.points, inject_pixels(match.pixels, f), intrinsics), f


def _subset_manifest(root, archive, cid):
    path = root / "subset_manifest.json"
    if not path.is_file():
        return None
    receipt = json.loads(path.read_text(encoding="utf-8"))
    payload = dict(receipt)
    expected = payload.pop("sha256", None)
    if expected != digest(payload):
        raise ValueError("subset manifest SHA-256 mismatch")
    if receipt.get("canonical_recording_id") != cid:
        raise ValueError("subset canonical recording mismatch")
    if Path(receipt.get("source_archive", "")).resolve() != archive:
        raise ValueError("subset source archive mismatch")
    if receipt.get("archive_sha256") != sha256_file(archive):
        raise ValueError("subset archive changed")
    if receipt.get("created_before_model_evaluation") is not True:
        raise ValueError("subset was not frozen before model evaluation")
    for name, expected_hash in receipt.get("subset_metadata_sha256", {}).items():
        if sha256_file(root / name) != expected_hash:
            raise ValueError(f"subset metadata changed: {name}")
    for name, expected_hash in receipt.get("selected_file_sha256", {}).items():
        if sha256_file(root / name) != expected_hash:
            raise ValueError(f"subset image changed: {name}")
    return receipt


def checked_frames(record):
    root = Path(record["root"])
    selected = frames(root)
    if digest(content(root, selected)) != record["source_content_sha256"]:
        raise ValueError("recording changed since split sealing")
    intrinsics = camera_matrix(record["intrinsics"])
    if record["depth_scale"] != 5000.:
        raise ValueError("frozen TUM depth scale must be 5000")
    return root, selected, reference_pairs(root, selected)


def iter_sparse(record):
    root, selected, refs = checked_frames(record)
    intrinsics = camera_matrix(record["intrinsics"])
    for i, (a, b, ref) in enumerate(zip(selected, selected[1:], refs), 1):
        start = perf_counter()
        p, f = sparse_problem(a, b, read_frame(root, a), read_frame(root, b),
                              record["depth_scale"], intrinsics)
        yield i, p, f, ref, perf_counter() - start


def _bind_full_extraction(root, archive, cid, hashes):
    pending = set(hashes)
    with tarfile.open(archive, "r:*") as tar:
        for member in tar:
            path = Path(member.name)
            if len(path.parts) < 2:
                continue
            name = Path(*path.parts[1:]).as_posix()
            if name in hashes:
                if name not in pending or not member.isfile() or canonical_id(path.parts[0]) != cid:
                    raise ValueError("conflicting source archive member")
                with tar.extractfile(member) as stream:
                    if hashlib.file_digest(stream, "sha256").hexdigest() != hashes[name]:
                        raise ValueError(f"extracted source differs from archive: {name}")
                pending.remove(name)
    if pending:
        raise ValueError("archive missing evaluation inputs")


def inspect_record(spec):
    """Inspect local archives/extractions before looking at any correction loss."""
    root = Path(spec["root"]).resolve()
    archive = Path(spec["source_archive"]).resolve()
    cid = canonical_id(spec.get("canonical_id") or archive.name)
    row = {**spec, "root": str(root), "source_archive": str(archive), "canonical_id": cid,
           "archive_sha256": sha256_file(archive)}
    check_archive(row, cid)
    subset = _subset_manifest(root, archive, cid)
    quality = inspect_tum_sequence(root)
    row["structural_eligible"] = quality.eligible
    row["structural_reasons"] = list(quality.reasons)
    selected = frames(root) if quality.eligible else []
    hashes = content(root, selected) if selected else {}
    if selected and subset is None:
        _bind_full_extraction(root, archive, cid, hashes)
    row["source_content_sha256"] = digest(hashes)
    row["subset_manifest_sha256"] = None if subset is None else subset["sha256"]
    try:
        intrinsics = camera_matrix(row.get("intrinsics"))
        camera_ok = spec.get("intrinsics_verified") is True
        if subset is not None:
            camera_ok = camera_ok and np.allclose(intrinsics, subset["intrinsics_primary"], atol=0, rtol=0)
    except (ValueError, TypeError):
        intrinsics = K
        camera_ok = False
    scale_ok = row.get("depth_scale") == 5000. and spec.get("depth_scale_verified") is True
    if subset is not None:
        scale_ok = scale_ok and subset.get("depth_scale") == 5000.
    counts = []
    valid_pairs = 0
    successes = 0
    runtime_total = 0.
    baseline = OpenCVAdapter("epnp")
    if selected and camera_ok and scale_ok:
        for i, p, _, reference, frontend_seconds in iter_sparse(row):
            if reference is None:
                continue
            counts.append(len(p.object_points))
            valid_pairs += counts[-1] >= 8
            estimate = baseline.estimate(p, 101 * 1000003 + i)
            runtime_total += frontend_seconds + estimate.runtime.end_to_end_seconds
            successes += estimate.pose is not None
    row["readiness"] = {
        "valid_physical_pairs": valid_pairs, "mean_correspondences": float(np.mean(counts)) if counts else 0.,
        "baseline_pose_valid_fraction": successes / max(len(counts), 1),
        "intrinsics_verified": bool(camera_ok), "depth_scale_verified": bool(scale_ok),
        "runtime_logging_enabled": spec.get("runtime_logging_enabled", True) is True and runtime_total > 0,
        "timed_pairs": len(counts), "baseline_end_to_end_seconds_sum": runtime_total,
    }
    row["evaluation_ready"] = evaluation_ready(row["readiness"])
    return row
