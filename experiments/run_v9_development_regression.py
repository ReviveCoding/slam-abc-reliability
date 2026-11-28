#!/usr/bin/env python3
"""Recompute frozen v9 profiles on the v7 cache and verify v8 preservation."""
from __future__ import annotations

import json
from pathlib import Path
import sys

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from experiments.run_v8_profile_audit import RECORDS, evaluate_run, load_record, summarize
from slam_reliability.c_v9 import assert_frozen_profiles, frozen_receipt


def main() -> None:
    out = ROOT / "results/v9_protocol/development_regression"
    out.mkdir(parents=True, exist_ok=True)
    assert_frozen_profiles()
    rows = []
    cache = ROOT / "results/v7_pair_cache"
    for tag in RECORDS:
        z = load_record(cache, tag)
        for si in range(len(z["label_seeds"])):
            for ki in range(len(z["sampler_seeds"])):
                rows.extend(evaluate_run(tag, z, si, ki))
    runs = pd.DataFrame(rows)
    all_record, all_summary = [], []
    for group in ("canonical", "stochastic_holdout", "all"):
        r, s = summarize(runs, group)
        all_record.append(r); all_summary.append(s)
    record = pd.concat(all_record, ignore_index=True)
    summary = pd.concat(all_summary, ignore_index=True)
    runs.to_csv(out / "run_metrics.csv", index=False)
    record.to_csv(out / "record_metrics.csv", index=False)
    summary.to_csv(out / "profile_summary.csv", index=False)

    expected = pd.read_csv(ROOT / "results/v8_profiles/profile_summary.csv")
    keys = ["evaluation_group", "method"]
    numeric = [c for c in expected.columns if c not in keys]
    merged = expected.merge(summary, on=keys, suffixes=("_v8", "_v9"), validate="one_to_one")
    diffs = {}
    max_abs = 0.0
    for c in numeric:
        a = merged[f"{c}_v8"].to_numpy(float)
        b = merged[f"{c}_v9"].to_numpy(float)
        d = float(np.max(np.abs(a - b))) if len(a) else 0.0
        diffs[c] = d
        max_abs = max(max_abs, d)
    payload = {
        "status": "pass" if max_abs <= 1e-12 else "fail",
        "records": RECORDS,
        "run_rows": int(len(runs)),
        "max_abs_difference_from_v8": max_abs,
        "column_max_abs_differences": diffs,
        "profiles": frozen_receipt(),
        "development_only": True,
        "blind_test": False,
    }
    (out / "summary.json").write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    if payload["status"] != "pass":
        raise SystemExit(f"v8 regression drift: {max_abs}")
    print(json.dumps(payload, indent=2))


if __name__ == "__main__":
    main()
