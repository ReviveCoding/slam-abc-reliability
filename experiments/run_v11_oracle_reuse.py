#!/usr/bin/env python3
"""Recompute frozen-v10 development diagnostics for SLAM-ABC v11 Phase 1."""
from __future__ import annotations

import argparse
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from slam_reliability.contracts.dataset import verified
from slam_reliability.contracts.environment import assert_v10_environment
from slam_reliability.dataset_v9 import sha256_file
from slam_reliability.evaluation.artifacts import read_json, staging, write_json
from slam_reliability.v11.diagnostics import (overall_summary, pair_diagnostics,
                                               summarize_windows, window_diagnostics)
from slam_reliability.v11.evidence import load_rows, verify_rows
from slam_reliability.v11.oracles import ROLE


def publish(root, tables, summary):
    """Publish together. A rerun checks the committed numerical artifacts byte-for-byte."""
    destination = root / "results/v11_validity_risk_value/oracle_reuse"
    if destination.resolve() != destination:
        raise ValueError("v11 output path redirected")
    destination.parent.mkdir(exist_ok=True, parents=True)
    with staging(destination.parent) as stage:
        for filename, table in tables.items():
            table.to_csv(stage / filename, index=False, lineterminator="\n", float_format="%.17g")
        summary["table_sha256"] = {name: sha256_file(stage / name) for name in tables}
        write_json(stage / "summary.json", summary)
        if destination.exists():
            for artifact in stage.iterdir():
                existing = destination / artifact.name
                if not existing.is_file() or sha256_file(existing) != sha256_file(artifact):
                    raise ValueError(f"existing v11 output differs: {existing}")
        else:
            stage.rename(destination)
    return destination


def run():
    env = assert_v10_environment()
    protocol_file = ROOT / "protocol_v11.json"
    protocol = read_json(protocol_file)
    manifest = verified(read_json(ROOT / "results/v10_baselines/data/RAW_ARTIFACT_MANIFEST.json"))
    source = protocol["source"]
    frozen = next(item for item in manifest["files"] if item["path"] == source)
    if (frozen["bytes"], frozen["sha256"]) != (protocol["source_bytes"], protocol["source_sha256"]):
        raise ValueError("v11 input differs from v10 raw artifact manifest")

    raw = load_rows(ROOT / source, protocol)
    evidence = verify_rows(raw, protocol)
    pairs, pair_records = pair_diagnostics(evidence)
    windows = window_diagnostics(evidence, protocol)
    window_records = summarize_windows(windows)
    summary = {
        "schema": "slam-abc-v11-oracle-reuse-1", "evidence_role": ROLE, "deployable": False,
        "confirmatory": False, "source": source, "source_sha256": frozen["sha256"],
        "protocol_sha256": sha256_file(protocol_file),
        "runtime": {key: env[key] for key in ("python_version", "virtual_environment_name", "packages",
                                              "lock_sha256", "thread_variables")},
        "verified_method_rows": len(raw), **overall_summary(pairs, pair_records, window_records),
    }
    return publish(ROOT, {"pair_oracle.csv": pairs, "pair_by_record.csv": pair_records,
                          "sequence_windows.csv": windows, "sequence_by_record.csv": window_records},
                   summary)


if __name__ == "__main__":
    argparse.ArgumentParser(description=__doc__).parse_args()
    print(f"Verified v11 development diagnostics in {run()}")
