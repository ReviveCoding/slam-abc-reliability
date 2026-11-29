"""Projected, hash-verified readback of the six frozen sparse methods."""
from __future__ import annotations

from dataclasses import dataclass
import hashlib
import io
import json

import numpy as np
import pandas as pd

from ..contracts.pose import rigid
from .oracles import METHODS, pair_losses

KEY = ["sequence", "pair", "label_seed", "sampler_seed"]
USECOLS = [*KEY, "method", "input_sha256", "rng_seed", "reference", "reference_valid",
           "pose", "pose_valid", "failure_reason", "mode", "pose_loss", "baseline_loss"]


class _DigestReader(io.RawIOBase):
    """Hash the bytes consumed by pandas in its single projected CSV pass."""

    def __init__(self, stream):
        self.stream = stream
        self.digest = hashlib.sha256()

    def readable(self):
        return True

    def readinto(self, buffer):
        size = self.stream.readinto(buffer)
        self.digest.update(memoryview(buffer)[:size])
        return size


def method_names(protocol):
    return {**protocol["actions"], **protocol["profiles"]}


def load_rows(path, protocol):
    if path.stat().st_size != protocol["source_bytes"]:
        raise ValueError("frozen sparse matrix size mismatch")
    methods = set(method_names(protocol).values())
    with path.open("rb") as source:
        reader = _DigestReader(source)
        with pd.read_csv(reader, usecols=USECOLS, chunksize=8192,
                         keep_default_na=False, float_precision="round_trip") as chunks:
            selected = [part.loc[part.method.isin(methods)] for part in chunks]
        if reader.digest.hexdigest() != protocol["source_sha256"]:
            raise ValueError("frozen sparse matrix SHA-256 mismatch")
    return pd.concat(selected, ignore_index=True)


def decode(values):
    """Validate each unique serialized SE(3) transform before scoring it."""
    codes, texts = pd.factorize(values)
    matrices = np.full((len(texts), 4, 4), np.nan)
    for i, value in enumerate(texts):
        if value != "":
            matrix = np.asarray(json.loads(value), dtype=float)
            if not rigid(matrix):
                raise ValueError("invalid rigid transform")
            matrices[i] = matrix
    return matrices[codes]


@dataclass
class Evidence:
    keys: pd.DataFrame
    references: np.ndarray
    poses: np.ndarray
    losses: np.ndarray
    reasons: np.ndarray
    modes: np.ndarray


def verify_rows(raw, protocol):
    """Verify exact identities, including missing whole keys, before array alignment."""
    methods = method_names(protocol)
    records = protocol["development_only"]["v10_blind_reused_in_phase_1"]
    first, last = protocol["physical_pair_range_inclusive"]
    schedule = pd.MultiIndex.from_product(
        [records, range(first, last + 1), protocol["label_seeds"], protocol["sampler_seeds"]],
        names=KEY)
    if raw.duplicated([*KEY, "method"]).any():
        raise ValueError("duplicate method row")
    if raw[USECOLS].isna().any().any() or set(raw.method) != set(methods.values()):
        raise ValueError("missing value or unexpected method set")
    blocks = {}
    for name in METHODS:
        block = raw.loc[raw.method == methods[name]].set_index(KEY)
        if len(block) != len(schedule) or not schedule.isin(block.index).all():
            raise ValueError(f"missing or unexpected scheduled row for {name}")
        blocks[name] = block.loc[schedule]

    base = blocks["N"]
    keys = schedule.to_frame(index=False)
    keys["input_sha256"] = base.input_sha256.to_numpy()
    keys["reference_valid"] = base.reference_valid.to_numpy()
    if not base.input_sha256.str.fullmatch("[0-9a-f]{64}").all():
        raise ValueError("invalid input SHA-256")
    if not base.groupby(level=["sequence", "pair"])[["reference", "input_sha256"]].nunique().eq(1).all().all():
        raise ValueError("physical reference or input differs across repeats")

    refs = decode(base.reference)
    ref_valid = np.isfinite(refs[:, 0, 0])
    seed = keys.sampler_seed.to_numpy() * 1000003 + keys.pair.to_numpy()
    identity = ["reference", "input_sha256", "baseline_loss"]
    poses, losses, reasons = [], [], []
    for name, block in blocks.items():
        if not block[identity].equals(base[identity]) or not np.array_equal(block.rng_seed, seed):
            raise ValueError(f"unaligned input, reference, baseline or RNG seed for {name}")
        pose = decode(block.pose)
        valid = np.isfinite(pose[:, 0, 0])
        if (not np.array_equal(ref_valid, block.reference_valid)
                or not np.array_equal(valid, block.pose_valid)
                or not np.array_equal(~valid, block.failure_reason.ne(""))):
            raise ValueError(f"contradictory validity or failure receipt for {name}")
        loss = pair_losses(pose, refs)
        if not np.allclose(block.pose_loss, loss, atol=1e-12, rtol=1e-9):
            raise ValueError(f"stored pose loss differs for {name}")
        poses.append(pose)
        losses.append(loss)
        reasons.append(block.failure_reason.to_numpy())

    if not np.allclose(losses[0], base.baseline_loss, atol=1e-12, rtol=1e-9):
        raise ValueError("stored baseline loss differs from N")
    modes = []
    for name in ("Balanced", "Gain"):
        block = blocks[name]
        # The v10 dual fallback emits mode N and an absent pose when Half fails.
        # Its failure reason comes from Half, even if the no-correction pose exists.
        mode = block["mode"]
        if not mode.isin(["H", "F", "N"]).all() or (mode.eq("N") & blocks["H"].pose_valid).any():
            raise ValueError(f"invalid frozen profile mode for {name}")
        chosen = np.where(mode == "F", blocks["F"].pose, blocks["H"].pose)
        reason = np.where(mode == "F", blocks["F"].failure_reason, blocks["H"].failure_reason)
        if not np.array_equal(chosen, block.pose) or not np.array_equal(reason, block.failure_reason):
            raise ValueError(f"frozen profile endpoint differs for {name}")
        modes.append(mode.to_numpy())
    return Evidence(keys, refs, np.stack(poses, axis=1), np.stack(losses, axis=1),
                    np.stack(reasons, axis=1), np.stack(modes, axis=1))
