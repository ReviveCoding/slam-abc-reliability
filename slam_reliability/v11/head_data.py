"""Sealed scheduled geometry, first-action labels and outer recording partitions."""
from __future__ import annotations

from dataclasses import dataclass
import hashlib
import os
from pathlib import Path
import sys

import numpy as np
import pandas as pd

from experiments.run_v11_phase2 import (RAW, ROOT, THREADS, V10, assert_v10_environment,
                                         read_csv, validate_alignment)
from ..contracts.dataset import verified
from ..dataset_v9 import sha256_file
from ..evaluation.artifacts import read_json, read_receipt
from .candidates import ONLINE
from .evidence import decode
from .online import FEATURES, KEY, online_frame, choose
from .ablation import rule_cost
from .oracles import endpoint_loss
from .phase2_analysis import verify_geometry

SEED = 110101
HORIZONS = (3, 5, 10)
COMPONENTS = ("translation", "rotation", "combined")
INPUTS = ("correspondences", "depth_median_m", "depth_p10_m", "depth_p90_m", "flow_median_px",
          "baseline_jac_condition", "baseline_motion_m", "baseline_motion_rad", "previous_motion_m")
PINS = {"candidates": "7d30885b6bc86f6f1a7557a2efb0fbb87f6b42b612eff7ed0ec6abf9b8455fc9",
        "context": "88735604292c1941f9d74bd84835f91b9991f54d293dd1fb905edd98c707e3f4",
        "trust_region": "472f2a340849e3bf239f85be4a9c0772ddb510d5befb39323c5d4e404e5e10d4",
        "taxonomy": "89501537d727d723b50c3aef8d5fb22be061ae6ebe1eb4f7651407def94ea51b"}


def environment():
    env = assert_v10_environment()
    if (Path(sys.executable).resolve() != (ROOT / ".venv-v10/Scripts/python.exe").resolve()
            or env["lock_sha256"] != "e318062fd2d7e7ca283a8a371a7512b9cf3dd1ef100e707f9e575eafa97f920e"
            or any(os.environ.get(v) != "1" for v in THREADS)):
        raise RuntimeError("v11 environment mismatch")
    for path, digest in (
        ("protocol_v11.json","e51390abdd92532ee7f52f0b7c8a42772041a69c509bbdd8ffa6af029556da8e"),
        ("docs/V11_HEAD_PROTOCOL.md","54f4f759d175b59fd1f2f2fec1eddb5322fbd87c3c2f93fece4d5c6d6e2b64b9"),
    ):
        if sha256_file(ROOT/path) != digest:
            raise ValueError(f"preregistered protocol changed: {path}")
    return env


def frozen_raw():
    receipt = read_json(V10 / "data/RAW_ARTIFACT_MANIFEST.json")
    if receipt["sha256"] != RAW:
        raise ValueError("raw manifest changed")
    for entry in verified(receipt)["files"]:
        path = ROOT / entry["path"]
        if path.stat().st_size != entry["bytes"] or sha256_file(path) != entry["sha256"]:
            raise ValueError(f"frozen raw evidence changed at {path}")


def require_index(actual, expected):
    if not actual.is_unique or not actual.equals(expected):
        raise ValueError("duplicate, missing or misordered physical keys")


def feature_matrix(frame):
    if tuple(frame.columns) != INPUTS or not set(INPUTS).issubset(FEATURES):
        raise ValueError("head feature allowlist mismatch")
    x = frame.to_numpy(dtype=float)
    if np.isinf(x).any():
        raise ValueError("infinite online feature")
    return x


def folds(meta):
    recording = meta.sequence.to_numpy()
    for design, field in (("LORO", "sequence"), ("LORGO", "motion")):
        for held, group in meta.groupby(field, sort=True):
            test = sorted(set(group.sequence))
            available = sorted(set(recording) - set(test), key=lambda name:
                               hashlib.sha256(f"{SEED}/{name}".encode()).digest())
            roles = dict(fit=available[4:], calibration=available[:2], tuning=available[2:4], test=test)
            if not all(roles.values()) or len(set(sum(roles.values(), []))) != sum(map(len, roles.values())):
                raise ValueError("empty or contaminated recording partition")
            masks = {k: np.isin(recording, names) for k, names in roles.items()}
            if not np.array_equal(masks["test"], meta[field].eq(held)):
                raise ValueError("atlas regime crosses recording split")
            yield design, held, roles, masks


def endpoint_parts(pose, ref):
    t = np.square(pose[..., :3, 3] - ref[..., :3, 3]).sum(axis=-1)
    # Use the standalone rotation block to avoid cancellation for small angles.
    rotation_only = pose.copy()
    rotation_only[..., :3, 3] = ref[..., :3, 3]
    r = endpoint_loss(rotation_only, ref) / .1
    combined = np.where(np.isfinite(t + r), t + .1 * r, 1.)
    return np.stack((t, r, combined), axis=-1)


def first_step_labels(data, h):
    """Rectangular schedule. NaN combined means no objective, 1.0 means failed path."""
    target = np.full((len(data.meta), len(ONLINE), 3), np.nan)
    loss = target.copy()
    for indices in data.meta.groupby("sequence").indices.values():
        n = len(indices) - h + 1
        start = indices[:n]
        reference = data.refs[start].copy()
        endpoint = data.poses[start].copy()
        for offset in range(1, h):
            step = indices[offset:offset+n]
            reference = reference @ data.refs[step]
            endpoint = endpoint @ data.poses[step, 1, None]
        covered = np.isfinite(reference[:, 0, 0])
        score = endpoint_parts(endpoint[covered], reference[covered, None])
        loss[start[covered]] = score
        target[start[covered]] = score[:, 1:2] - score
    return target, loss


@dataclass
class Data:
    meta: pd.DataFrame
    x: pd.DataFrame
    online: pd.DataFrame
    refs: np.ndarray
    poses: np.ndarray
    loss: np.ndarray
    valid: np.ndarray
    extra: np.ndarray
    common_cost: np.ndarray
    direct: np.ndarray
    profile_cost: np.ndarray
    full_rate: np.ndarray
    modes: pd.DataFrame
    trust: dict
    objectives: pd.DataFrame


def load(root):
    environment()
    frozen_raw()
    for folder, digest in PINS.items():
        if read_receipt(root / folder, "receipt.json")["sha256"] != digest:
            raise ValueError(f"changed upstream bundle {folder}")
    pairs = read_csv(root / "candidates/pairs.csv.gz").sort_values(KEY).reset_index(drop=True)
    rows = read_csv(root / "candidates/canonical.csv.gz")
    validate_alignment(rows, pairs)
    verify_geometry(rows, pairs)
    index = pd.MultiIndex.from_frame(pairs[KEY])
    protocol = read_json(ROOT / "protocol_v11.json")
    names = sorted(sum(protocol["development_only"].values(), []))
    require_index(index, pd.MultiIndex.from_product([names, range(1, 240)], names=KEY))
    covered = pairs.reference_valid.to_numpy()
    x = online_frame(read_csv(root / "context/online.csv.gz").set_index(KEY))
    atlas = read_csv(root / "context/regime_atlas.csv.gz").set_index(KEY)
    for frame in (x, atlas):
        require_index(frame.index, index[covered])
    np.testing.assert_array_equal(feature_matrix(x.loc[:, INPUTS]), feature_matrix(pairs.loc[covered, INPUTS]))
    wide = rows[rows.action.isin(ONLINE)].pivot(index=KEY, columns="action").reindex(index)
    def field(col):
        return wide[col].loc[:, ONLINE].to_numpy(float)
    extra = field("solver_stage_s") + field("correction_s")
    extra[:, 0] = np.where(covered, 0., np.nan)
    cost = field("candidate_s")[:, 0] + field("baseline_check_s")[:, 0]
    poses = np.stack([decode(wide.pose[a].fillna("")) for a in ONLINE], axis=1)
    refs = decode(pairs.reference.fillna(""))
    if not np.array_equal(covered, np.isfinite(refs[:, 0, 0])):
        raise ValueError("unreceipted reference coverage")
    meta = pairs[KEY].copy()
    static = atlas.reset_index()[["sequence", "motion", "scene", "range_metadata"]].drop_duplicates()
    meta = meta.merge(static, validate="many_to_one", on="sequence")
    meta["support"] = np.select([pairs.correspondences < 40, pairs.correspondences < 120],
                                ["under_40", "40_to_119"], "120_plus")
    meta["covered"] = covered
    full = pairs.balanced_mode.eq("F").groupby(pairs.sequence).transform(
        lambda g: g.shift().rolling(8, min_periods=1).mean()).fillna(0.)
    trust = {}
    for rule in ("max_safe_partial", "guarded_F"):
        actions = choose(x, rule, "middle")
        ids = np.full(len(pairs), -1)
        ids[covered] = pd.Index(ONLINE).get_indexer(actions)
        costs = np.full(len(pairs), np.nan)
        costs[covered] = rule_cost(wide.loc[covered], rule, actions)
        trust[rule] = (ids, costs)
    return Data(meta, pairs.loc[:, INPUTS], x, refs, poses, field("loss"), field("valid"),
                extra, cost, field("candidate_s"), field("candidate_s")[:, 0] + extra[:, -2]
                + field("solver_stage_s")[:, -1], full.to_numpy(), pairs[["balanced_mode", "gain_mode"]],
                trust,
                read_csv(root / "context/objective_windows.csv.gz"))
