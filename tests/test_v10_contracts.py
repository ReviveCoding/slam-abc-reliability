import hashlib
import tarfile

import cv2
import numpy as np
import pytest

from slam_reliability.contracts.dataset import (DEVELOPMENT, PINNED, canonical_id, check_archive,
    digest, evaluation_ready, read_split, seal, signed)
from slam_reliability.evaluation.artifacts import write_json
from slam_reliability.evaluation.recordings import (checked_frames, correction_features_v10,
    features, inspect_record)
from slam_reliability.rgbd_backend import K


def source(index=0, role="blind"):
    name = f"rgbd_dataset_freiburg2_fixture_{index}"
    return {"name": f"label{index}", "canonical_id": name, "root": f"raw/{name}", "role": role,
            "source_archive": f"archives/{name}.tgz", "archive_sha256": digest(index),
            "source_content_sha256": digest([index]), "structural_eligible": True,
            "readiness": {"valid_physical_pairs": 100, "mean_correspondences": 40,
                          "baseline_pose_valid_fraction": .8, "intrinsics_verified": True,
                          "depth_scale_verified": True, "runtime_logging_enabled": True}}


@pytest.mark.parametrize("alias", ["fr3_walking_xyz", "rgbd_dataset_freiburg3_walking_xyz",
    "https://mirror.test/a/rgbd_dataset_freiburg3_walking_xyz.tgz?download=1"])
def test_alias_registry(alias):
    assert canonical_id(alias) == "rgbd_dataset_freiburg3_walking_xyz"


@pytest.mark.parametrize("field,value", [("name", "fr1_room_new"), ("root", "data/fr1_xyz/subset"),
    ("source_root", "data/fr2_desk"), ("source_archive", "archives/rgbd_dataset_freiburg1_360.tgz"),
    ("source_recording_id", "desk2"), ("archive_sha256", PINNED[canonical_id("fr1_desk")])])
def test_development_source_disguised_as_independent(field, value):
    with pytest.raises(ValueError, match="source|development"):
        seal([{**source(), field: value}])


def test_development_id_alone_is_excluded():
    r = {**source(), "canonical_id": canonical_id("plant"), "root": "raw/x", "source_archive": "copy.tgz"}
    assert canonical_id("plant") in DEVELOPMENT
    with pytest.raises(ValueError, match="development"):
        seal([r])


@pytest.mark.parametrize("field", ["canonical_id", "source_root", "archive_sha256", "source_archive",
                                   "source_content_sha256", "source_recording_id", "source_root_identity"])
@pytest.mark.parametrize("first_role", ["calibration", "development"])
def test_cross_role_identity_collision(field, first_role):
    a, b = source(1, first_role), source(2)
    a["root"], b["root"] = "raw/a", "raw/b"
    a["source_archive"], b["source_archive"] = "a.tgz", "b.tgz"
    if field in ("source_root", "source_recording_id", "source_root_identity"):
        a[field] = "shared"
    b[field] = a[field]
    with pytest.raises(ValueError, match="leakage|duplicate"):
        seal([a, b])


def test_expected_hash_cannot_be_replaced_or_unbound():
    cid = canonical_id("fr3_sitting_static")
    expected = PINNED[cid]
    r = {"archive_sha256": digest("repacked")}
    with pytest.raises(ValueError):
        check_archive(r, cid)
    receipt = signed({"canonical_id": cid, "expected_sha256": expected, "observed_sha256": r["archive_sha256"],
                      "reviewer": "archive curator", "reason": "verified repack"})
    check_archive({**r, "manual_override": receipt}, cid)
    for override in ({**receipt, "reason": "changed"}, signed({"reason": "fine"}),
                     signed({**{k: v for k, v in receipt.items() if k != "sha256"}, "canonical_id": "other"})):
        with pytest.raises(ValueError):
            check_archive({**r, "manual_override": override}, cid)
    with pytest.raises(ValueError):
        check_archive({**r, "expected_sha256": r["archive_sha256"]}, cid)
    with pytest.raises(ValueError):
        check_archive({**r, "expected_sha256": digest("expected")}, canonical_id("fr2_pioneer_slam"))


@pytest.mark.parametrize("key,bad", [("valid_physical_pairs", 99), ("mean_correspondences", 39.99),
    ("baseline_pose_valid_fraction", .799), ("mean_correspondences", float("inf")),
    ("intrinsics_verified", 1), ("depth_scale_verified", False), ("runtime_logging_enabled", False)])
def test_readiness_separate_from_structure(key, bad):
    r = source()
    assert evaluation_ready(r["readiness"])
    with pytest.raises(ValueError):
        seal([{**r, "structural_eligible": False}])
    r["readiness"][key] = bad
    assert r["structural_eligible"] and not evaluation_ready(r["readiness"])
    with pytest.raises(ValueError):
        seal([r])


def test_read_split_validates_hash_role_size_and_independence(tmp_path):
    rows = [source(i, "calibration" if i < 4 else "blind") for i in range(10)]
    path = tmp_path / "split.json"
    with pytest.raises(ValueError):
        read_split(path, "blind")
    receipt = seal(rows)
    write_json(path, receipt)
    assert len(read_split(path, "blind")[1]) == 6
    write_json(path, seal(rows[:-1]))
    with pytest.raises(ValueError):
        read_split(path, "blind")
    receipt["records"][0]["role"] = "blind"
    write_json(path, receipt)
    with pytest.raises(ValueError, match="SHA-256"):
        read_split(path, "blind")


def test_offline_archive_preflight_and_content_binding(tmp_path):
    cid = canonical_id("fr2_fixture")
    root = tmp_path / cid
    root.mkdir()
    # 301 registered frames give 101 selected frames at the frozen stride.
    # Distinct ancillary bytes preserve frame identity without changing feature content.
    texture = np.random.default_rng(2).integers(0, 255, (140, 180), dtype=np.uint8)
    encoded = cv2.imencode(".png", texture)[1].tobytes()
    depth = np.linspace(6000, 14000, texture.size).reshape(texture.shape).astype("uint16")
    (root / "z.png").write_bytes(cv2.imencode(".png", depth)[1].tobytes())
    rgb, depths, gt = [], [], []
    for i in range(301):
        t = f"{i / 30:.8f}"
        name = f"rgb{i}.png"
        (root / name).write_bytes(encoded + i.to_bytes(2, "big"))
        rgb.append(f"{t} {name}")
        depths.append(f"{t} z.png")
        gt.append(f"{t} 0 0 0 0 0 0 1")
    for name, lines in (("rgb.txt", rgb), ("depth.txt", depths), ("groundtruth.txt", gt)):
        (root / name).write_text("\n".join(lines))
    archive = tmp_path / (cid + ".tgz")
    with tarfile.open(archive, "w:gz") as tar:
        tar.add(root, arcname=cid)
    spec = {"name": "new fixture", "root": str(root), "role": "calibration",
            "source_archive": str(archive), "intrinsics": K.tolist(), "depth_scale": 5000.,
            "intrinsics_verified": True, "depth_scale_verified": True}
    record = inspect_record(spec)
    assert record["structural_eligible"] and record["evaluation_ready"]
    assert record["readiness"]["valid_physical_pairs"] == 100
    assert record["archive_sha256"] == hashlib.sha256(archive.read_bytes()).hexdigest()
    assert len(checked_frames(record)[1]) == 101
    (root / "z.png").write_bytes(b"changed")
    with pytest.raises(ValueError, match="changed"):
        checked_frames(record)
    with pytest.raises(ValueError, match="differs from archive"):
        inspect_record(spec)


def test_record_intrinsics_parameterize_unprojection_and_correction_features():
    rng = np.random.default_rng(9001)
    rgb = rng.integers(0, 255, (120, 160, 3), dtype=np.uint8)
    depth = np.full((120, 160), 10000, dtype=np.uint16)
    k1 = np.array([[525., 0., 79.5], [0., 525., 59.5], [0., 0., 1.]])
    k2 = np.array([[420., 0., 70.], [0., 430., 55.], [0., 0., 1.]])
    extractor1 = cv2.ORB_create(nfeatures=300, fastThreshold=10)
    extractor2 = cv2.ORB_create(nfeatures=300, fastThreshold=10)
    a = features((0., '', ''), (rgb, depth), extractor1, 5000., k1)
    b = features((0., '', ''), (rgb, depth), extractor2, 5000., k2)
    np.testing.assert_array_equal(a.pixels, b.pixels)
    np.testing.assert_array_equal(a.depth_valid, b.depth_valid)
    assert len(a.pixels) > 20
    assert not np.allclose(a.points, b.points)
    uv = np.array([[20., 30.], [120., 90.]])
    xyz = np.array([[.2, -.1, 2.], [-.3, .4, 3.]])
    assert not np.allclose(correction_features_v10(uv, xyz, 1., k1),
                           correction_features_v10(uv, xyz, 1., k2))
