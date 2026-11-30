from types import SimpleNamespace

import numpy as np
import pandas as pd
import pytest

from slam_reliability.v11.candidates import ONLINE
from slam_reliability.v11.dispatch import maximum, smooth
from slam_reliability.v11.head_contracts import check_table, decisions_document
from slam_reliability.v11.head_data import INPUTS, SEED, feature_matrix, first_step_labels, folds, require_index
from slam_reliability.v11.head_environment import THREAD_LIMITS, configure
from slam_reliability.v11.online import DENIED
from slam_reliability.v11.risk_heads import Preprocessor, budget_score, calibrate, calibration, wilson, weights


@pytest.mark.parametrize("denied", (*DENIED, "pair", "sequence", "TF_valid", "remaining", "action"))
def test_head_input_is_closed(denied):
    x = pd.DataFrame(0., index=[0,1], columns=INPUTS)
    with pytest.raises(ValueError, match="allowlist"):
        feature_matrix(x.assign(**{denied:0}))


def test_sealed_fold_local_transforms_and_calibration():
    ids = np.array(["a","a","b","b","held"])
    frame = pd.DataFrame(np.arange(45.).reshape(5,9), columns=INPUTS)
    frame.iloc[0,0] = np.nan
    train = ids != "held"
    fit = Preprocessor().fit(frame[train],ids[train])
    original = fit.transform(frame)
    frame.iloc[-1] = -10000.
    other = Preprocessor().fit(frame[train],ids[train])
    np.testing.assert_array_equal(original[train],other.transform(frame)[train])
    raw = np.array([.1,.1,.7,.8,.99])
    y = np.array([0,0,0,1,1])
    first = calibrate(raw,y,train,ids)
    y[-1] = 0
    np.testing.assert_array_equal(first,calibrate(raw,y,train,ids))
    p = np.array([.0,.1,.6,1.])
    brier, ece, bins = calibration(np.array([0,0,1,1]),p)
    assert brier == pytest.approx(.0425)
    assert ece == pytest.approx(.125)
    assert sum(v["count"] for v in bins) == 4
    assert wilson(0.,0) == 1. and wilson(0.,100) == pytest.approx(.0263427,rel=.0001)
    w = weights(np.array(["a","a","a","b"]))
    assert w[:3].sum() == pytest.approx(w[3])


def test_partitions_are_reproducible_complete_and_disjoint():
    meta = pd.DataFrame(dict(sequence=list("abcdefghij"),motion=list("0011223344")))
    first = list(folds(meta))
    assert SEED == 110101 and len(first) == 15
    assert [x[:3] for x in first] == [x[:3] for x in folds(meta.sample(frac=1,random_state=13))]
    for design in ("LORO","LORGO"):
        counts = np.zeros(len(meta))
        for d,_,roles,masks in first:
            if d == design:
                assert len(set(sum(roles.values(),[]))) == sum(map(len,roles.values())) == 10
                counts += masks["test"]
        np.testing.assert_array_equal(counts,np.ones(len(meta)))
    with pytest.raises(ValueError,match="crosses"):
        list(folds(pd.concat([meta,meta.iloc[:1].assign(motion="2")])))


def test_horizon_first_action_only_failure_and_gap():
    n = 6
    refs = np.tile(np.eye(4),(n,1,1))
    poses = np.tile(refs[:,None],(1,len(ONLINE),1,1))
    poses[:,1,0,3] = .1
    poses[0,2,0,3] = -.2
    poses[1,3] = np.nan
    refs[4] = np.nan
    target, loss = first_step_labels(SimpleNamespace(
        meta=pd.DataFrame(dict(sequence=["s"]*n)), poses=poses, refs=refs),3)
    assert target[0,2,2] == pytest.approx(.09)
    assert loss[1,3,2] == 1. and np.isnan(target[1,3,0])
    assert np.isfinite(loss[:,:,2]).sum() == 2*len(ONLINE)
    assert np.isnan(loss[2:]).all()


def test_denominators_actions_and_blocked_chain():
    meta = pd.DataFrame(dict(sequence=["s"],pair=[1]))
    rows = pd.DataFrame([dict(**meta.iloc[0].to_dict(),design=d,model=m,action=a,covered=True,
                              p_invalid=0.,p_severe=0.,p_tail=0.,safe=True)
                         for d in ("LORO","LORGO") for m in ("logistic","hgb","threshold") for a in ONLINE])
    check_table("risk",rows,meta)
    for altered in (rows.iloc[:-1],pd.concat([rows,rows[:1]]),rows.replace({"action":{"M":"TF"}})):
        with pytest.raises(ValueError):
            check_table("risk",altered,meta)
    with pytest.raises(ValueError):
        require_index(pd.Index([1,1]),pd.Index([1,2]))
    decisions = decisions_document({k:{"all_pass":k=="LORO"} for k in ("LORO","LORGO")})
    assert all(d["decision"] == "No-go" for d in decisions.values())
    assert not decisions["CONFIRMATORY"]["executed"]
    missing = decisions_document({k:{"all_pass":True,"checks":{"failures_each":True}} for k in ("LORO","LORGO")})
    assert missing["FULL_REPEAT"]["status"] == "ineligible"


def test_smoothing_cannot_revive_an_unsafe_action():
    scores=np.array([[0.,0.,1.],[0.,0.,-np.inf],[0.,0.,0.]])
    selected=maximum(scores)
    np.testing.assert_array_equal(smooth(pd.DataFrame(dict(sequence=["s"]*3)),scores,selected),[2,1,1])
    missed=budget_score(np.array([1,0],bool),np.array([1,0],bool),np.array([0,0],bool),np.array(["a","b"]))
    assert missed == (.5,1.,-.5)


@pytest.mark.parametrize("field", THREAD_LIMITS)
def test_wrong_thread_limit_fails_closed(field, monkeypatch):
    monkeypatch.setenv(field, "2")
    with pytest.raises(RuntimeError,match=field):
        configure()


def test_frozen_release_worktree_and_archive():
    from scripts.audit_v11_heads import frozen
    receipt = frozen()
    assert receipt["tracked_release_paths"] == 336
    assert len(receipt["v10_files"]) == 55


def test_risk_families_use_deterministic_training_seeds():
    from slam_reliability.v11.risk_heads import probability
    rng = np.random.default_rng(SEED)
    x = rng.normal(size=(80, 3))
    fit = np.arange(80)<60
    group = np.repeat(list("abcd"),20)
    y = x[:,0]>.6
    for model in ("logistic","hgb","threshold"):
        results = [probability(model,x,y,fit,group,np.full(80,.2)) for _ in range(2)]
        np.testing.assert_array_equal(*results)
        y[~fit] = ~y[~fit]
        np.testing.assert_array_equal(results[0],probability(model,x,y,fit,group,np.full(80,.2)))


def test_value_models_ignore_held_out_labels_and_empty_fit():
    from slam_reliability.v11.value_heads import MODELS, estimate
    groups = np.repeat(["first","second","test"],16)
    x = np.random.default_rng(SEED).normal(size=(len(groups),3))
    train = groups != "test"
    y = x[:,0] + .1*x[:,1]
    bins = np.digitize(x[:,2],[-.3,.3])
    for model in MODELS:
        pred = estimate(model,x,y,train,groups,bins)
        other = y.copy()
        other[~train] = 1000.
        np.testing.assert_array_equal(pred,estimate(model,x,other,train,groups,bins))
        assert np.isnan(estimate(model,x,other,np.zeros(len(x),bool),groups,bins)).all()


def test_promotion_threshold_equality_and_missing_record_fail_closed():
    from slam_reliability.v11.dispatch import promotion
    records, windows = [], []
    for design in ("LORO","LORGO"):
        for seq in ("a","b"):
            for policy,gain,endpoint in (("constrained",.1,.5),("M",0.,1.),("H",.09,.6)):
                records.append(dict(design=design,sequence=seq,policy=policy,pairs=3,gain_vs_M=gain,
                                    failures=0,severe_pairs=0,h5_loss=endpoint,h10_loss=endpoint,
                                    h5_windows=1,h10_windows=1))
            for h in (5,10):
                windows.append(dict(design=design,sequence=seq,policy="constrained",horizon=h,
                                    constrained_oracle=.375))
    r,w = pd.DataFrame(records),pd.DataFrame(windows)
    out = promotion(r,w,["a","b"])
    assert all(v["all_pass"] and v["max_positive_share"]==.5 and v["horizons"]["5"]["fraction"]==.8
               for v in out.values())
    with pytest.raises(ValueError,match="denominator"):
        promotion(r.iloc[1:],w,["a","b"])
    with pytest.raises(ValueError,match="coverage"):
        promotion(r,w.iloc[1:],["a","b"])
    with pytest.raises(ValueError,match="denominator"):
        promotion(r.assign(h10_loss=np.nan),w,["a","b"])


def test_published_v11_development_receipts_and_score_denominators():
    from experiments.run_v11_phase2 import RESULTS, read_csv
    from slam_reliability.evaluation.artifacts import read_json, read_receipt
    from slam_reliability.v11.head_contracts import DESIGNS, PROMOTION_CHECKS
    for name in ("risk","value","selector","promotion","diagnostics"):
        assert read_receipt(RESULTS/name,"receipt.json")["evidence_role"]=="development_only"
    doc=read_json(RESULTS/"promotion/DEVELOPMENT_GO_NO_GO.json")
    folds=doc["checks_by_design"]
    assert set(folds)==set(DESIGNS)
    for col in folds.values():
        assert set(col["checks"])==PROMOTION_CHECKS
        assert col["all_pass"]==all(col["checks"].values())
    assert doc==decisions_document(folds)["DEVELOPMENT"]
    totals=read_csv(RESULTS/"selector/records.csv")
    actual=totals.groupby(["design","policy"])[["scheduled","pairs","h3_windows","h5_windows","h10_windows"]].sum()
    assert (actual.to_numpy()==[2390,2381,2361,2341,2291]).all()
