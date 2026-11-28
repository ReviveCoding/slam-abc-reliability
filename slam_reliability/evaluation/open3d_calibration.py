"""Calibration-only selection and split-bound freeze for standard Open3D odometry."""
from __future__ import annotations

from dataclasses import asdict
from functools import lru_cache
from itertools import product
from pathlib import Path
import json

import numpy as np
import pandas as pd

from ..baselines.open3d import Open3DAdapter
from .artifacts import bundle, manifest, read_json, read_receipt, write_json
from .dense import direct_matrix
from .metrics import aggregate, runtime_complete

ORDER = ["severe_harm", "failures", "worst_record_loss", "record_equal_loss", "runtime"]
TERMS = ("color", "hybrid")
DEPTH_DIFFS = (.03, .05, .07)


def json_config(adapter: Open3DAdapter) -> dict:
    """Return the canonical JSON representation used in freeze receipts."""
    return json.loads(json.dumps(asdict(adapter)))


def grid():
    return {
        f"open3d_{term}_d{int(round(diff * 1000)):03d}": Open3DAdapter(
            term, "identity", max_depth_diff=diff
        )
        for term, diff in product(TERMS, DEPTH_DIFFS)
    }


def registry():
    return {
        key: {**asdict(adapter.receipt), "sha256": adapter.receipt.sha256}
        for key, adapter in grid().items()
    }


def score(record, adapters):
    rows = []
    for key, adapter in adapters.items():
        part = record[record.method == key]
        rows.append(
            {
                "term": adapter.term,
                "candidate": key,
                "config_sha256": adapter.receipt.sha256,
                "severe_harm": part.pair_severe.mean(),
                "failures": part.estimator_failures.sum(),
                "worst_record_loss": part.mean_loss.max(),
                "record_equal_loss": part.mean_loss.mean(),
                "runtime": part.end_to_end_seconds.mean(),
            }
        )
    return pd.DataFrame(rows)


def select(scores):
    candidates = grid()
    if (
        set(scores.candidate) != set(candidates)
        or scores.candidate.duplicated().any()
        or not np.isfinite(scores[ORDER]).all().all()
        or (scores[ORDER] < 0).any().any()
        or (scores.runtime <= 0).any()
    ):
        raise ValueError("incomplete or invalid Open3D calibration grid")
    for row in scores.itertuples():
        adapter = candidates[row.candidate]
        if row.term != adapter.term or row.config_sha256 != adapter.receipt.sha256:
            raise ValueError("Open3D calibration configuration mismatch")
    best = scores.sort_values([*ORDER, "candidate"]).drop_duplicates("term")
    return {row.term: row.candidate for row in best.itertuples()}


@lru_cache(maxsize=8)
def audit_calibration(folder):
    receipt = read_receipt(folder, "calibration.json")
    raw = pd.read_csv(folder / "pair_rows.csv", float_precision="round_trip", low_memory=False)
    candidates = grid()
    expected = set(candidates)
    if (
        set(raw.method) != expected
        or sorted(raw.sequence.unique()) != receipt["records"]
        or receipt["role"] != "calibration"
        or len(receipt["records"]) != 4
        or not all(runtime_complete(row) for row in raw.itertuples())
    ):
        raise ValueError("Open3D calibration records, methods or runtime incomplete")
    scores = pd.read_csv(folder / "CALIBRATION_RESULTS.csv", float_precision="round_trip")
    chosen = select(scores)
    entries = read_json(folder / "BASELINE_REGISTRY.json")
    for key, group in raw.groupby("method"):
        if set(group.config_sha256) != {entries[key]["sha256"]}:
            raise ValueError("Open3D calibration input config mismatch")
    return receipt, chosen


def calibrate(folder, split_hash, records, *, runtime_repeats=1):
    if len(records) != 4 or any(record["role"] != "calibration" for record in records):
        raise ValueError("four sealed calibration records required")
    candidates = grid()
    with bundle(folder) as stage:
        raw = direct_matrix(records, adapters=candidates, runtime_repeats=runtime_repeats)
        _, record, _ = aggregate(raw)
        raw.to_csv(stage / "pair_rows.csv", index=False, lineterminator="\n")
        score(record, candidates).to_csv(
            stage / "CALIBRATION_RESULTS.csv", index=False, lineterminator="\n"
        )
        write_json(stage / "BASELINE_REGISTRY.json", registry())
        write_json(
            stage / "calibration.json",
            manifest(
                stage,
                split_sha256=split_hash,
                role="calibration",
                records=sorted(record["canonical_id"] for record in records),
                runtime_repeats=runtime_repeats,
                candidates=len(candidates),
            ),
        )


def freeze(calibration, destination, split_hash, records):
    receipt, chosen = audit_calibration(calibration)
    if (
        receipt["split_sha256"] != split_hash
        or len(records) != 4
        or receipt["records"] != sorted(record["canonical_id"] for record in records)
    ):
        raise ValueError("Open3D freeze requires calibration from the same split")
    candidates = grid()
    selected = {term: json_config(candidates[key]) for term, key in chosen.items()}
    adapters = frozen_adapters(selected)
    hashes = {key: adapter.receipt.sha256 for key, adapter in adapters.items()}
    with bundle(destination) as stage:
        (stage / "CONFIG_HASHES.txt").write_text(
            "".join(f"{value}  {key}\n" for key, value in sorted(hashes.items())),
            encoding="utf-8",
            newline="\n",
        )
        write_json(
            stage / "OPEN3D_FREEZE_RECEIPT.json",
            manifest(
                stage,
                split_sha256=split_hash,
                calibration_sha256=receipt["sha256"],
                selection=chosen,
                config=selected,
                config_hashes=hashes,
                selection_order=ORDER,
                primary_direct="open3d_hybrid_frozen",
            ),
        )


def frozen_adapters(config):
    if set(config) != set(TERMS):
        raise ValueError("incomplete frozen Open3D configurations")
    return {
        f"open3d_{term}_frozen": Open3DAdapter(**options)
        for term, options in config.items()
    }


def load_frozen(root, split_hash):
    root = Path(root)
    receipt = read_receipt(root / "open3d_freeze", "OPEN3D_FREEZE_RECEIPT.json")
    calibration, chosen = audit_calibration(root / "open3d_calibration")
    if (
        receipt["split_sha256"] != split_hash
        or calibration["split_sha256"] != split_hash
        or receipt["calibration_sha256"] != calibration["sha256"]
        or receipt["selection"] != chosen
    ):
        raise ValueError("Open3D freeze differs from split or calibration")
    candidates = grid()
    expected = {term: json_config(candidates[key]) for term, key in chosen.items()}
    if receipt["config"] != expected:
        raise ValueError("Open3D frozen configuration differs from calibration selection")
    adapters = frozen_adapters(expected)
    if receipt["config_hashes"] != {
        key: adapter.receipt.sha256 for key, adapter in adapters.items()
    }:
        raise ValueError("Open3D configuration or library version changed")
    return adapters, receipt["sha256"], receipt
