"""CLI operations shared by the v10 experiment entry points."""
import argparse
import os
from pathlib import Path

import pandas as pd

from slam_reliability.baselines.open3d import Open3DAdapter
from slam_reliability.contracts.dataset import read_split, seal
from slam_reliability.contracts.environment import assert_v10_environment
from slam_reliability.contracts.pose import CONVENTION
from slam_reliability.evaluation.artifacts import (OUTPUT, bundle, manifest, peak_rss_bytes, read_json,
                                                  read_receipt, staging, write_json)
from slam_reliability.evaluation.audit import audit_matrix
from slam_reliability.evaluation.calibration import (audit_calibration, calibrate, freeze, load_frozen,
                                                     preblind_receipt, registry)
from slam_reliability.evaluation.dense import direct_matrix
from slam_reliability.evaluation.matrix import CONTROLS, REPEATS, defaults, sparse_matrix
from slam_reliability.evaluation.metrics import aggregate, gate
from slam_reliability.evaluation.open3d_calibration import (
    audit_calibration as audit_open3d_calibration,
    freeze as freeze_open3d,
    load_frozen as load_open3d_frozen,
)
from slam_reliability.evaluation.recordings import checked_frames, inspect_record
from slam_reliability.evaluation.smoke import CASES, run_smoke


def parser():
    p = argparse.ArgumentParser()
    p.add_argument("--manifest", type=Path, default=OUTPUT / "split" / "manifest.json")
    return p


def export(stage, raw, family, tables=None, **fields):
    pair, record, summary = aggregate(raw) if tables is None else tables
    for name, frame in (("pair_rows", raw), ("physical_pairs", pair), ("record_metrics", record),
                        ("summary", summary)):
        frame.to_csv(stage / (name + ".csv"), index=False, lineterminator="\n")
    write_json(stage / "completion.json", manifest(stage, family=family, convention=CONVENTION,
               process_peak_rss_bytes=peak_rss_bytes(), **fields))


def calibration_main():
    p = parser()
    p.add_argument("--seal-spec", type=Path, help="inspect local archives and seal the listed source roles")
    args = p.parse_args()
    if args.seal_spec:
        specs = read_json(args.seal_spec)
        records = [inspect_record(r) for r in specs]
        receipt = seal(records)
        with bundle(OUTPUT / "split") as stage:
            write_json(stage / "manifest.json", receipt)
        print("Sealed", len(records), "recordings", receipt["sha256"])
        return
    split, rows = read_split(args.manifest, "calibration")
    calibrate(OUTPUT / "calibration", split, rows)
    print("Calibrated Tier 1 on", len(rows), "records")


def freeze_main():
    args = parser().parse_args()
    split, rows = read_split(args.manifest, "calibration")
    freeze(OUTPUT / "calibration", OUTPUT / "freeze", split, rows)
    print("Published split-bound baseline freeze")


def open3d_freeze_main():
    args = parser().parse_args()
    split, rows = read_split(args.manifest, "calibration")
    freeze_open3d(OUTPUT / "open3d_calibration", OUTPUT / "open3d_freeze", split, rows)
    print("Published split-bound Open3D freeze")


def matrix_main(dense=False):
    p = parser()
    p.add_argument("--role", choices=["development", "blind"], default="blind")
    if dense:
        p.add_argument("--pnp-assisted", action="store_true", help="also report secondary PnP initialization")
    args = p.parse_args()
    split, records = read_split(args.manifest, args.role)
    sparse_freeze_hash = None
    direct_freeze_hash = None
    if dense:
        adapters = {
            f"open3d_{term}_identity": Open3DAdapter(term, "identity")
            for term in ("color", "hybrid")
        }
        if args.pnp_assisted:
            adapters.update({
                f"open3d_{term}_pnp": Open3DAdapter(term, "pnp")
                for term in ("color", "hybrid")
            })
        if args.role == "blind" or (OUTPUT / "open3d_freeze").is_dir():
            frozen_direct, direct_freeze_hash, _ = load_open3d_frozen(OUTPUT, split)
            adapters.update(frozen_direct)
        if args.pnp_assisted:
            _, sparse_freeze_hash = load_frozen(OUTPUT, split)
        raw = direct_matrix(records, args.pnp_assisted, adapters=adapters)
        family = "open3d"
    else:
        adapters = defaults()
        if args.role == "blind" or (OUTPUT / "freeze").is_dir():
            frozen, sparse_freeze_hash = load_frozen(OUTPUT, split)
            adapters.update(frozen)
        raw = sparse_matrix(records, adapters)
        family = "sparse"
    with bundle(OUTPUT / (family + "_" + args.role)) as stage:
        tables = aggregate(raw)
        decisions = {} if dense else gate(tables[1], raw, independent_blind=args.role == "blind")
        export(stage, raw, family, tables, role=args.role, split_sha256=split,
               freeze_sha256=sparse_freeze_hash, direct_freeze_sha256=direct_freeze_hash,
               records=sorted(r["canonical_id"] for r in records), methods=sorted(raw.method.unique()),
               gate=decisions, blind_test=args.role == "blind")
    print(f"Published {family} {args.role} matrix with {len(raw)} rows")

def check_smoke(raw):
    if set(raw["case"]) != set(CASES):
        raise ValueError("missing smoke scenario")
    failures = raw["case"].isin(("insufficient", "invalid_depth"))
    if not (raw.pose_valid == ~failures).all() or not (raw.loc[~failures, "pose_loss"] < .002).all():
        raise ValueError("synthetic geometry regression")
    if not (raw.loc[raw["case"] == "exact", "pose_loss"] < 1e-10).all():
        raise ValueError("exact pose regression")


def smoke_main():
    argparse.ArgumentParser(description="Run deterministic v10 synthetic sparse baselines").parse_args()
    folder = OUTPUT / "smoke"
    folder.mkdir(parents=True, exist_ok=True)
    raw = run_smoke()
    check_smoke(raw)
    with staging(folder) as stage:
        write_json(stage / "BASELINE_REGISTRY.json", registry())
        export(stage, raw, "synthetic", blind_test=False)
        audit_matrix(stage, defaults(), [(11, 101), (11, 211)])
        for path in sorted(stage.iterdir(), key=lambda p: p.name == "completion.json"):
            os.replace(path, folder / path.name)
    print(f"Synthetic smoke: {len(raw)} attempts, {raw.pose_valid.sum()} poses, {(~raw.pose_valid).sum()} retained failures")


def audit_main():
    p = parser()
    args = p.parse_args()
    raw = pd.read_csv(OUTPUT / "smoke" / "pair_rows.csv")
    check_smoke(raw)
    runs = {"smoke": audit_matrix(OUTPUT / "smoke", defaults(), [(11, 101), (11, 211)])}
    if (OUTPUT / "calibration").exists():
        audit_calibration(OUTPUT / "calibration")
    elif not args.manifest.exists():
        preblind_receipt(OUTPUT / "preblind")
    if (OUTPUT / "open3d_calibration").exists():
        audit_open3d_calibration(OUTPUT / "open3d_calibration")
    decisions = dict.fromkeys(("pairwise_accuracy_passed", "trajectory_accuracy_passed", "runtime_contract_passed",
                               "local_ba_accuracy_go", "realtime_deployment_go"), False)
    if (OUTPUT / "freeze").exists():
        split, _ = read_split(args.manifest, "calibration")
        load_frozen(OUTPUT, split)
    if (OUTPUT / "open3d_freeze").exists():
        split, _ = read_split(args.manifest, "calibration")
        load_open3d_frozen(OUTPUT, split)
    for family in ("sparse", "open3d"):
        for role in ("development", "blind"):
            folder = OUTPUT / (family + "_" + role)
            if not folder.exists():
                continue
            receipt = read_receipt(folder, "completion.json")
            split, rows = read_split(args.manifest, role)
            if receipt["split_sha256"] != split or receipt["records"] != sorted(r["canonical_id"] for r in rows):
                raise ValueError("matrix recording split mismatch")
            if receipt.get("freeze_sha256"):
                _, freeze_hash = load_frozen(OUTPUT, split)
                if receipt["freeze_sha256"] != freeze_hash:
                    raise ValueError("matrix freeze mismatch")
            elif family == "sparse" and role == "blind":
                raise ValueError("blind sparse matrix lacks a calibration-bound freeze")
            methods = set(receipt["methods"])
            if family == "sparse":
                expected = set(CONTROLS) | set(defaults())
                if receipt["freeze_sha256"]:
                    expected.update(m.replace("_default", "_frozen") for m in defaults())
            else:
                expected = {f"open3d_{term}_identity" for term in ("color", "hybrid")}
                if receipt.get("direct_freeze_sha256"):
                    _, direct_hash, _ = load_open3d_frozen(OUTPUT, split)
                    if receipt["direct_freeze_sha256"] != direct_hash:
                        raise ValueError("direct matrix Open3D freeze mismatch")
                    expected.update(f"open3d_{term}_frozen" for term in ("color", "hybrid"))
                if any(m.endswith("_pnp") for m in methods):
                    expected.update(f"open3d_{term}_pnp" for term in ("color", "hybrid"))
            physical = {(r["canonical_id"], i) for r in rows for i in range(1, len(checked_frames(r)[1]))}
            audit = audit_matrix(folder, expected, REPEATS, expected_physical=physical)
            if family == "sparse":
                raw = pd.read_csv(folder / "pair_rows.csv", float_precision="round_trip",
                                  low_memory=False)
                rec = pd.read_csv(folder / "record_metrics.csv", float_precision="round_trip",
                                  low_memory=False)
                if gate(rec, raw, independent_blind=role == "blind") != receipt["gate"]:
                    raise ValueError("gate readback differs")
                if role == "blind":
                    decisions = {k: receipt["gate"][k] for k in decisions}
            runs[folder.name] = audit
    write_json(OUTPUT / "audit.json", {
        "status": "pass",
        "audited": runs,
        "blind_gate": decisions,
        "blind_matrix_present": "sparse_blind" in runs,
        "environment": assert_v10_environment(),
    })
    print("v10 audit passed", runs)


def entry(main):
    try:
        assert_v10_environment()
        main()
    except (RuntimeError, ValueError, FileNotFoundError, FileExistsError, KeyError) as exc:
        raise SystemExit(f"v10 refused: {exc}") from exc
