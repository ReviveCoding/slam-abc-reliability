"""Attribute development shortfalls on frozen predictions. Diagnostics cannot promote a selector."""
import argparse
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from slam_reliability.v11.head_environment import configure

configure()
from experiments.run_v11_phase2 import RESULTS, csv, read_csv
import numpy as np
import pandas as pd

from slam_reliability.dataset_v9 import sha256_file
from slam_reliability.evaluation.artifacts import staging, manifest, read_receipt, write_json
from slam_reliability.v11.candidates import ONLINE
from slam_reliability.v11.head_data import environment
from slam_reliability.v11.phase2_reports import table, write


def informative_choices(values):
    """Remove forced choices and numerical ties only for the descriptive ranking diagnostic."""
    usable=values[(values.component=="combined") & values.eligible & values.window].copy()
    models=["ridge","hgb","motion_bin","full_rate"]
    usable=usable.dropna(subset=["target",*models])
    usable["order"]=usable.action.map({a:i for i,a in enumerate(("M",*(a for a in ONLINE if a!="M")))})
    usable.sort_values(["sequence","pair","order"],inplace=True)
    rows=[]
    for (design,h),block in usable.groupby(["design","horizon"]):
        keys=["sequence","pair"]
        by_start=block.groupby(keys).target
        best=by_start.transform("max")
        varied=(best-by_start.transform("min"))>1e-12
        opportunities=block[varied].assign(best=best[varied])
        for model in models:
            win=opportunities.loc[opportunities.groupby(keys)[model].idxmax()]
            rows.append(dict(design=design,horizon=h,model=model,covered_starts=by_start.ngroups,
                             informative_starts=len(win),top_correct=int(win.target.eq(win.best).sum()),
                             top_accuracy=win.target.eq(win.best).mean(),realized_value=win.target.mean(),
                             best_eligible_value=win.best.mean()))
    return pd.DataFrame(rows)


def diagnose(root):
    environment()
    sources={k:read_receipt(root/k,"receipt.json")["sha256"] for k in ("risk","value","selector")}
    risk=read_csv(root/"risk/predictions.csv.gz")
    value=read_csv(root/"value/predictions.csv.gz")
    decision=read_csv(root/"selector/decisions.csv.gz")
    context=read_receipt(RESULTS/"context","receipt.json")
    key=["design","sequence","pair"]
    selected=decision[decision.policy=="constrained"].set_index(key,verify_integrity=True).sort_index()
    risk=risk[risk.model=="logistic"]
    allowed=risk.pivot(index=key,columns="action",values="safe").loc[:,ONLINE].sort_index()
    allowed["M"]=True
    point=value[(value.component=="combined")&value.horizon.isin([5,10])]
    wide=point.pivot(index=key,columns=["horizon","action"],values=["lower","ridge"])
    def best_without_cost(column):
        scores=((wide[column,5]+wide[column,10])/2).loc[:,ONLINE].where(allowed)
        scores["M"]=0.
        return scores.idxmax(axis=1).where(scores.max(axis=1)>0,"M")
    raw_lcb=best_without_cost("lower")
    raw_point=best_without_cost("ridge")
    geometry=read_csv(RESULTS/"candidates/canonical.csv.gz")
    loss=geometry[geometry.action.isin(ONLINE)].pivot(index=["sequence","pair"],columns="action",values="loss")
    loss=loss.reindex(selected.index.droplevel("design"))
    loss.index=selected.index
    def chosen(actions):
        return loss.to_numpy()[np.arange(len(loss)),loss.columns.get_indexer(actions)]
    measurements=pd.DataFrame(index=selected.index)
    measurements["covered"]=selected.covered
    measurements["candidate_regret_sel"]=selected.loss-loss.min(axis=1)
    measurements["admission_regret"]=loss.where(allowed).min(axis=1)-loss.min(axis=1)
    measurements["ranking_regret"]=selected.loss-loss.where(allowed).min(axis=1)
    measurements["correction_admitted"]=allowed.loc[:,["P25","P50","P75","P100","H","F"]].any(axis=1)
    measurements["point_to_lower_changed"]=raw_point!=raw_lcb
    measurements["cost_changed"]=raw_lcb!=selected.raw_action
    measurements["smoothing_changed"]=selected.raw_action!=selected.action
    measurements["selected_F"]=selected.action=="F"
    measurements["fallback_M"]=selected.action=="M"
    measurements["uncosted_raw_loss"]=chosen(raw_lcb)
    measurements["point_raw_loss"]=chosen(raw_point)
    measurements["selected_loss"]=selected.loss
    measurements["unsafe_dispatched"]=selected.severe.eq(1)|selected.valid.eq(0)
    measurements["admitted_severe"]=risk.assign(accepted=risk.safe & risk.severe.eq(1)).groupby(key).accepted.any()
    measurements=measurements[measurements.covered].drop(columns="covered")
    if not np.allclose(measurements.candidate_regret_sel,
                       measurements.admission_regret+measurements.ranking_regret,atol=1e-14,rtol=1e-12):
        raise ValueError("pair-regret decomposition failed")
    record=measurements.groupby(["design","sequence"]).mean()
    aggregate=record.groupby(level="design").mean()
    counts=measurements.groupby(level="design")[["point_to_lower_changed","cost_changed","smoothing_changed",
                                               "fallback_M","correction_admitted","admitted_severe"]].sum()
    informative=informative_choices(value)
    with staging(root) as stage:
        csv(stage/"by_record.csv",record.reset_index())
        csv(stage/"record_equal.csv",aggregate.reset_index())
        csv(stage/"counts.csv",counts.reset_index())
        csv(stage/"informative_choices.csv",informative)
        write(stage/"ANALYSIS.md","# Attribution of the frozen development decisions",
              "The legal pair minimum measures remaining choice within the existing eight actions. "
              "The admitted minimum additionally enforces the held-out risk/applicability mask and offers fallback M. "
              "Both minima use offline labels. The gap from the legal to admitted minimum measures opportunity removed by gating. "
              "The gap from the admitted minimum to the chosen action measures remaining ranking regret.",
              table(["Design","Gate regret","Ranking regret","Pairs with correction allowed","M chosen","LCB changes","Cost changes","Smoothing changes"],
                    [(d,f"{r.admission_regret:.8g}",f"{r.ranking_regret:.8g}",int(counts.loc[d,"correction_admitted"]),
                      int(counts.loc[d,"fallback_M"]),int(counts.loc[d,"point_to_lower_changed"]),int(counts.loc[d,"cost_changed"]),
                      int(counts.loc[d,"smoothing_changed"])) for d,r in aggregate.iterrows()]),
              "LCB changes compare the safe-set point winner with the residual-adjusted winner. Cost changes compare "
              "the latter with the recorded pre-smoothing decision. These sensitivity counts use the frozen predictions. "
              "All regret means give each recording equal weight. Failures remain at 1.0.",
              "The informative-choice table conditions on starts with at least two scored eligible choices whose "
              "first-action combined values differ by more than 1e-12. It shows how often each value head selects "
              "the best eligible action when the ranking can change the outcome. The promotion denominators include every scored start.")
        write_json(stage/"receipt.json",manifest(stage,schema="slam-abc-v11-attribution-1",upstream=sources,
                   context_sha256=context["sha256"],evidence_role="development_only",eligible_for_promotion=False))
        dest = root/"diagnostics"
        if dest.exists():
            if ({f.name:sha256_file(f) for f in stage.iterdir()} != {f.name:sha256_file(f) for f in dest.iterdir()}):
                raise ValueError("existing attribution results differ")
        else:
            stage.rename(dest)


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root",type=Path,default=RESULTS)
    diagnose(parser.parse_args().root)
