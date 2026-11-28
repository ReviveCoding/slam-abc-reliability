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
TMP = Path.home() / "Project11_External_Staging" / "SLAM_ABC_v10" / "blind_sparse_parts"
for key in ("OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS", "MKL_NUM_THREADS"):
    os.environ[key] = "1"
sys.path.insert(0, str(REPO))
from slam_reliability.contracts.environment import assert_v10_environment


def worker(payload):
    record, config = payload
    import os
    import sys
    import time
    for key in ("OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS", "MKL_NUM_THREADS"):
        os.environ[key] = "1"
    sys.path.insert(0, str(REPO))
    from slam_reliability.evaluation.calibration import defaults, frozen_adapters
    from slam_reliability.evaluation.matrix import sparse_matrix
    start = time.time()
    adapters = {**defaults(), **frozen_adapters(config)}
    raw = sparse_matrix([record], adapters, controls=True)
    path = TMP / (record["canonical_id"] + ".pkl")
    raw.to_pickle(path)
    return {
        "canonical_id": record["canonical_id"],
        "rows": len(raw),
        "path": str(path),
        "seconds": time.time() - start,
    }


if __name__ == "__main__":
    assert_v10_environment()
    import pandas as pd
    from experiments.v10_common import export
    from slam_reliability.contracts.dataset import read_split
    from slam_reliability.evaluation.artifacts import bundle, read_json
    from slam_reliability.evaluation.calibration import load_frozen
    from slam_reliability.evaluation.metrics import aggregate, gate, standard_pnp_gate

    if TMP.exists():
        shutil.rmtree(TMP)
    TMP.mkdir(parents=True)
    split, records = read_split(MANIFEST, "blind")
    _, freeze_hash = load_frozen(REPO / "results" / "v10_baselines", split)
    freeze_receipt = read_json(REPO / "results" / "v10_baselines" / "freeze" / "BASELINE_FREEZE_RECEIPT.json")
    config = freeze_receipt["config"]
    start = time.time()
    receipts = []
    with concurrent.futures.ProcessPoolExecutor(max_workers=3) as executor:
        futures = {executor.submit(worker, (record, config)): record["canonical_id"] for record in records}
        for future in concurrent.futures.as_completed(futures):
            row = future.result()
            receipts.append(row)
            print(json.dumps(row), flush=True)
    raw = pd.concat([pd.read_pickle(row["path"])
                     for row in sorted(receipts, key=lambda item: item["canonical_id"])], ignore_index=True)
    tables = aggregate(raw)
    internal_gate = gate(tables[1], raw, independent_blind=True)
    primary = freeze_receipt["primary_tier1"]["method"]
    tier1_gate = standard_pnp_gate(tables[1], raw, primary, independent_blind=True)
    folder = REPO / "results" / "v10_baselines" / "sparse_blind"
    if folder.exists():
        shutil.rmtree(folder)
    with bundle(folder) as stage:
        export(stage, raw, "sparse", tables,
               role="blind", split_sha256=split, freeze_sha256=freeze_hash,
               records=sorted(record["canonical_id"] for record in records),
               methods=sorted(raw.method.unique()), gate=internal_gate,
               standard_pnp_gate=tier1_gate, primary_tier1=freeze_receipt["primary_tier1"],
               blind_test=True, parallel_workers=3,
               worker_receipts=sorted(receipts, key=lambda item: item["canonical_id"]))
    execution = {
        "schema": "slam-abc-v10-blind-sparse-execution-2",
        "split_sha256": split,
        "freeze_sha256": freeze_hash,
        "primary_tier1": freeze_receipt["primary_tier1"],
        "records": sorted(receipts, key=lambda item: item["canonical_id"]),
        "raw_rows": len(raw),
        "methods": sorted(raw.method.unique()),
        "internal_gate": internal_gate,
        "standard_pnp_gate": tier1_gate,
        "elapsed_seconds": time.time() - start,
    }
    data_dir = REPO / "results" / "v10_baselines" / "data"
    data_dir.mkdir(parents=True, exist_ok=True)
    (data_dir / "BLIND_SPARSE_EXECUTION_RECEIPT.json").write_text(
        json.dumps(execution, indent=2) + "\n", encoding="utf-8", newline="\n")
    print(json.dumps({
        "split_sha256": split,
        "records": len(records),
        "methods": len(raw.method.unique()),
        "raw_rows": len(raw),
        "primary_tier1": primary,
        "internal_gate_pass": internal_gate["local_ba_accuracy_go"],
        "standard_pnp_gate_pass": tier1_gate["passed"],
        "elapsed_seconds": time.time() - start,
        "folder": str(folder),
    }, indent=2))
