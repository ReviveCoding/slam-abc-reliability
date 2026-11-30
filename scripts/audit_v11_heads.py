"""Independent physical readback of development predictions and frozen release evidence."""
from __future__ import annotations

import argparse
import hashlib
from pathlib import Path
import subprocess
import sys
import zipfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from slam_reliability.v11.head_environment import configure

configure()
from experiments.run_v11_phase2 import RESULTS, read_csv

import numpy as np
import pandas as pd

from slam_reliability.contracts.dataset import signed
from slam_reliability.dataset_v9 import sha256_file
from slam_reliability.evaluation.artifacts import read_json, read_receipt, write_json
from slam_reliability.v11.candidates import ONLINE
from slam_reliability.v11.evidence import decode
from slam_reliability.v11.head_contracts import DESIGNS, check_table
from slam_reliability.v11.head_data import HORIZONS, INPUTS, PINS, SEED, environment
from slam_reliability.v11.oracles import endpoint_loss, pair_losses

KEY = ["sequence", "pair"]
TAG = "v0.10.0-alpha.1"
DOCS = {"CLAIM_LEDGER.md", "README.md", "KNOWN_LIMITATIONS.md"}


def need(verified, message):
    if not verified:
        raise ValueError(message)


def equal(actual, expected):
    np.testing.assert_allclose(actual, expected, rtol=2e-12, atol=1e-14, equal_nan=True)


def git(*args):
    return subprocess.check_output(["git", *args], cwd=ROOT)


def frozen():
    need(git("rev-parse", TAG+"^{}").decode().strip() == "7ddbc1d8b0fb96c6739591c1ffdd60dcb78168d5",
         "changed frozen release tag")
    # Three user-requested shared documents must retain their complete original bytes as a prefix.
    for path in DOCS:
        need((ROOT/path).read_bytes().startswith(git("show", TAG+":"+path)), f"old text changed in {path}")
    paths = git("ls-tree","-r","--name-only",TAG).decode().splitlines()
    changed=set(git("diff","--name-only",TAG,"--").decode().splitlines()).intersection(paths)
    need(changed<=DOCS, "a frozen tracked path changed")
    tags = git("show-ref","--tags").decode().splitlines()
    need("95904486f9352b74c57f17c14bd40c42ad414e08 refs/tags/v0.10.0-alpha.1" in tags and
         "4b68e62540f77e6422b222a75b2a2310cc43c4ef refs/tags/v0.9.0-alpha.2" in tags, "tag object changed")
    assets = ROOT/"release/assets"
    hashes = {}
    for manifest in sorted(assets.glob("*SHA256.txt")):
        for line in manifest.read_text().splitlines():
            digest, name = line.split()
            need(sha256_file(assets/name)==digest,"release asset changed")
            hashes[name] = digest
    archive = next(assets.glob("*Full_Results.zip"))
    need(hashes[archive.name]=="ba15b1d6ea5b591cec4ddd286d3c8526d7d30bf976ad7b582f7b347f2ffb248c",
         "v10 evidence archive changed")
    files = {}
    with zipfile.ZipFile(archive) as source:
        for item in source.infolist():
            if item.is_dir() or not item.filename.startswith("results/v10_baselines/"):
                continue
            with source.open(item) as stream:
                digest = hashlib.file_digest(stream,"sha256").hexdigest()
            need(sha256_file(ROOT/item.filename)==digest,"v10 archive mismatch "+item.filename)
            files[item.filename]=digest
    expected = {p.relative_to(ROOT).as_posix() for p in (ROOT/"results/v10_baselines").rglob("*") if p.is_file()}
    need(set(files)==expected,"v10 result/archive inventory differs")
    return dict(tag=TAG, tag_objects=tags, tracked_release_paths=len(paths), preserved_text_prefixes=sorted(DOCS),
                release_assets=hashes, v10_files=files)


def partitions(root, meta, risk, values, decisions):
    spec = read_json(root/"selector/folds.json")
    need(tuple(spec["inputs"])==INPUTS, "online feature contract changed")
    records=set(meta.sequence)
    seen=set()
    for f in spec["folds"]:
        design, held=f["design"],f["held"]
        need((design,held) not in seen and f["seed"]==SEED, "duplicate fold or seed mismatch")
        seen.add((design,held))
        field="sequence" if design=="LORO" else "motion"
        test=sorted(meta.loc[meta[field]==held,"sequence"].unique())
        available=sorted(records-set(test),key=lambda s: hashlib.sha256(f"{SEED}/{s}".encode()).digest())
        need([f[k] for k in ("test","calibration","tuning","fit")]==[test,available[:2],available[2:4],available[4:]],
             "split leakage or missing recording")
        for frame in (risk,values,decisions):
            need(set(frame.loc[(frame.design==design)&(frame.held==held),"sequence"])==set(test),"fold ID mismatch")
    need(seen=={("LORO",s) for s in records}|{("LORGO",s) for s in meta.motion},"missing outer fold")
    return spec["folds"]


def read_risk(root, risk, losses, validity):
    lookup = pd.MultiIndex.from_frame(risk[KEY+["action"]])
    label = losses.reindex(lookup).to_numpy()
    nloss = losses.xs("N",level="action").reindex(lookup.droplevel("action")).to_numpy()
    cov = risk.covered.to_numpy()
    equal(cov,np.isfinite(label))
    delta=label-nloss
    equal(risk.delta,delta)
    equal(risk.severe,np.where(cov,label>nloss+.001,np.nan))
    equal(risk.invalid,1-validity.reindex(lookup))
    equal(risk["tail"],np.where(cov,delta>risk.tail_cut,np.nan))
    thresholds=read_csv(root/"risk/thresholds.csv")
    ids=["design","held","model","action"]
    best=thresholds.sort_values(["unsafe_mass","missed_severe_fraction","coverage","budget"],
                                ascending=[True,True,False,True]).drop_duplicates(ids).set_index(ids).budget
    used=thresholds[thresholds.selected].set_index(ids,verify_integrity=True).budget
    equal(best.sort_index(),used.sort_index())
    equal(risk.budget,used.reindex(pd.MultiIndex.from_frame(risk[ids])))
    equal(risk.safe, risk.applicable & (risk[["upper_severe","upper_invalid"]].max(axis=1)<=risk.budget))
    metrics=read_csv(root/"risk/metrics.csv")
    calibration=read_csv(root/"risk/calibration.csv").set_index(
        ["design","model","dimension","group","target","bin"],verify_integrity=True)
    for m in metrics.itertuples():
        g=risk[(risk.design==m.design)&(risk.model==m.model)&risk.covered]
        if m.dimension!="overall":
            g=g[g[m.dimension]==m.group]
        y,p=g[m.target].to_numpy(),g["p_"+m.target].to_numpy()
        bins=np.digitize(p,[.01,.05,.1,.25,.5])
        for b in range(6):
            slot=calibration.loc[(m.design,m.model,m.dimension,m.group,m.target,b)]
            inside=bins==b
            equal([slot["count"],slot.events,slot.predicted_sum],[inside.sum(),y[inside].sum(),p[inside].sum()])
        equal([m.scored,m.positives,m.safe,m.missed,m.false_safe,m.brier,m.ece],
              [len(y),y.sum(),g.safe.sum(),y[g.safe].sum(),(g.safe & (g.severe.eq(1)|g.invalid.eq(1))).sum(),
               np.mean((p-y)**2),sum(abs((p[bins==b]-y[bins==b]).sum()) for b in set(bins))/len(g)])


def first_labels(values, poses, refs, meta):
    # Compose the shared M suffix once. The experiment composed each full candidate path step by step.
    key=["sequence","pair","horizon","component","action"]
    expected=[]
    for name,indices in meta.groupby("sequence").indices.items():
        for h in HORIZONS:
            length=len(indices)-h+1
            suffix=np.broadcast_to(np.eye(4),(length,4,4))
            ref=refs[indices[:length]].copy()
            for j in range(1,h):
                offset=indices[j:j+length]
                suffix=suffix @ poses[offset,1]
                ref=ref @ refs[offset]
            composed=poses[indices[:length]] @ suffix[:,None]
            for a,action in enumerate(ONLINE):
                pose=composed[:,a]
                covered=np.isfinite(ref[:,0,0])
                t=np.square(pose[:,:3,3]-ref[:,:3,3]).sum(axis=1)
                zero=pose.copy()
                zero[:,:3,3]=ref[:,:3,3]
                rot=endpoint_loss(zero,ref)*10
                for c,loss in (("combined",pair_losses(pose,ref)),("translation",t),("rotation",rot)):
                    expected.append(pd.DataFrame(dict(sequence=name,pair=np.arange(1,length+1),horizon=h,
                                      component=c,action=action,endpoint=np.where(covered,loss,np.nan))))
    e=pd.concat(expected).set_index(key,verify_integrity=True)
    ix=pd.MultiIndex.from_frame(values[key])
    actual=e.endpoint.reindex(ix)
    baseline=e.endpoint.xs("M",level="action").reindex(ix.droplevel("action"))
    equal(values.endpoint,actual)
    equal(values.target,baseline.to_numpy()-actual.to_numpy())
    equal(values.window,(e.endpoint.xs("combined",level="component")
          .reindex(ix.droplevel("component")).notna().to_numpy()))


def value_readback(root, values):
    metrics=read_csv(root/"value/metrics.csv")
    for (design,h,component), rows in values.groupby(["design","horizon","component"]):
        eligible=rows[rows.eligible & rows.window].copy()
        eligible["tie"]=eligible.action.map({a:i for i,a in enumerate(("M",*(a for a in ONLINE if a!="M")))})
        eligible.sort_values(["sequence","pair","tie"],inplace=True)
        eligible["best"]=eligible.groupby(KEY).target.transform("max")
        grid=metrics[(metrics.design==design)&(metrics.horizon==h)&(metrics.component==component)]
        for model, saved in grid.groupby("model"):
            candidates=eligible.dropna(subset=[model])
            winner=candidates.sort_values(model,ascending=False,kind="stable").drop_duplicates(KEY)
            for row in saved.itertuples():
                sub=candidates if row.dimension=="all" else candidates[candidates[row.dimension]==row.group]
                picked=winner if row.dimension=="all" else winner[winner[row.dimension]==row.group]
                sub=sub.dropna(subset=["target"])
                top=picked.dropna(subset=["target"])
                equal([row.scored,row.mae,row.dispatch_windows,row.dispatch_scored,row.realized_endpoint,
                       row.top_scored,row.top_accuracy],
                      [len(sub),(sub.target-sub[model]).abs().mean(),len(picked),picked.endpoint.count(),
                       picked.endpoint.mean(),len(top),top.target.eq(top.best).mean()])


def replay(root, decisions, values, risk, data_cost, groups):
    basekey=["design",*KEY]
    safe=risk[risk.model=="logistic"].pivot(index=basekey,columns="action",values="safe").loc[:,ONLINE]
    joined=values.join(safe.stack().rename("admitted"),on=[*basekey,"action"],validate="many_to_one")
    equal(joined.eligible,joined.admitted|joined.action.eq("M"))
    both=values[(values.component=="combined")&values.horizon.isin([5,10])]
    means=both.pivot(index=basekey,columns=["horizon","action"],values="lower")
    lower=(means[5]+means[10]).loc[:,ONLINE]
    decision=decisions[decisions.policy=="constrained"].set_index(basekey,verify_integrity=True).sort_index()
    costs=read_csv(root/"selector/costs.csv").pivot(index=["design","held"],columns="action",values="fit_extra_s")
    grid=read_csv(root/"selector/training_grid.csv")
    winner=grid.sort_values(["severe","failures","mean_loss","conversion"]).drop_duplicates(["design","held"])
    conversion=winner.set_index(["design","held"]).conversion.to_dict()
    for f in groups:
        tag=(f["design"],f["held"])
        expected=data_cost.loc[data_cost.index.get_level_values("sequence").isin(f["fit"])].groupby("sequence").mean().mean()
        equal(costs.loc[tag,list(ONLINE)],expected.loc[list(ONLINE)])
    for (design,seq),g in decision.groupby(level=["design","sequence"]):
        tag=(design,g.held.iloc[0])
        inc=costs.loc[tag,list(ONLINE)].to_numpy()
        inc-=inc[1]
        score=lower.loc[g.index].to_numpy()-conversion[tag]*inc
        score=np.where(safe.loc[g.index].to_numpy() & np.isfinite(score),score,-np.inf)
        score[:,1]=0.
        previous=1
        for i,(row,s) in enumerate(zip(g.itertuples(),score,strict=True)):
            best=1 if s.max()<=0 else int(s.argmax())
            need(row.raw_action==ONLINE[best],"raw action replay mismatch")
            final=previous if s[previous]>0 and s[previous]>=s[best]-.000001 else best
            need(row.action==ONLINE[final],"constrained action replay mismatch")
            equal([row.score,row.fit_relative_s,row.conversion],[s[final],inc[final],conversion[tag]])
            previous=final


def trajectories(root, decisions, meta, refs, poses, losses, validity):
    oracle=read_csv(RESULTS/"context/objective_windows.csv.gz")
    oracle=oracle[oracle.constraint=="no_severe_pair_vs_N"].set_index(["sequence","horizon","start_pair"])
    records=read_csv(root/"selector/records.csv").set_index(["design","sequence","policy"],verify_integrity=True)
    windows=read_csv(root/"selector/windows.csv.gz").set_index(["design","sequence","policy","horizon","start_pair"],verify_integrity=True).sort_index()
    physical=meta.groupby("sequence").indices
    n=0
    for key,g in decisions.groupby(["design","sequence","policy"]):
        g=g.sort_values("pair")
        seq=key[1]
        ix=pd.MultiIndex.from_frame(g[KEY+["action"]])
        loss=losses.reindex(ix).to_numpy()
        valid=validity.reindex(ix).to_numpy()
        base=losses.xs("N",level="action").reindex(ix.droplevel("action")).to_numpy()
        m=losses.xs("M",level="action").reindex(ix.droplevel("action")).to_numpy()
        covered=np.isfinite(m)
        equal(g.loss,loss)
        equal(g.valid,valid)
        severe=loss>base+.001
        equal(g.severe,np.where(covered,severe,np.nan))
        rec=records.loc[key]
        equal([rec.pairs,rec.failures,rec.severe_pairs,rec.gain_vs_M,rec.mean_pair_loss],
              [covered.sum(),(valid==0).sum(),severe.sum(),np.nansum(m-loss)/max(np.nansum(m),1e-30),np.nanmean(loss)])
        j=physical[seq]
        chosen=poses[j,pd.Index(ONLINE).get_indexer(g.action)]
        for h in HORIZONS:
            length=len(j)-h+1
            endpoint=chosen[:length].copy()
            ref=refs[j[:length]].copy()
            for t in range(1,h):
                endpoint=endpoint @ chosen[t:t+length]
                ref=ref @ refs[j[t:t+length]]
            ok=np.isfinite(ref[:,0,0])
            loss_h=np.where(ok,pair_losses(endpoint,ref),np.nan)
            w=windows.loc[(*key,h)]
            equal(w.index,np.arange(1,length+1))
            equal(w.covered,ok)
            equal(w.loss,loss_h)
            equal(w.failed,np.where(ok,~np.isfinite(endpoint[:,0,0]),np.nan))
            equal(w.constrained_oracle,oracle.loc[(seq,h)].sort_index().oracle_loss)
            equal([rec[f"h{h}_windows"],rec[f"h{h}_loss"]],[ok.sum(),np.nanmean(loss_h)])
            n+=len(w)
    need(n==len(windows),"extra or missing dispatched windows")
    return records, oracle


def gates(root, records, oracle):
    dev=read_json(root/"promotion/DEVELOPMENT_GO_NO_GO.json")
    flags=[]
    for design in DESIGNS:
        r=records.xs(design,level="design")
        s,m,h=[r.xs(policy,level="policy") for policy in ("constrained","M","H")]
        positive=s.gain_vs_M[s.gain_vs_M>0]
        checks=dict(nonnegative_each=bool((s.gain_vs_M>=0).all()), severe_each=bool((s.severe_pairs<=m.severe_pairs).all()),
                    failures_each=bool((s.failures<=m.failures).all()), worst_gain_exceeds_H=bool(s.gain_vs_M.min()>h.gain_vs_M.min()),
                    gain_concentration=bool(len(positive) and positive.max()/positive.sum()<=.5))
        for horizon in (5,10):
            col=f"h{horizon}_loss"
            reference=oracle.xs(horizon,level="horizon").groupby("sequence").oracle_loss.mean().mean()
            gain=m[col].mean()-s[col].mean()
            possible=m[col].mean()-reference
            checks[f"h{horizon}_strict_improvement"]=bool(gain>0)
            checks[f"h{horizon}_retention"]=bool(possible<=0 or gain/possible>=.8)
            evidence=dev["checks_by_design"][design]["horizons"][str(horizon)]
            equal([evidence["M"],evidence["selected"],evidence["oracle"]],[m[col].mean(),s[col].mean(),reference])
            if possible>0:
                equal(evidence["fraction"],gain/possible)
        need(checks==dev["checks_by_design"][design]["checks"],"promotion gate arithmetic mismatch")
        flags.extend(checks.values())
    need((dev["decision"]=="Go")==all(flags),"development decision mismatch")
    if not all(flags):
        for name in ("FULL_REPEAT","CONFIRMATORY","DOWNSTREAM"):
            receipt=read_json(root/f"promotion/{name}_GO_NO_GO.json")
            for d in [receipt,*receipt.get("stages",[])]:
                need(d["decision"]=="No-go" and d["status"]=="ineligible" and not d["executed"],"invalid prerequisite receipt")
    return dev["decision"]


def regime_readback(root, decisions):
    stratified=read_csv(root/"selector/regimes.csv")
    for (design,policy,field),rows in stratified.groupby(["design","policy","dimension"]):
        subset=decisions[(decisions.design==design)&(decisions.policy==policy)&decisions.covered]
        groups=subset.groupby(field)
        indexed=rows.set_index("group",verify_integrity=True).sort_index()
        need(list(indexed.index)==sorted(groups.groups),"missing atlas stratum")
        equal(indexed.pairs,groups.size())
        equal(indexed.severe,groups.severe.sum())
        equal(indexed.valid,groups.valid.sum())
        equal(indexed.mean_loss,groups.loss.mean())


def audit(root):
    environment()
    old=frozen()
    hashes={}
    for folder in (*PINS,"risk","value","selector","promotion","diagnostics"):
        source=(RESULTS if folder in PINS else root)/folder
        receipt=read_receipt(source,"receipt.json")
        hashes[folder]=receipt["sha256"]
        if folder in PINS:
            need(hashes[folder]==PINS[folder],"changed frozen source")
        else:
            need(set(receipt["files"])=={p.name for p in source.iterdir()}-{"receipt.json"},"incomplete manifest")
    scheduled=read_csv(RESULTS/"candidates/pairs.csv.gz").sort_values(KEY)
    meta=scheduled[KEY].reset_index(drop=True)
    atlas=read_csv(RESULTS/"context/regime_atlas.csv.gz")[["sequence","motion"]].drop_duplicates()
    meta=meta.merge(atlas,on="sequence",validate="many_to_one")
    candidates=read_csv(RESULTS/"candidates/canonical.csv.gz")
    candidates=candidates[candidates.action.isin(ONLINE)].set_index([*KEY,"action"],verify_integrity=True)
    index=pd.MultiIndex.from_frame(meta[KEY])
    p=candidates.pose.unstack().reindex(index)
    poses=np.stack([decode(p[a].fillna("")) for a in ONLINE],axis=1)
    refs=decode(scheduled.reference.fillna(""))
    risk=read_csv(root/"risk/predictions.csv.gz")
    value=read_csv(root/"value/predictions.csv.gz")
    decisions=read_csv(root/"selector/decisions.csv.gz")
    for name,frame in (("risk",risk),("value",value),("selector",decisions)):
        check_table(name,frame,meta)
    groups=partitions(root,meta,risk,value,decisions)
    read_risk(root,risk,candidates.loss,candidates.valid)
    first_labels(value,poses,refs,meta)
    value_readback(root,value)
    extra=(candidates.solver_stage_s+candidates.correction_s).unstack()
    extra["N"]=0.
    replay(root,decisions,value,risk,extra,groups)
    selected=decisions[decisions.policy=="constrained"]
    ik=pd.MultiIndex.from_frame(selected[KEY+["action"]])
    common=candidates.xs("N",level="action")
    equal(selected.measured_geometry_s,(common.candidate_s+common.baseline_check_s).reindex(ik.droplevel("action")).to_numpy()
          + extra.stack().reindex(ik).to_numpy())
    rec,oracle=trajectories(root,decisions,meta,refs,poses,candidates.loss,candidates.valid)
    regime_readback(root,decisions)
    decision=gates(root,rec,oracle)
    return signed(dict(schema="slam-abc-v11-independent-audit-1",status="verified",development_decision=decision,
                       evidence_role="development_only",folds=len(groups),scheduled=len(meta),covered=int(scheduled.reference_valid.sum()),
                       risk_rows=len(risk),value_rows=len(value),decision_rows=len(decisions),bundles=hashes,
                       protocol_sha256=sha256_file(ROOT/"docs/V11_HEAD_PROTOCOL.md"),frozen=old))


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root",type=Path,default=RESULTS)
    parser.add_argument("--save",action="store_true")
    args=parser.parse_args()
    result=audit(args.root)
    if args.save:
        path=args.root/"audit/FINAL_AUDIT.json"
        path.parent.mkdir(exist_ok=True)
        if path.exists():
            need(read_json(path)==result,"existing audit differs")
        else:
            write_json(path,result)
    print(result["status"],result["sha256"])
