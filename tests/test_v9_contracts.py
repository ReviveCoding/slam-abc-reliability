from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pytest

from slam_reliability.c_v9 import (
    EXPECTED_HASHES,
    PROFILES,
    assert_frozen_profiles,
    evaluate_accuracy_gate,
)
from slam_reliability.dataset_v9 import inspect_tum_sequence, seal_split_manifest
from slam_reliability.local_ba_v9 import (
    AccuracyReadiness,
    DeploymentReadiness,
    ba_uv,
    make_factor,
)


def _write_tum_fixture(root: Path, n: int = 101) -> None:
    (root / "rgb").mkdir(parents=True)
    (root / "depth").mkdir(parents=True)
    rgb_rows, depth_rows, gt_rows = [], [], []
    for i in range(n):
        t = 1.0 + i * 0.033
        rgb_rel = f"rgb/{i:06d}.png"
        depth_rel = f"depth/{i:06d}.png"
        (root / rgb_rel).write_bytes(f"rgb-{i}".encode())
        (root / depth_rel).write_bytes(f"depth-{i}".encode())
        rgb_rows.append(f"{t:.6f} {rgb_rel}\n")
        depth_rows.append(f"{t + 0.001:.6f} {depth_rel}\n")
        gt_rows.append(f"{t:.6f} {i * 0.001:.6f} 0 0 0 0 0 1\n")
    (root / "rgb.txt").write_text("".join(rgb_rows), encoding="utf-8")
    (root / "depth.txt").write_text("".join(depth_rows), encoding="utf-8")
    (root / "groundtruth.txt").write_text("".join(gt_rows), encoding="utf-8")


def test_frozen_profile_hashes_are_immutable():
    assert_frozen_profiles()
    assert {k: v.sha256() for k, v in PROFILES.items()} == EXPECTED_HASHES


def test_tum_quality_contract_accepts_valid_fixture(tmp_path: Path):
    root = tmp_path / "rgbd_dataset_new"
    _write_tum_fixture(root)
    q = inspect_tum_sequence(root, "new_record")
    assert q.eligible
    assert q.associated_rows == 101
    assert q.rgb_depth_association == pytest.approx(1.0)
    assert q.groundtruth_coverage == pytest.approx(1.0)


def test_split_rejects_development_record(tmp_path: Path):
    root = tmp_path / "desk2"
    root.mkdir()
    with pytest.raises(ValueError, match="development recording"):
        seal_split_manifest([
            {"name": "desk2", "root": str(root), "role": "blind", "source_recording_id": "desk2"}
        ], tmp_path / "manifest.json")


def test_split_rejects_same_source_across_roles(tmp_path: Path):
    a = tmp_path / "a"; b = tmp_path / "b"
    a.mkdir(); b.mkdir()
    with pytest.raises(ValueError, match="split leakage"):
        seal_split_manifest([
            {"name": "new_a", "root": str(a), "role": "calibration", "source_recording_id": "same"},
            {"name": "new_b", "root": str(b), "role": "blind", "source_recording_id": "same"},
        ], tmp_path / "manifest.json")


def test_accuracy_gate_pass_and_fail():
    half = [
        {"sequence": "a", "pair_gain": .10, "pair_harm": .20, "translation_drift_reduction": .40, "rotation_drift_reduction": .50, "estimator_failures": 0},
        {"sequence": "b", "pair_gain": .08, "pair_harm": .18, "translation_drift_reduction": .42, "rotation_drift_reduction": .52, "estimator_failures": 0},
    ]
    full = [
        {"sequence": "a", "pair_gain": .12, "pair_harm": .25, "translation_drift_reduction": .70, "rotation_drift_reduction": .75},
        {"sequence": "b", "pair_gain": .11, "pair_harm": .24, "translation_drift_reduction": .72, "rotation_drift_reduction": .77},
    ]
    balanced = [
        {"sequence": "a", "pair_gain": .13, "pair_harm": .21, "pair_severe": 0.0, "translation_drift_reduction": .60, "rotation_drift_reduction": .64, "estimator_failures": 0},
        {"sequence": "b", "pair_gain": .11, "pair_harm": .19, "pair_severe": 0.0, "translation_drift_reduction": .61, "rotation_drift_reduction": .65, "estimator_failures": 0},
    ]
    r = evaluate_accuracy_gate(balanced, half, full)
    assert r.passed
    bad = [dict(x, pair_severe=.01) for x in balanced]
    assert not evaluate_accuracy_gate(bad, half, full).passed


def test_local_ba_one_shot_contract_and_readiness():
    f = make_factor(
        [10.0, 20.0], [2.0, -4.0], strength=.5, mode="H",
        inlier_state="retained", confidence=.9, source_frame=3,
        correction_hash="abc",
    )
    np.testing.assert_allclose(ba_uv(f), [9.0, 22.0])
    np.testing.assert_allclose(ba_uv(f), ba_uv(f))
    a = AccuracyReadiness(6, 6, True, True)
    assert a.local_ba_accuracy_go
    assert DeploymentReadiness(True, True).realtime_go
    assert not AccuracyReadiness(0, 6, False, False).local_ba_accuracy_go
