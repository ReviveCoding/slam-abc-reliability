from copy import deepcopy
import hashlib
import json
import os
from pathlib import Path

import pytest

from scripts import setup_v11_workspace as setup
from slam_reliability.contracts.dataset import seal, signed
from slam_reliability.contracts.pose import digest
from slam_reliability.v11.portable import (
    PATH_FIELDS, load_portable_records, safe_path, verify_and_relocate_record,
)


def fixture_record(tmp_path, index=0):
    cid = f"rgbd_dataset_freiburg2_fixture_{index}"
    base = tmp_path / "portable"
    root = base / "recordings" / cid
    archive = base / "archives" / (cid + ".tgz")
    root.mkdir(parents=True)
    archive.parent.mkdir(parents=True, exist_ok=True)
    archive.write_bytes(f"original archive {index}".encode())
    old_root = tmp_path / "absent-original" / "recordings" / cid
    old_archive = tmp_path / "absent-original" / "archives" / archive.name
    values = {
        "rgb.txt": b"0 rgb/0.png\n1 rgb/1.png\n",
        "depth.txt": b"0 depth/0.png\n1 depth/1.png\n",
        "groundtruth.txt": b"0 0 0 0 0 0 0 1\n1 0 0 0 0 0 0 1\n",
        "rgb/0.png": f"rgb0-{index}".encode(),
        "rgb/1.png": f"rgb1-{index}".encode(),
        "depth/0.png": f"depth0-{index}".encode(),
        "depth/1.png": f"depth1-{index}".encode(),
    }
    hashes = {}
    for name, value in values.items():
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(value)
        hashes[name] = hashlib.sha256(value).hexdigest()
    archive_hash = hashlib.sha256(archive.read_bytes()).hexdigest()
    subset = signed({
        "schema": "slam-abc-v10-tum-subset-1",
        "canonical_recording_id": cid,
        "source_archive": str(old_archive), "archive_sha256": archive_hash,
        "created_before_model_evaluation": True,
        "selection": {"selected_frames": 2},
        "subset_metadata_sha256": {k: v for k, v in hashes.items() if k.endswith(".txt")},
        "selected_file_sha256": {k: v for k, v in hashes.items() if k.endswith(".png")},
    })
    (root / "subset_manifest.json").write_text(json.dumps(subset), encoding="utf-8")
    record = {
        "name": f"fixture-{index}", "canonical_id": cid,
        "role": "calibration" if index < 4 else "blind",
        "root": str(old_root), "source_root": str(old_root),
        "source_archive": str(old_archive), "archive_sha256": archive_hash,
        "source_content_sha256": digest(hashes), "subset_manifest_sha256": subset["sha256"],
        "structural_eligible": True,
        "readiness": {
            "valid_physical_pairs": 100, "mean_correspondences": 40,
            "baseline_pose_valid_fraction": .8, "intrinsics_verified": True,
            "depth_scale_verified": True, "runtime_logging_enabled": True,
        },
    }
    return base, record


def test_relocation_needs_no_original_directory_and_preserves_evidence(tmp_path):
    base, original = fixture_record(tmp_path)
    preserved = deepcopy(original)
    subset = base / "recordings" / original["canonical_id"] / "subset_manifest.json"
    subset_bytes = subset.read_bytes()
    assert not Path(original["root"]).exists()
    actual = verify_and_relocate_record(original, base)
    assert original == preserved
    assert subset.read_bytes() == subset_bytes
    assert {k: v for k, v in actual.items() if k not in PATH_FIELDS} == {
        k: v for k, v in original.items() if k not in PATH_FIELDS
    }
    assert all(Path(actual[k]).is_relative_to(base) for k in PATH_FIELDS)


@pytest.mark.parametrize("target", ["archive", "image", "index", "subset"])
def test_relocation_rejects_changed_bytes(tmp_path, target):
    base, record = fixture_record(tmp_path)
    root = base / "recordings" / record["canonical_id"]
    if target == "archive":
        path = base / "archives" / (record["canonical_id"] + ".tgz")
    elif target == "image":
        path = root / "rgb/0.png"
    elif target == "index":
        path = root / "rgb.txt"
    else:
        path = root / "subset_manifest.json"
    if target == "subset":
        changed = json.loads(path.read_text())
        changed["created_before_model_evaluation"] = False
        path.write_text(json.dumps(changed))
    else:
        path.write_bytes(path.read_bytes() + b"changed")
    with pytest.raises(ValueError, match="SHA-256|provenance"):
        verify_and_relocate_record(record, base)


@pytest.mark.parametrize("relative", ["../escape", "/absolute", "C:/absolute", r"rgb\0.png"])
def test_portable_paths_reject_traversal_and_absolute_names(tmp_path, relative):
    with pytest.raises(ValueError, match="Unsafe"):
        safe_path(tmp_path, relative)


def test_relocation_rejects_wrong_recording_identity(tmp_path):
    base, record = fixture_record(tmp_path)
    record["root"] = str(tmp_path / "rgbd_dataset_freiburg2_other")
    with pytest.raises(ValueError, match="identity"):
        verify_and_relocate_record(record, base)


def test_relocation_rejects_unavailable_destination(tmp_path):
    base, record = fixture_record(tmp_path)
    with pytest.raises(FileNotFoundError):
        verify_and_relocate_record(record, tmp_path / "missing")


def test_split_validation_precedes_any_runtime_mapping(tmp_path):
    rows = []
    for index in range(10):
        base, record = fixture_record(tmp_path, index)
        rows.append(record)
    receipt = seal(rows)
    path = tmp_path / "split.json"
    path.write_text(json.dumps(receipt))
    with pytest.raises(ValueError, match="expected frozen split"):
        load_portable_records(base, path)
    checksum, mapped = load_portable_records(base, path, expected_split_sha256=receipt["sha256"])
    assert checksum == receipt["sha256"] and len(mapped) == 10
    assert path.read_text() == json.dumps(receipt)
    receipt["records"][0]["role"] = "blind"
    path.write_text(json.dumps(receipt))
    with pytest.raises(ValueError, match="SHA-256"):
        load_portable_records(base, path, expected_split_sha256=receipt["sha256"])


def test_setup_rejects_wrong_host_before_workspace_creation(monkeypatch, tmp_path):
    monkeypatch.setattr(setup.platform, "python_version", lambda: "3.11.8")
    with pytest.raises(RuntimeError, match="CPython 3.11.9"):
        setup.setup(tmp_path / "not-created")
    assert not (tmp_path / "not-created").exists()


@pytest.mark.parametrize("changed", ["version", "prefix", "base_prefix", "executable"])
def test_setup_rejects_incompatible_existing_environment(tmp_path, changed):
    environment = tmp_path / "workspace/.venv-v10"
    base = tmp_path / "python311"
    observed = {
        "implementation": "CPython", "version": "3.11.9",
        "prefix": str(environment), "base_prefix": str(base),
        "executable": str(environment / "Scripts/python.exe"),
    }
    observed[changed] = "3.12.0" if changed == "version" else str(tmp_path / "other")
    with pytest.raises(RuntimeError, match="environment"):
        setup.validate_venv_identity(observed, environment, base)


def test_setup_accepts_matching_recreated_environment(tmp_path):
    environment = tmp_path / "workspace/.venv-v10"
    base = tmp_path / "python311"
    setup.validate_venv_identity({
        "implementation": "CPython", "version": "3.11.9",
        "prefix": str(environment), "base_prefix": str(base),
        "executable": str(environment / "Scripts/python.exe"),
    }, environment, base)


def test_git_trust_is_process_scoped_and_preserves_existing_settings(tmp_path):
    inherited = dict(os.environ)
    inherited.update(
        GIT_CONFIG_COUNT="1", GIT_CONFIG_KEY_0="color.ui", GIT_CONFIG_VALUE_0="false",
        GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=os.devnull,
    )
    preserved = dict(inherited)
    scoped = setup.workspace_git_environment(inherited, tmp_path)
    assert inherited == preserved
    assert scoped["GIT_CONFIG_COUNT"] == "2"
    assert scoped["GIT_CONFIG_KEY_0"] == "color.ui"
    assert scoped["GIT_CONFIG_VALUE_0"] == "false"
    actual = setup.command(
        ["git", "config", "--show-scope", "--get-all", "safe.directory"],
        tmp_path, scoped, capture=True,
    ).stdout.strip().split("\t")
    assert actual == ["command", tmp_path.resolve().as_posix()]
    assert setup.command(
        ["git", "config", "--get", "color.ui"], tmp_path, scoped, capture=True,
    ).stdout.strip() == "false"


@pytest.mark.parametrize("count", ["-1", "invalid", "01"])
def test_git_trust_rejects_malformed_inherited_configuration(tmp_path, count):
    with pytest.raises(RuntimeError, match="configuration count"):
        setup.workspace_git_environment({"GIT_CONFIG_COUNT": count}, tmp_path)


def test_git_trust_rejects_incomplete_inherited_configuration(tmp_path):
    with pytest.raises(RuntimeError, match="Incomplete"):
        setup.workspace_git_environment(
            {"GIT_CONFIG_COUNT": "1", "GIT_CONFIG_KEY_0": "color.ui"}, tmp_path
        )
