"""Train and evaluate the preregistered v11 heads on the sealed canonical development bundle."""
from __future__ import annotations

import argparse
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from slam_reliability.v11.head_environment import configure

configure()
from experiments.run_v11_phase2 import RESULTS, csv

import numpy as np
import pandas as pd

from slam_reliability.dataset_v9 import sha256_file
from slam_reliability.evaluation.artifacts import manifest, staging, write_json
from slam_reliability.v11.dispatch import dispatch_fold, evaluation, promotion
from slam_reliability.v11.head_contracts import CONTRACTS, STATUSES, check_table, decisions_document
from slam_reliability.v11.head_data import HORIZONS, INPUTS, PINS, SEED, first_step_labels, folds, load
from slam_reliability.v11.phase2_reports import write, table
from slam_reliability.v11.risk_heads import Preprocessor, risk_fold, risk_metrics
from slam_reliability.v11.value_heads import value_fold, value_metrics


def tables(path, **frames):
    for name, frame in frames.items():
        suffix = ".csv.gz" if len(frame) >= 5000 else ".csv"
        csv(path / (name+suffix), frame)


def reports(stage, risk, value, records, checks):
    pooled = risk.query("dimension == 'overall' and target == 'severe'")
    worst = risk.query("dimension in ('sequence','motion') and model == 'logistic' and target == 'severe'")
    extrema = worst.loc[worst.groupby(["design","dimension"]).brier.idxmax()]
    write(stage/"risk/ANALYSIS.md", "# Immediate risk on held-out recordings",
          "Rates pool scored action opportunities. An unsafe admission has either severe harm or an invalid pose. "
          "Recall measures rejection by the calibrated budget plus applicability. Calibration is for the "
          "probability itself. The tail event uses the action's fit-record 90th percentile of signed delta.",
          table(["Validation","Head","Severe Brier","ECE","Recall","Unsafe / safe"],
                [(r.design, r.model, f"{r.brier:.6g}", f"{r.ece:.6g}", f"{r.recall:.2%}",
                  f"{r.false_safe}/{r.safe}") for r in pooled.itertuples()]),
          "Largest severe Brier scores for the primary logistic head",
          table(["Validation","Stratum","Group","Brier"], [(r.design,r.dimension,r.group,f"{r.brier:.6g}") for r in extrema.itertuples()]),
          "The prediction table includes all scheduled rows. Blank labels mark uncovered references. "
          "Metrics include invalidity and upper-tail probabilities by action, record and motion group. "
          "Budget curves retain accepted and missed-event counts. Correlated frames limit the interpretation of the Wilson bounds.")
    vals = value.query("dimension == 'all' and component == 'combined' and horizon in (5,10)")
    worstv = value.query("model == 'ridge' and component == 'combined' and dimension in ('sequence','motion')")
    worstv = worstv.loc[worstv.groupby(["design","dimension","horizon"]).mae.idxmax()]
    write(stage/"value/ANALYSIS.md", "# Value of one action followed by M",
          "Metrics use eligible actions plus fallback M on covered windows. Component contrasts need two valid paths. "
          "Combined loss keeps the 1.0 failure penalty. Rank correlation pools action-window predictions. "
          "Top accuracy credits ties at the highest observed eligible value. Model selection for each window precedes label readback.",
          table(["Validation","H","Head","MAE","Rank ρ","Top accuracy","Dispatched loss","Gain over motion","Gain over Full-use"],
                [(r.design,r.horizon,r.model,f"{r.mae:.6g}",f"{r.rank_correlation:.3g}",f"{r.top_accuracy:.2%}",
                  f"{r.realized_endpoint:.7g}",f"{r.endpoint_reduction_vs_motion_bin:.3g}",f"{r.endpoint_reduction_vs_full_rate:.3g}") for r in vals.itertuples()]),
          "Largest combined ridge MAE within each grouping",
          table(["Validation","H","Stratum","Group","MAE"],[(r.design,r.horizon,r.dimension,r.group,f"{r.mae:.5g}") for r in worstv.itertuples()]),
          "Each prediction keeps its action, target, eligibility and endpoint. Baselines use current motion or the previous eight "
          "frozen Balanced decisions. The realized rolling policy is scored independently in the selector bundle.")
    write(stage/"selector/ANALYSIS.md", "# Canonical constrained dispatch",
          "All ten recordings supply development evidence. Each validation design assigns every scheduled step exactly once. "
          "The selector ranks admitted actions by the two horizon lower estimates after measured cost, offers M at zero and "
          "then applies hysteresis. Nine uncovered steps carry causal state but have no pair objective.",
          table(["Validation","Negative records","Failures","Severe","Largest positive share","H5 retained","H10 retained"],
                [(d,v["negative_records"],v["failures"],v["severe"],str(v["max_positive_share"]),
                  f"{v['horizons']['5']['fraction']:.2%}",f"{v['horizons']['10']['fraction']:.2%}") for d,v in checks.items()]),
          "Every policy has per-record pair and composed-window results. Pair-greedy uses the four frozen actions. Pair oracle "
          "uses all eight legal actions. The horizon oracles provide window-specific diagnostic paths. "
          "Geometry costs are host measurements. Baseline geometry runs before the learned dispatch. Uninstrumented "
          "feature extraction, model inference and the separate historical Full-use comparator's mode-history generation "
          "are excluded from its timing subtotal. A production speed claim requires the downstream gate.")


def run(output):
    data = load(RESULTS)
    labels = {h:first_step_labels(data,h) for h in HORIZONS}
    risk, value, decisions, thresholds, fits, grids, costs, partitions = [], [], [], [], [], [], [], []
    for design, held, roles, masks in folds(data.meta):
        tag = dict(design=design, held=held)
        print(f"Evaluating {design} {held}", flush=True)
        train = masks["fit"] & data.meta.covered
        pre = Preprocessor().fit(data.x[train], data.meta.sequence[train].to_numpy())
        x = pre.transform(data.x)
        safe, upper, raw, rules = risk_fold(data, x, masks, tag)
        risk.append(raw)
        thresholds.extend(rules)
        heads, raw_value, fit = value_fold(data, labels, x, safe, masks, tag)
        value.append(raw_value)
        fits.extend(fit)
        dispatch, grid, cost = dispatch_fold(data, safe, upper, heads, masks, tag)
        decisions.append(dispatch)
        grids.extend(grid)
        costs.extend(cost)
        partitions.append(dict(**tag, **roles, seed=SEED, median=pre.median.tolist(),
                               center=pre.center.tolist(), scale=pre.scale.tolist()))
    risk, value, decisions = (pd.concat(items,ignore_index=True) for items in (risk,value,decisions))
    for name, raw in (("risk",risk),("value",value),("selector",decisions)):
        check_table(name,raw,data.meta)
    rm, rb, curves = risk_metrics(risk)
    vm, vb, vd = value_metrics(value)
    records, windows = evaluation(data, decisions)
    checks = promotion(records, windows, sorted(set(data.meta.sequence)))
    docs = decisions_document(checks)
    output.mkdir(parents=True, exist_ok=True)
    with staging(output) as stage:
        for name in ("risk","value","selector","promotion"):
            (stage/name).mkdir()
        tables(stage/"risk", predictions=risk, metrics=rm, calibration=rb, budget_curves=curves, thresholds=pd.DataFrame(thresholds))
        tables(stage/"value", predictions=value, metrics=vm, calibration=vb, dispatched=vd,
               baselines=vm[vm.model.isin(["motion_bin","full_rate"])], fits=pd.DataFrame(fits))
        summaries = records.groupby(["design","policy"]).agg(records=("sequence","size"), pairs=("pairs","sum"),
            severe=("severe_pairs","sum"), failures=("failures","sum"), mean_gain=("gain_vs_M","mean"),
            median_gain=("gain_vs_M","median"), worst_gain=("gain_vs_M","min"), mean_loss=("mean_pair_loss","mean"),
            h3=("h3_loss","mean"), h5=("h5_loss","mean"), h10=("h10_loss","mean"), runtime_s=("runtime_s","mean")).reset_index()
        regimes = []
        covered = decisions[decisions.covered]
        for field in ("motion","scene","range_metadata","support"):
            g = covered.groupby(["design","policy",field]).agg(pairs=("loss","size"),mean_loss=("loss","mean"),
                severe=("severe","sum"), valid=("valid","sum"), measured_geometry_s=("measured_geometry_s","mean"))
            regimes.append(g.rename_axis(["design","policy","group"]).reset_index().assign(dimension=field))
        wh = windows.groupby(["design","policy","motion","horizon"]).agg(scheduled=("covered","size"),
            scored=("loss","count"), failures=("failed","sum"), mean_endpoint=("loss","mean")).reset_index()
        oracles = data.objectives.groupby(["sequence","constraint","horizon"]).oracle_loss.agg(["size","count","mean"]).reset_index()
        tables(stage/"selector", decisions=decisions, records=records, summary=summaries, regimes=pd.concat(regimes),
               windows=windows, horizon_by_motion=wh, horizon_oracles=oracles, training_grid=pd.DataFrame(grids),
               costs=pd.DataFrame(costs))
        write_json(stage/"selector/folds.json",dict(inputs=list(INPUTS),folds=partitions))
        write_json(stage/"selector/schemas.json",dict(version=1,statuses=STATUSES,
                   base_key=["design","sequence","pair"], tables={k:dict(key_extension=v[0],
                   allowed_levels=v[1],required=v[2]) for k,v in CONTRACTS.items()}))
        write_json(stage/"selector/promotion_checks.json",checks)
        for name, receipt in docs.items():
            write_json(stage/"promotion"/(name+"_GO_NO_GO.json"),receipt)
        reports(stage,rm,vm,records,checks)
        for name in ("risk","value","selector","promotion"):
            write_json(stage/name/"receipt.json", manifest(stage/name, schema=f"slam-abc-v11-{name}-1",
                status="evaluated", evidence_role="development_only", seed=SEED, workers=1, upstream=PINS,
                protocol_sha256=sha256_file(ROOT/"docs/V11_HEAD_PROTOCOL.md")))
        # Reproduction can target a fresh directory or verify existing bundles byte-for-byte.
        for folder in sorted(stage.iterdir()):
            dest = output/folder.name
            if dest.exists():
                if ({f.name:sha256_file(f) for f in folder.iterdir()} != {f.name:sha256_file(f) for f in dest.iterdir()}):
                    raise ValueError(f"existing output differs: {dest}")
        for folder in sorted(stage.iterdir()):
            if not (output/folder.name).exists():
                folder.rename(output/folder.name)
    print("Canonical development decision:", docs["DEVELOPMENT"]["decision"], flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output",type=Path,default=RESULTS)
    run(parser.parse_args().output)
