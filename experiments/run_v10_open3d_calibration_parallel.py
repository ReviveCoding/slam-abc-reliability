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
TMP = Path.home() / "Project11_External_Staging" / "SLAM_ABC_v10" / "open3d_calibration_parts"
for key in ("OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS", "MKL_NUM_THREADS"):
    os.environ[key] = "1"
sys.path.insert(0, str(REPO))
from slam_reliability.contracts.environment import assert_v10_environment


def worker(record):
    import os
    import sys
    import time
    from pathlib import Path
    for key in ("OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS", "MKL_NUM_THREADS"):
        os.environ[key] = "1"
    sys.path.insert(0, str(REPO))
    from slam_reliability.evaluation.dense import direct_matrix
    from slam_reliability.evaluation.open3d_calibration import grid
    start = time.time()
    raw = direct_matrix([record], adapters=grid(), runtime_repeats=1)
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
    from slam_reliability.contracts.dataset import read_split
    from slam_reliability.evaluation.artifacts import bundle, manifest, write_json
    from slam_reliability.evaluation.metrics import aggregate
    from slam_reliability.evaluation.open3d_calibration import grid, registry, score

    if TMP.exists():
        shutil.rmtree(TMP)
    TMP.mkdir(parents=True)
    split, records = read_split(MANIFEST, "calibration")
    start = time.time()
    receipts = []
    with concurrent.futures.ProcessPoolExecutor(max_workers=2) as executor:
        futures = {executor.submit(worker, record): record["canonical_id"] for record in records}
        for future in concurrent.futures.as_completed(futures):
            row = future.result()
            receipts.append(row)
            print(json.dumps(row), flush=True)
    raw = pd.concat(
        [pd.read_pickle(row["path"]) for row in sorted(receipts, key=lambda item: item["canonical_id"])],
        ignore_index=True,
    )
    candidates = grid()
    _, record, _ = aggregate(raw)
    folder = REPO / "results" / "v10_baselines" / "open3d_calibration"
    if folder.exists():
        shutil.rmtree(folder)
    with bundle(folder) as stage:
        raw.to_csv(stage / "pair_rows.csv", index=False, lineterminator="\n")
        score(record, candidates).to_csv(
            stage / "CALIBRATION_RESULTS.csv", index=False, lineterminator="\n"
        )
        write_json(stage / "BASELINE_REGISTRY.json", registry())
        write_json(
            stage / "calibration.json",
            manifest(
                stage,
                split_sha256=split,
                role="calibration",
                records=sorted(record["canonical_id"] for record in records),
                runtime_repeats=1,
                candidates=len(candidates),
                parallel_workers=2,
                worker_receipts=sorted(receipts, key=lambda item: item["canonical_id"]),
            ),
        )
    receipt = {
        "schema": "slam-abc-v10-open3d-calibration-execution-1",
        "split_sha256": split,
        "records": sorted(receipts, key=lambda item: item["canonical_id"]),
        "grid_candidates": len(candidates),
        "raw_rows": len(raw),
        "elapsed_seconds": time.time() - start,
    }
    data = REPO / "results" / "v10_baselines" / "data"
    data.mkdir(parents=True, exist_ok=True)
    (data / "OPEN3D_CALIBRATION_EXECUTION_RECEIPT.json").write_text(
        json.dumps(receipt, indent=2) + "\n", encoding="utf-8", newline="\n"
    )
    print(json.dumps({**receipt, "folder": str(folder)}, indent=2))
