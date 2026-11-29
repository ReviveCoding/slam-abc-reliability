from __future__ import annotations

import hashlib
import json
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from slam_reliability.v11.evidence import USECOLS, verify_rows
from slam_reliability.v11.oracles import (
    ACTIONS, FAILURE_LOSS, endpoint_loss, pair_losses, pair_oracle, sequence_oracle,
)

ROOT = Path(__file__).resolve().parents[1]


def transform(x=0.0, y=0.0, z=0.0):
    value = np.eye(4)
    value[:3, 3] = [x, y, z]
    return value


def encoded(value):
    return "" if value is None else json.dumps(np.asarray(value).tolist(), separators=(",", ":"))


def tiny_protocol():
    return {
        "actions": {"N": "no_correction", "M": "mask_lm_frozen", "H": "half", "F": "full"},
        "profiles": {"Balanced": "dual_balanced", "Gain": "dual_gain"},
        "development_only": {"v10_blind_reused_in_phase_1": ["fixture"]},
        "physical_pair_range_inclusive": [1, 1],
        "label_seeds": [11],
        "sampler_seeds": [101],
    }


def tiny_rows(reference=True):
    ref = transform(0.1) if reference else None
    poses = {
        "no_correction": transform(0.0),
        "mask_lm_frozen": transform(0.0),
        "half": transform(0.05),
        "full": transform(0.1),
        "dual_balanced": transform(0.05),
        "dual_gain": transform(0.1),
    }
    rows = []
    for method, pose in poses.items():
        loss = FAILURE_LOSS if ref is None else float(endpoint_loss(pose, ref))
        rows.append({
            "sequence": "fixture", "pair": 1, "label_seed": 11, "sampler_seed": 101,
            "method": method, "input_sha256": "a" * 64, "rng_seed": 101 * 1000003 + 1,
            "reference": encoded(ref), "reference_valid": ref is not None,
            "pose": encoded(pose), "pose_valid": True, "failure_reason": "", "mode": (
                "H" if method == "dual_balanced" else "F" if method == "dual_gain" else ""
            ), "pose_loss": loss, "baseline_loss": FAILURE_LOSS if ref is None else 0.01,
        })
    return pd.DataFrame(rows, columns=USECOLS)


def test_endpoint_loss_and_failure_recomputation():
    reference = transform(1.0)
    poses = np.stack([transform(0.0), transform(1.0), np.full((4, 4), np.nan)])
    losses = pair_losses(poses, np.broadcast_to(reference, poses.shape))
    assert losses[0] == pytest.approx(1.0)
    assert losses[1] == pytest.approx(0.0)
    assert losses[2] == FAILURE_LOSS


def test_pair_oracle_ties_follow_n_m_h_f_order():
    losses = np.array([[0.2, 0.2, 0.3, 0.4], [0.4, 0.1, 0.1, 0.1]])
    selected = pair_oracle(losses)
    assert [ACTIONS[index] for index in selected] == ["N", "M"]


@pytest.mark.parametrize("horizon", [3, 5])
def test_exact_sequence_oracle_is_deterministic(horizon):
    poses = np.empty((horizon, 4, 4, 4))
    references = np.stack([transform(0.1) for _ in range(horizon)])
    for step in range(horizon):
        poses[step] = np.stack([transform(0.0), transform(0.02), transform(0.05), transform(0.1)])
    allowed = np.ones((horizon, 4), dtype=bool)
    first = sequence_oracle(poses, references, allowed)
    second = sequence_oracle(poses, references, allowed)
    assert first == second
    assert first.path == "F" * horizon
    assert first.loss == pytest.approx(0.0, abs=1e-14)


def test_beam_h10_is_deterministic_and_retains_best_path():
    horizon = 10
    poses = np.empty((horizon, 4, 4, 4))
    references = np.stack([transform(0.1) for _ in range(horizon)])
    for step in range(horizon):
        poses[step] = np.stack([transform(0.0), transform(0.02), transform(0.05), transform(0.1)])
    allowed = np.ones((horizon, 4), dtype=bool)
    first = sequence_oracle(poses, references, allowed, beam_width=64)
    second = sequence_oracle(poses, references, allowed, beam_width=64)
    assert first == second
    assert first.path == "F" * horizon


def test_sequence_oracle_retains_no_feasible_path():
    poses = np.full((3, 4, 4, 4), np.nan)
    references = np.stack([transform(0.1) for _ in range(3)])
    result = sequence_oracle(poses, references, np.ones((3, 4), dtype=bool))
    assert result.status == "no_feasible_path"
    assert result.loss == FAILURE_LOSS
    assert result.path == ""


def test_verify_rows_rejects_duplicates_and_missing_rows():
    protocol = tiny_protocol()
    rows = tiny_rows()
    evidence = verify_rows(rows, protocol)
    assert len(evidence.keys) == 1
    with pytest.raises(ValueError, match="duplicate"):
        verify_rows(pd.concat([rows, rows.iloc[[0]]], ignore_index=True), protocol)
    with pytest.raises(ValueError, match="missing|unexpected"):
        verify_rows(rows.iloc[:-1].copy(), protocol)


def test_missing_reference_is_coverage_not_dropped():
    evidence = verify_rows(tiny_rows(reference=False), tiny_protocol())
    assert len(evidence.keys) == 1
    assert not bool(evidence.keys.reference_valid.iloc[0])
    assert np.all(evidence.losses == FAILURE_LOSS)


def test_v10_source_is_frozen_by_size_and_sha256():
    protocol = json.loads((ROOT / "protocol_v11.json").read_text(encoding="utf-8"))
    source = ROOT / protocol["source"]
    digest = hashlib.sha256()
    with source.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1 << 20), b""):
            digest.update(chunk)
    assert source.stat().st_size == protocol["source_bytes"]
    assert digest.hexdigest() == protocol["source_sha256"]
