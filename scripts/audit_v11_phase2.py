"""Reconcile published v11 canonical decisions directly against the physical action rows."""
from __future__ import annotations

import argparse
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from experiments.run_v11_phase2 import RESULTS, assert_v10_environment, read_csv

import numpy as np
import pandas as pd

from slam_reliability.contracts.dataset import signed
from slam_reliability.contracts.pose import canonical
from slam_reliability.evaluation.artifacts import read_json, read_receipt, write_json
from slam_reliability.v11.ablation import ORDER
from slam_reliability.v11.online import DENIED, FEATURES, FAMILIES, KEY


def audit(root):
    bundles = {folder: read_receipt(root / folder, "receipt.json")["sha256"]
               for folder in ("candidates", "context", "taxonomy", "trust_region")}
    trust = root / "trust_region"
    contract = read_json(root / "context/feature_contract.json")
    if contract["online_feature_columns"] != list(FEATURES) or set(FEATURES).intersection(DENIED):
        raise ValueError("online feature manifest mismatch")
    actions = read_csv(root / "candidates/canonical.csv.gz")
    outputs = read_csv(trust / "held_out_predictions.csv.gz")
    labels = outputs.merge(actions[[*KEY, "action", "loss", "valid"]], validate="many_to_one",
                           on=[*KEY, "action"], suffixes=("", "_source"))
    labels = labels.join(actions[actions.action == "N"].set_index(KEY).loss.rename("N_loss"),
                         on=KEY, validate="many_to_one")
    if (len(labels) != len(outputs) or outputs.duplicated([*KEY, "evaluation"]).any()
            or not np.array_equal(labels.loss, labels.loss_source)
            or not np.array_equal(labels.failed, labels.valid == 0)
            or not np.array_equal(labels.severe, labels.loss > labels.N_loss + .001)
            or not set(outputs.action).issubset(contract["online_action_allowlist"])):
        raise ValueError("held-out prediction differs from its legal endpoint")
    expected_keys = actions[actions.action == "N"].set_index(KEY).index
    if set(outputs.evaluation) != {*FAMILIES, "fold_selected"}:
        raise ValueError("missing evaluation family")
    for _, group in outputs.groupby("evaluation"):
        if not group.set_index(KEY).index.sort_values().equals(expected_keys.sort_values()):
            raise ValueError("held-out prediction coverage differs from canonical coverage")
    training = read_csv(trust / "training_scores.csv")
    names = set(actions.sequence)
    folds = read_json(trust / "folds.json")["folds"]
    if len(folds) != len(names) or {f["held_out"] for f in folds} != names:
        raise ValueError("held-out fold coverage mismatch")
    for f in folds:
        held = f["held_out"]
        if set(f["training_records"]) != names - {held} or len(f["training_records"]) != len(names) - 1:
            raise ValueError("fold contamination")
        g = training[training.held_out == held].sort_values(list(ORDER), kind="stable")
        winner = g.iloc[0]
        if (winner.family != f["selected_rule"] or f["thresholds"] !=
                g.drop_duplicates("family").set_index("family").profile.to_dict()):
            raise ValueError("lexicographic training score readback mismatch")
        held_out = outputs[(outputs.sequence == held) & (outputs.evaluation == "fold_selected")]
        if not (held_out.family.eq(winner.family) & held_out.profile.eq(winner.profile)).all():
            raise ValueError("held-out rule differs from training winner")
    counts = labels.groupby(["sequence", "evaluation"]).agg(
        pairs=("pair", "size"), severe_pairs=("severe", "sum"), failures=("failed", "sum"),
        mean_pair_loss=("loss", "mean"), runtime_s=("runtime_s", "mean"))
    recorded = read_csv(trust / "held_out_records.csv").set_index(["sequence", "evaluation"])
    pd.testing.assert_frame_equal(counts.sort_index(), recorded[counts.columns].sort_index(),
                                  check_dtype=False, rtol=1e-12, atol=1e-14)
    return signed(dict(scope="canonical development artifact audit", decision="Go", bundles=bundles,
                       physical_pairs=len(expected_keys), verified_decisions=len(labels), folds=len(folds)))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=RESULTS)
    parser.add_argument("--save", action="store_true")
    args = parser.parse_args()
    assert_v10_environment()
    receipt = audit(args.root)
    if args.save:
        path = args.root / "trust_region/AUDIT.json"
        if path.exists() and read_json(path) != receipt:
            raise ValueError("existing audit receipt differs")
        if not path.exists():
            write_json(path, receipt)
    print(canonical(receipt))
