from __future__ import annotations

import concurrent.futures
import json
import os
import shutil
import sys
import time
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
MANIFEST = REPO / "results" / "v10_baselines" / "split" / "manifest.json"
OUTPUT = REPO / "results" / "v10_baselines"
TMP = Path.home() / "Project11_External_Staging" / "SLAM_ABC_v10" / "blind_open3d_parts"
RUNTIME_REPEATS = 5
WORKERS = 4

for key in ("OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS", "MKL_NUM_THREADS"):
    os.environ[key] = "1"
sys.path.insert(0, str(REPO))
from slam_reliability.contracts.environment import assert_v10_environment


def build_unique_adapters(config):
    from slam_reliability.baselines.open3d import Open3DAdapter
    from slam_reliability.evaluation.open3d_calibration import frozen_adapters

    named = {
        "open3d_color_identity": Open3DAdapter("color", "identity"),
        "open3d_hybrid_identity": Open3DAdapter("hybrid", "identity"),
        **frozen_adapters(config),
    }
    unique = {}
    aliases = {}
    by_hash = {}
    for name, adapter in named.items():
        digest = adapter.receipt.sha256
        if digest in by_hash:
            aliases[name] = by_hash[digest]
        else:
            by_hash[digest] = name
            unique[name] = adapter
    return unique, aliases


def worker(payload):
    record, config = payload
    import os
    import sys
    import time
    for key in ("OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS", "MKL_NUM_THREADS"):
        os.environ[key] = "1"
    sys.path.insert(0, str(REPO))
    from slam_reliability.evaluation.dense import direct_matrix

    unique, aliases = build_unique_adapters(config)
    start = time.time()
    raw = direct_matrix([record], assisted=False, adapters=unique, runtime_repeats=RUNTIME_REPEATS)
    if aliases:
        copies = []
        for alias, source in aliases.items():
            duplicate = raw[raw.method == source].copy()
            duplicate["method"] = alias
            copies.append(duplicate)
        if copies:
            import pandas as pd
            raw = pd.concat([raw, *copies], ignore_index=True)
    path = TMP / (record["canonical_id"] + ".pkl")
    raw.to_pickle(path)
    return {
        "canonical_id": record["canonical_id"],
        "rows": len(raw),
        "path": str(path),
        "unique_methods_executed": sorted(unique),
        "aliases": aliases,
        "runtime_repeats": RUNTIME_REPEATS,
        "seconds": time.time() - start,
    }


if __name__ == "__main__":
    assert_v10_environment()
    import pandas as pd
    from experiments.v10_common import export
    from slam_reliability.contracts.dataset import read_split
    from slam_reliability.evaluation.artifacts import bundle, read_json
    from slam_reliability.evaluation.metrics import aggregate
    from slam_reliability.evaluation.open3d_calibration import load_frozen

    if TMP.exists():
        shutil.rmtree(TMP)
    TMP.mkdir(parents=True)
    split, records = read_split(MANIFEST, "blind")
    _, direct_hash, freeze_receipt = load_frozen(OUTPUT, split)
    config = freeze_receipt["config"]
    unique, aliases = build_unique_adapters(config)
    start = time.time()
    receipts = []
    with concurrent.futures.ProcessPoolExecutor(max_workers=WORKERS) as executor:
        futures = {executor.submit(worker, (record, config)): record["canonical_id"] for record in records}
        for future in concurrent.futures.as_completed(futures):
            row = future.result()
            receipts.append(row)
            print(json.dumps(row), flush=True)
    raw = pd.concat([pd.read_pickle(row["path"])
                     for row in sorted(receipts, key=lambda item: item["canonical_id"])], ignore_index=True)
    tables = aggregate(raw)
    folder = OUTPUT / "open3d_blind"
    if folder.exists():
        shutil.rmtree(folder)
    with bundle(folder) as stage:
        export(stage, raw, "open3d", tables,
               role="blind", split_sha256=split, freeze_sha256=None,
               direct_freeze_sha256=direct_hash,
               records=sorted(record["canonical_id"] for record in records),
               methods=sorted(raw.method.unique()), gate={}, blind_test=True,
               runtime_repeats=RUNTIME_REPEATS, parallel_workers=WORKERS,
               deduplicated_config_aliases=aliases,
               worker_receipts=sorted(receipts, key=lambda item: item["canonical_id"]))
    execution = {
        "schema": "slam-abc-v10-blind-open3d-execution-1",
        "split_sha256": split,
        "direct_freeze_sha256": direct_hash,
        "records": sorted(receipts, key=lambda item: item["canonical_id"]),
        "raw_rows": len(raw),
        "methods": sorted(raw.method.unique()),
        "unique_methods_executed": sorted(unique),
        "deduplicated_config_aliases": aliases,
        "runtime_repeats": RUNTIME_REPEATS,
        "elapsed_seconds": time.time() - start,
    }
    data_dir = OUTPUT / "data"
    data_dir.mkdir(parents=True, exist_ok=True)
    (data_dir / "BLIND_OPEN3D_EXECUTION_RECEIPT.json").write_text(
        json.dumps(execution, indent=2) + "\n", encoding="utf-8", newline="\n")
    print(json.dumps({
        "split_sha256": split,
        "records": len(records),
        "methods": sorted(raw.method.unique()),
        "unique_methods_executed": sorted(unique),
        "aliases": aliases,
        "raw_rows": len(raw),
        "elapsed_seconds": time.time() - start,
        "folder": str(folder),
    }, indent=2))
