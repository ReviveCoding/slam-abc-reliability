"""Independent physical readback of development predictions and frozen release evidence."""
from __future__ import annotations

import argparse
import hashlib
import os
from pathlib import Path
import subprocess
import sys
import zipfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from slam_reliability.v11.head_environment import THREAD_LIMITS, configure

configure()
from experiments.run_v11_phase2 import RESULTS, read_csv

import numpy as np
import pandas as pd

from slam_reliability.contracts.dataset import signed, verified
from slam_reliability.dataset_v9 import sha256_file
from slam_reliability.evaluation.artifacts import read_json, read_receipt, write_json
from slam_reliability.v11.candidates import ONLINE
from slam_reliability.v11.evidence import decode
from slam_reliability.v11.head_contracts import DESIGNS, check_table
from slam_reliability.v11.head_data import HORIZONS, INPUTS, PINS, SEED, environment
from slam_reliability.v11.oracles import endpoint_loss, pair_losses
from slam_reliability.v11.publication import PUBLICATION_PATHS, verify_publication
from slam_reliability.v11.maintenance import MAINTENANCE_PATHS

KEY = ["sequence", "pair"]
TAG = "v0.10.0-alpha.1"
DOCS = {"CLAIM_LEDGER.md", "README.md", "KNOWN_LIMITATIONS.md"}


def need(verified, message):
    if not verified:
        raise ValueError(message)


def equal(actual, expected):
    np.testing.assert_allclose(actual, expected, rtol=2e-12, atol=1e-14, equal_nan=True)


def numeric_table(root, name, expected, keys):
    """Require the complete saved denominator before comparing any numeric aggregate."""
    actual=read_csv(root/name)
    need(set(actual.columns)==set(expected.columns),name+" columns differ")
    actual=actual.set_index(keys,verify_integrity=True).sort_index()
    expected=expected.set_index(keys,verify_integrity=True).sort_index()
    need(actual.index.equals(expected.index),name+" row denominator differs")
    equal(actual.loc[:,expected.columns].to_numpy(dtype=float),expected.to_numpy(dtype=float))


def document_equal(actual, expected, label):
    """Check booleans and nulls strictly; allow only the audit's numeric tolerance."""
    if isinstance(expected,dict):
        need(isinstance(actual,dict) and set(actual)==set(expected),label+" fields differ")
        for key,value in expected.items():
            document_equal(actual[key],value,label+"/"+key)
    elif isinstance(expected,list):
        need(isinstance(actual,list) and len(actual)==len(expected),label+" items differ")
        for i,value in enumerate(expected):
            document_equal(actual[i],value,label+f"/{i}")
    elif expected is None or isinstance(expected,bool):
        need(actual is expected,label+" boolean or null differs")
    elif isinstance(expected,(int,float,np.number)):
        need(isinstance(actual,(int,float)) and not isinstance(actual,bool),label+" numeric type differs")
        equal(actual,expected)
    else:
        need(actual==expected,label+" value differs")


def git(*args):
    return subprocess.check_output(["git", *args], cwd=ROOT)


def check_frozen_blob(name, raw, expected, crlf_suffixes):
    """Allow only release-prescribed checkout newlines before exact Git blob matching."""
    permitted=Path(name).suffix in crlf_suffixes or name=="release/PRIVATE_RELEASE_AUDIT.json"
    if permitted and b"\r" in raw:
        need(raw.count(b"\r\n")==raw.count(b"\n")==raw.count(b"\r"),
             "frozen checkout newline mismatch in "+name)
        raw=raw.replace(b"\r\n",b"\n")
    blob=hashlib.sha1(f"blob {len(raw)}\0".encode()+raw).hexdigest()
    need(blob==expected,"frozen worktree bytes differ in "+name)


def frozen():
    need(git("rev-parse", TAG+"^{}").decode().strip() == "7ddbc1d8b0fb96c6739591c1ffdd60dcb78168d5",
         "changed frozen release tag")
    publication=verify_publication(ROOT,git,include_maintenance=True)
    administrative=PUBLICATION_PATHS|MAINTENANCE_PATHS
    # Shared scientific claims remain append-only outside the reviewed publication document.
    preserved_docs=DOCS-administrative
    for path in preserved_docs:
        need((ROOT/path).read_bytes().startswith(git("show", TAG+":"+path)), f"old text changed in {path}")
    tree = {line.split("\t",1)[1]: line.split("\t",1)[0].split()[2]
            for line in git("ls-tree","-r",TAG).decode().splitlines()}
    paths = sorted(tree)
    changed=set(git("diff","--name-only",TAG,"--").decode().splitlines()).intersection(paths)
    need(changed<=DOCS|administrative, "a frozen tracked path changed")
    # Use the release's explicit suffix rules, never the working tree's attributes.
    rules=[line.split() for line in git("show",TAG+":.gitattributes").decode().splitlines()]
    crlf_suffixes={fields[0][1:] for fields in rules
                   if fields and fields[0].startswith("*.") and fields[1:]==["text","eol=crlf"]}
    physical={}
    for name in sorted(set(paths)-DOCS-administrative):
        raw=(ROOT/name).read_bytes()
        physical[name]=hashlib.sha256(raw).hexdigest()
        check_frozen_blob(name,raw,tree[name],crlf_suffixes)
    tags = git("show-ref","--tags").decode().splitlines()
    need("95904486f9352b74c57f17c14bd40c42ad414e08 refs/tags/v0.10.0-alpha.1" in tags and
         "4b68e62540f77e6422b222a75b2a2310cc43c4ef refs/tags/v0.9.0-alpha.2" in tags, "tag object changed")
    tags=[line for line in tags if line.endswith(
        (" refs/tags/v0.10.0-alpha.1"," refs/tags/v0.9.0-alpha.2"))]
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
    return dict(tag=TAG, tag_objects=tags, tracked_release_paths=len(paths), preserved_text_prefixes=sorted(preserved_docs),
                publication=publication, frozen_worktree_sha256=physical,
                release_assets=hashes, v10_files=files)


def weighted_order_statistic(values, records, quantile):
    sort=np.argsort(values,kind="stable")
    groups=pd.Series(records)
    w=groups.map(1/groups.value_counts()).to_numpy()
    # Match the fit convention of weights summing to the sample count before accumulating.
    w=(w/w.mean())[sort]
    cdf=np.cumsum(w)
    return values[sort[np.searchsorted(cdf,quantile*cdf[-1])]]


def partitions(root, meta, risk, values, decisions, scheduled, losses):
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
        fit=scheduled[scheduled.reference_valid & scheduled.sequence.isin(f["fit"])]
        raw=fit.loc[:,INPUTS].to_numpy()
        records_fit=fit.sequence.to_numpy()
        medians=[weighted_order_statistic(v[np.isfinite(v)],records_fit[np.isfinite(v)],.5)
                 if np.isfinite(v).any() else 0. for v in raw.T]
        equal(f["median"],medians)
        filled=np.column_stack([np.where(np.isnan(raw),medians,raw),np.isnan(raw)])
        w=fit.sequence.map(1/fit.sequence.value_counts()).to_numpy()
        w=w/w.mean()
        center=np.average(filled,axis=0,weights=w)
        scale=np.sqrt(np.average((filled-center)**2,axis=0,weights=w))
        equal(f["center"],center)
        equal(f["scale"],np.where(scale<1e-12,1.,scale))
        selected=losses.unstack().reindex(pd.MultiIndex.from_frame(fit[KEY]))
        saved=risk[(risk.design==design)&(risk.held==held)]
        for action in ONLINE:
            cutoff=max(0.,weighted_order_statistic((selected[action]-selected.N).to_numpy(),records_fit,.9))
            equal(saved.loc[saved.action==action,"tail_cut"],cutoff)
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
    for target in ("invalid","severe","tail"):
        point,high=risk["p_"+target],risk["upper_"+target]
        need((point.between(0,1)&high.between(0,1)&(point<=high)).all(),"invalid probability or upper estimate")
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
    primary=risk[risk.model=="logistic"].copy()
    safe=primary.pivot(index=basekey,columns="action",values="safe").loc[:,ONLINE]
    primary["upper"]=primary[["upper_invalid","upper_severe"]].max(axis=1)
    upper=primary.pivot(index=basekey,columns="action",values="upper").loc[:,ONLINE]
    joined=values.join(safe.stack().rename("admitted"),on=[*basekey,"action"],validate="many_to_one")
    equal(joined.eligible,joined.admitted|joined.action.eq("M"))
    both=values[(values.component=="combined")&values.horizon.isin([5,10])]
    means=both.pivot(index=basekey,columns=["horizon","action"],values="lower")
    lower=((means[5]+means[10])/2).loc[:,ONLINE]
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
        measured=costs.loc[tag,list(ONLINE)].to_numpy()
        inc=measured-measured[1]
        gate=safe.loc[g.index].to_numpy()
        lb=lower.loc[g.index].to_numpy()
        ub=upper.loc[g.index].to_numpy()
        equal(g.safe_mask,gate @ (1<<np.arange(len(ONLINE))))
        score=lb-conversion[tag]*inc
        score=np.where(gate & np.isfinite(score),score,-np.inf)
        score[:,1]=0.
        previous=1
        for i,(row,s) in enumerate(zip(g.itertuples(),score,strict=True)):
            best=1 if s.max()<=0 else int(s.argmax())
            need(row.raw_action==ONLINE[best],"raw action replay mismatch")
            final=previous if s[previous]>0 and s[previous]>=s[best]-.000001 else best
            need(row.action==ONLINE[final],"constrained action replay mismatch")
            need(bool(row.fallback)==(final==1),"incorrect fallback indicator")
            equal([row.selected_upper,row.selected_lower],[ub[i,final],lb[i,final]])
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
        equal(g.covered,covered)
        equal(g.loss,loss)
        equal(g.valid,valid)
        severe=loss>base+.001
        equal(g.severe,np.where(covered,severe,np.nan))
        rec=records.loc[key]
        need(rec.motion==meta.loc[meta.sequence==seq,"motion"].iloc[0],"record motion differs")
        equal([rec.scheduled,rec.pairs,rec.loss_sum,rec.failures,rec.harm_pairs,rec.severe_pairs,
               rec.gain_vs_M,rec.mean_pair_loss,rec.full_rate,rec.runtime_s],
              [len(g),covered.sum(),np.nansum(loss),(valid[covered]==0).sum(),(loss[covered]>base[covered]).sum(),
               severe[covered].sum(),np.nansum(m-loss)/max(np.nansum(m),1e-30),np.nanmean(loss),
               g.loc[covered,"action"].eq("F").mean(),g.loc[covered,"measured_geometry_s"].mean()])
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
    need(len(records)==decisions.groupby(["design","sequence","policy"]).ngroups,"extra record summaries")
    return records, oracle


def summary_readback(root, records):
    rows=[]
    for (design,policy),group in records.groupby(level=["design","policy"]):
        gain=group.gain_vs_M.to_numpy()
        rows.append(dict(design=design,policy=policy,records=len(group),pairs=int(group.pairs.sum()),
                         severe=int(group.severe_pairs.sum()),failures=int(group.failures.sum()),
                         mean_gain=np.mean(gain),median_gain=np.median(gain),worst_gain=np.min(gain),
                         mean_loss=group.mean_pair_loss.mean(),h3=group.h3_loss.mean(),
                         h5=group.h5_loss.mean(),h10=group.h10_loss.mean(),runtime_s=group.runtime_s.mean()))
    numeric_table(root,"selector/summary.csv",pd.DataFrame(rows),["design","policy"])


def gates(root, records, oracle):
    expected={}
    for design in DESIGNS:
        r=records.xs(design,level="design")
        s,m,h=[r.xs(policy,level="policy") for policy in ("constrained","M","H")]
        positive=s.gain_vs_M[s.gain_vs_M>0]
        share=float(positive.max()/positive.sum()) if len(positive) else None
        checks=dict(nonnegative_each=bool((s.gain_vs_M>=0).all()), severe_each=bool((s.severe_pairs<=m.severe_pairs).all()),
                    failures_each=bool((s.failures<=m.failures).all()), worst_gain_exceeds_H=bool(s.gain_vs_M.min()>h.gain_vs_M.min()),
                    gain_concentration=bool(share is not None and share<=.5))
        horizons={}
        for horizon in (5,10):
            col=f"h{horizon}_loss"
            reference=oracle.xs(horizon,level="horizon").groupby("sequence").oracle_loss.mean().mean()
            baseline,selected=m[col].mean(),s[col].mean()
            gain=baseline-selected
            possible=baseline-reference
            fraction=gain/possible if possible>0 else None
            checks[f"h{horizon}_strict_improvement"]=bool(gain>0)
            checks[f"h{horizon}_retention"]=bool(fraction is None or fraction>=.8)
            horizons[str(horizon)]=dict(M=baseline,selected=selected,oracle=reference,fraction=fraction)
        expected[design]=dict(checks=checks,all_pass=all(checks.values()),horizons=horizons,
                              max_positive_share=share,worst_gain=s.gain_vs_M.min(),worst_H_gain=h.gain_vs_M.min(),
                              severe=int(s.severe_pairs.sum()),failures=int(s.failures.sum()),
                              negative_records=int((s.gain_vs_M<0).sum()))
    document_equal(read_json(root/"selector/promotion_checks.json"),expected,"selector promotion")
    passed=all(row["all_pass"] for row in expected.values())
    shared=dict(schema="slam-abc-v11-promotion-1",evidence_role="development_only")
    development=dict(**shared,stage="development",executed=True,status="evaluated",checks_by_design=expected,
                     schedule="canonical 11/101",decision="Go" if passed else "No-go")
    document_equal(read_json(root/"promotion/DEVELOPMENT_GO_NO_GO.json"),development,"development promotion")
    def pending(stage,prerequisite,eligible=False):
        return dict(**shared,stage=stage,prerequisite=prerequisite,eligible=eligible,executed=False,
                    status="pending" if eligible else "ineligible",decision="Go" if eligible else "No-go")
    downstream=pending("downstream","confirmatory accuracy and risk")
    downstream["stages"]=[pending("efficiency","confirmatory accuracy and risk"),
                          pending("local_BA","confirmatory pairwise and trajectory gates"),
                          pending("ORB_SLAM","local_BA passes")]
    confirmatory=pending("confirmatory","all canonical and six-repeat development checks")
    confirmatory.update(archives_searched=0,records_sealed=0,runs=0)
    receipts=dict(FULL_REPEAT=pending("full_repeat","all canonical LORO and LORGO checks",passed),
                  CONFIRMATORY=confirmatory,DOWNSTREAM=downstream)
    for name,expected_receipt in receipts.items():
        document_equal(read_json(root/f"promotion/{name}_GO_NO_GO.json"),expected_receipt,name+" promotion")
    return development["decision"]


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


def diagnostics_readback(root, decisions, risk, values, losses, validity):
    """Rebuild attribution from audited physical outcomes and held-out forecast rows."""
    keys=["design",*KEY]
    selected=decisions[decisions.policy=="constrained"].set_index(keys,verify_integrity=True).sort_index()
    primary=risk[risk.model=="logistic"]
    primary_safe=primary.pivot(index=keys,columns="action",values="safe").reindex(selected.index).loc[:,ONLINE].to_numpy(dtype=bool)
    allowed=primary_safe.copy()
    baseline=ONLINE.index("M")
    allowed[:,baseline]=True
    physical_index=selected.index.droplevel("design")
    loss=losses.unstack("action").reindex(physical_index).loc[:,ONLINE].to_numpy()
    valid=validity.unstack("action").reindex(physical_index).loc[:,ONLINE].to_numpy()
    chosen=pd.Index(ONLINE).get_indexer(selected.action)
    need((chosen>=0).all(),"diagnostic selector action missing")
    row=np.arange(len(selected))
    actual=loss[row,chosen]
    covered=np.isfinite(loss[:,baseline])
    legal=np.full(len(selected),np.nan)
    admitted=legal.copy()
    legal[covered]=np.min(loss[covered],axis=1)
    admitted[covered]=np.min(np.where(allowed[covered],loss[covered],np.inf),axis=1)
    forecasts=values[(values.component=="combined")&values.horizon.isin([5,10])]
    forecast=forecasts.pivot(index=keys,columns=["horizon","action"],values=["ridge","lower"]).reindex(selected.index).sort_index(axis=1)
    winners={}
    for field in ("ridge","lower"):
        average=(forecast[field,5].loc[:,ONLINE].to_numpy()+forecast[field,10].loc[:,ONLINE].to_numpy())/2
        score=np.where(allowed & np.isfinite(average),average,-np.inf)
        score[:,baseline]=0.
        winners[field]=np.where(score.max(axis=1)>0,score.argmax(axis=1),baseline)
    raw_point,raw_lower=winners["ridge"],winners["lower"]
    severe=loss>loss[:,ONLINE.index("N"),None]+.001
    measurements=pd.DataFrame(dict(
        candidate_regret_sel=actual-legal,admission_regret=admitted-legal,ranking_regret=actual-admitted,
        correction_admitted=allowed[:,[ONLINE.index(a) for a in ("P25","P50","P75","P100","H","F")]].any(axis=1),
        point_to_lower_changed=raw_point!=raw_lower,
        cost_changed=np.asarray(ONLINE)[raw_lower]!=selected.raw_action.to_numpy(),
        smoothing_changed=selected.raw_action.to_numpy()!=selected.action.to_numpy(),
        selected_F=selected.action.eq("F"),fallback_M=selected.action.eq("M"),
        uncosted_raw_loss=loss[row,raw_lower],point_raw_loss=loss[row,raw_point],selected_loss=actual,
        unsafe_dispatched=severe[row,chosen]|(valid[row,chosen]==0),
        admitted_severe=(primary_safe & severe).any(axis=1)),index=selected.index)
    measurements=measurements[np.isfinite(loss[:,baseline])]
    columns=list(measurements.columns)
    records=[]
    for (design,sequence),block in measurements.groupby(level=["design","sequence"]):
        records.append(dict(design=design,sequence=sequence,**dict(zip(columns,block.to_numpy(dtype=float).mean(axis=0)))))
    records=pd.DataFrame(records)
    numeric_table(root,"diagnostics/by_record.csv",records,["design","sequence"])
    averages=[]
    counts=[]
    counted=["point_to_lower_changed","cost_changed","smoothing_changed","fallback_M","correction_admitted","admitted_severe"]
    for design,block in records.groupby("design"):
        averages.append(dict(design=design,**dict(zip(columns,block[columns].to_numpy().mean(axis=0)))))
        raw=measurements.xs(design,level="design")[counted]
        counts.append(dict(design=design,**dict(zip(counted,raw.to_numpy(dtype=int).sum(axis=0)))))
    numeric_table(root,"diagnostics/record_equal.csv",pd.DataFrame(averages),["design"])
    numeric_table(root,"diagnostics/counts.csv",pd.DataFrame(counts),["design"])
    models=["ridge","hgb","motion_bin","full_rate"]
    usable=values[(values.component=="combined")&values.eligible&values.window].dropna(subset=["target",*models]).copy()
    usable["priority"]=usable.action.map({a:i for i,a in enumerate(("M",*(a for a in ONLINE if a!="M")))})
    usable.sort_values([*keys,"priority"],inplace=True)
    informative=[]
    for (design,horizon),block in usable.groupby(["design","horizon"]):
        correct=np.zeros(len(models),dtype=int)
        realized=np.zeros(len(models))
        optimal=0.
        informative_starts=0
        starts=block.groupby(KEY)
        for _,choices in starts:
            target=choices.target.to_numpy()
            best=float(target.max())
            if best-float(target.min())<=1e-12:
                continue
            informative_starts+=1
            winner=choices[models].to_numpy().argmax(axis=0)
            outcome=target[winner]
            correct+=outcome==best
            realized+=outcome
            optimal+=best
        for i,model in enumerate(models):
            informative.append(dict(design=design,horizon=horizon,model=model,covered_starts=starts.ngroups,
                informative_starts=informative_starts,top_correct=int(correct[i]),
                top_accuracy=correct[i]/informative_starts if informative_starts else np.nan,
                realized_value=realized[i]/informative_starts if informative_starts else np.nan,
                best_eligible_value=optimal/informative_starts if informative_starts else np.nan))
    numeric_table(root,"diagnostics/informative_choices.csv",pd.DataFrame(informative),["design","horizon","model"])


def audit(root):
    runtime=environment()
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
    phase1=RESULTS/"oracle_reuse/summary.json"
    need(phase1.read_bytes()==git("show","2c64c26:"+phase1.relative_to(ROOT).as_posix()),"Phase 1 summary changed")
    for file,digest in read_json(phase1)["table_sha256"].items():
        need(sha256_file(phase1.parent/file)==digest,"Phase 1 oracle table changed")
    earlier=read_json(RESULTS/"trust_region/AUDIT.json")
    verified(earlier)
    need(earlier["bundles"]==PINS and earlier["verified_decisions"]==30953,"Phase 2 audit mismatch")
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
    groups=partitions(root,meta,risk,value,decisions,scheduled,candidates.loss)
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
    summary_readback(root,rec)
    decision=gates(root,rec,oracle)
    diagnostics_readback(root,decisions,risk,value,candidates.loss,candidates.valid)
    code=[ROOT/"experiments/run_v11_heads.py", ROOT/"scripts/audit_v11_heads.py", ROOT/"scripts/diagnose_v11_heads.py",
          *sorted((ROOT/"slam_reliability/v11").glob("*.py"))]
    return signed(dict(schema="slam-abc-v11-independent-audit-1",status="verified",development_decision=decision,
                       evidence_role="development_only",folds=len(groups),scheduled=len(meta),covered=int(scheduled.reference_valid.sum()),
                       risk_rows=len(risk),value_rows=len(value),decision_rows=len(decisions),bundles=hashes,
                       oracle_reuse_summary_sha256=sha256_file(phase1),phase2_audit_sha256=earlier["sha256"],
                       canonical_repeat=[11,101], model_seed=SEED, numerical_workers=1,
                       environment={k:runtime[k] for k in ("python_version","packages","lock_sha256","virtual_environment_name")},
                       thread_limits={v:os.environ[v] for v in THREAD_LIMITS},
                       source_sha256={p.relative_to(ROOT).as_posix():sha256_file(p) for p in code},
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
