"""Mutation tests for independent aggregates, using hand-calculated small examples."""
import copy
import hashlib
import json

import pandas as pd
import pytest

from scripts.audit_v11_heads import check_frozen_blob, diagnostics_readback, gates, summary_readback
from slam_reliability.v11.candidates import ONLINE


def save_table(root, name, frame):
    path=root/name
    path.parent.mkdir(parents=True,exist_ok=True)
    frame.to_csv(path,index=False)


def save_json(root, name, document):
    path=root/name
    path.parent.mkdir(parents=True,exist_ok=True)
    path.write_text(json.dumps(document),encoding="utf-8")


@pytest.fixture
def summary_example(tmp_path):
    records=pd.DataFrame(dict(design=["LORO"]*3,sequence=["a","b","c"],policy=["constrained"]*3,
        pairs=[2,8,5],severe_pairs=[1,2,1],failures=[1,2,3],gain_vs_M=[-.1,.2,.4],
        mean_pair_loss=[.8,.1,.4],h3_loss=[.1,.3,.5],h5_loss=[.3,.5,.7],
        h10_loss=[.6,.8,1.],runtime_s=[1.,3.,8.])).set_index(["design","sequence","policy"])
    expected=pd.DataFrame([dict(design="LORO",policy="constrained",records=3,pairs=15,severe=4,failures=6,
        mean_gain=1/6,median_gain=.2,worst_gain=-.1,mean_loss=13/30,h3=.3,h5=.5,h10=.8,runtime_s=4.)])
    save_table(tmp_path,"selector/summary.csv",expected)
    return tmp_path,records,expected


def test_summary_uses_equal_record_weight_and_complete_denominators(summary_example):
    root,records,_=summary_example
    summary_readback(root,records)


@pytest.mark.parametrize("field,value",[("mean_loss",4.4/15),("mean_gain",.3),("pairs",14),("h10",.9)])
def test_summary_rejects_altered_aggregates(summary_example,field,value):
    root,records,expected=summary_example
    expected.loc[0,field]=value
    save_table(root,"selector/summary.csv",expected)
    with pytest.raises(AssertionError):
        summary_readback(root,records)


@pytest.mark.parametrize("mutation",["missing","duplicate","wrong_policy"])
def test_summary_rejects_changed_row_denominator(summary_example,mutation):
    root,records,expected=summary_example
    if mutation=="missing":
        expected=expected.iloc[:0]
    elif mutation=="duplicate":
        expected=pd.concat([expected,expected],ignore_index=True)
    else:
        expected.loc[0,"policy"]="M"
    save_table(root,"selector/summary.csv",expected)
    with pytest.raises(ValueError):
        summary_readback(root,records)


@pytest.fixture
def promotion_example(tmp_path):
    rows=[]
    for design in ("LORO","LORGO"):
        for i,sequence in enumerate(("a","b","c")):
            for policy in ("M","H","constrained"):
                rows.append(dict(design=design,sequence=sequence,policy=policy,
                    gain_vs_M=([-.1,.2,.4][i] if policy=="constrained" else
                               [-.3,-.2,-.1][i] if policy=="H" else 0.),
                    severe_pairs=[0,2,0][i] if policy=="constrained" else 0,failures=i+1,
                    h5_loss=.7 if policy=="constrained" else 1.,
                    h10_loss=.6 if policy=="constrained" else 1.))
    records=pd.DataFrame(rows).set_index(["design","sequence","policy"])
    oracle=pd.DataFrame([dict(sequence=s,horizon=h,start_pair=1,oracle_loss=0.)
                         for s in ("a","b","c") for h in (5,10)]).set_index(["sequence","horizon","start_pair"])
    checked=dict(checks=dict(nonnegative_each=False,severe_each=False,failures_each=True,
        worst_gain_exceeds_H=True,gain_concentration=False,h5_strict_improvement=True,h5_retention=False,
        h10_strict_improvement=True,h10_retention=False),all_pass=False,
        horizons={"5":dict(M=1.,selected=.7,oracle=0.,fraction=.3),
                  "10":dict(M=1.,selected=.6,oracle=0.,fraction=.4)},
        max_positive_share=2/3,worst_gain=-.1,worst_H_gain=-.3,severe=2,failures=6,negative_records=1)
    checks={d:copy.deepcopy(checked) for d in ("LORO","LORGO")}
    common=dict(schema="slam-abc-v11-promotion-1",evidence_role="development_only")
    development=dict(**common,stage="development",executed=True,status="evaluated",
                     schedule="canonical 11/101",checks_by_design=checks,decision="No-go")
    def blocked(stage,prerequisite):
        return dict(**common,stage=stage,prerequisite=prerequisite,eligible=False,executed=False,
                    status="ineligible",decision="No-go")
    full=blocked("full_repeat","all canonical LORO and LORGO checks")
    confirm=blocked("confirmatory","all canonical and six-repeat development checks")
    confirm.update(archives_searched=0,records_sealed=0,runs=0)
    downstream=blocked("downstream","confirmatory accuracy and risk")
    downstream["stages"]=[blocked("efficiency","confirmatory accuracy and risk"),
        blocked("local_BA","confirmatory pairwise and trajectory gates"),blocked("ORB_SLAM","local_BA passes")]
    save_json(tmp_path,"selector/promotion_checks.json",checks)
    for name,document in (("DEVELOPMENT",development),("FULL_REPEAT",full),("CONFIRMATORY",confirm),("DOWNSTREAM",downstream)):
        save_json(tmp_path,f"promotion/{name}_GO_NO_GO.json",document)
    return tmp_path,records,oracle,development


def test_promotion_metadata_matches_manual_no_go(promotion_example):
    root,records,oracle,_=promotion_example
    assert gates(root,records,oracle)=="No-go"


@pytest.mark.parametrize("field,value",[("all_pass",True),("severe",3),("failures",5),("negative_records",0),
    ("worst_gain",0.),("worst_H_gain",0.),("max_positive_share",.5)])
def test_promotion_rejects_stale_development_metadata(promotion_example,field,value):
    root,records,oracle,development=promotion_example
    development["checks_by_design"]["LORO"][field]=value
    save_json(root,"promotion/DEVELOPMENT_GO_NO_GO.json",development)
    with pytest.raises((AssertionError,ValueError)):
        gates(root,records,oracle)


def test_promotion_rejects_selector_copy_that_disagrees(promotion_example):
    root,records,oracle,development=promotion_example
    checks=development["checks_by_design"]
    checks["LORGO"]["severe"]=200
    save_json(root,"selector/promotion_checks.json",checks)
    with pytest.raises(AssertionError):
        gates(root,records,oracle)


def test_promotion_rejects_integer_in_place_of_boolean(promotion_example):
    root,records,oracle,development=promotion_example
    development["checks_by_design"]["LORO"]["all_pass"]=0
    save_json(root,"promotion/DEVELOPMENT_GO_NO_GO.json",development)
    with pytest.raises(ValueError,match="boolean or null"):
        gates(root,records,oracle)


def test_promotion_requires_null_retention_when_oracle_has_no_headroom(promotion_example):
    root,records,oracle,development=promotion_example
    oracle["oracle_loss"]=1.
    for row in development["checks_by_design"].values():
        for h in ("5","10"):
            row["horizons"][h].update(oracle=1.,fraction=None)
            row["checks"][f"h{h}_retention"]=True
    save_json(root,"selector/promotion_checks.json",development["checks_by_design"])
    save_json(root,"promotion/DEVELOPMENT_GO_NO_GO.json",development)
    assert gates(root,records,oracle)=="No-go"
    development["checks_by_design"]["LORO"]["horizons"]["5"]["fraction"]=0.
    save_json(root,"promotion/DEVELOPMENT_GO_NO_GO.json",development)
    with pytest.raises(ValueError,match="boolean or null"):
        gates(root,records,oracle)


@pytest.fixture
def diagnostics_example(tmp_path):
    # Recording a has two pairs, b has one: pooled means must not replace record-equal means.
    specs=[("a",1,dict(N=.3,M=.3,H=.1,F=.5),{"M","H","F"},"H",dict(H=.4,F=.2),dict(H=-.1,F=-.2)),
           ("a",2,dict(N=.2,M=.2,H=.4,F=.1),{"M"},"M",{},{}),
           ("b",1,dict(N=.1,M=.1,H=.4,F=.01),{"M","H"},"H",dict(H=.2),dict(H=.2))]
    decisions,risk,values,physical=[],[],[],[]
    for sequence,pair,losses,admitted,action,point,lower in specs:
        tag=dict(design="LORO",sequence=sequence,pair=pair)
        decisions.append(dict(**tag,policy="constrained",action=action,raw_action=action))
        for candidate in ONLINE:
            loss=losses.get(candidate,.4)
            physical.append(dict(sequence=sequence,pair=pair,action=candidate,loss=loss,valid=1))
            risk.append(dict(**tag,model="logistic",action=candidate,safe=candidate in admitted))
            for horizon in (5,10):
                estimate=point.get(candidate,0.)
                values.append(dict(**tag,horizon=horizon,component="combined",action=candidate,
                    eligible=candidate in admitted,window=True,target=losses["M"]-loss,
                    ridge=estimate,hgb=estimate,motion_bin=estimate,full_rate=estimate,
                    lower=lower.get(candidate,0.)))
    physical=pd.DataFrame(physical).set_index(["sequence","pair","action"])
    record=pd.DataFrame([
        dict(design="LORO",sequence="a",candidate_regret_sel=.05,admission_regret=.05,ranking_regret=0.,
             correction_admitted=.5,point_to_lower_changed=.5,cost_changed=.5,smoothing_changed=0.,
             selected_F=0.,fallback_M=.5,uncosted_raw_loss=.25,point_raw_loss=.15,selected_loss=.15,
             unsafe_dispatched=0.,admitted_severe=.5),
        dict(design="LORO",sequence="b",candidate_regret_sel=.39,admission_regret=.09,ranking_regret=.3,
             correction_admitted=1.,point_to_lower_changed=0.,cost_changed=0.,smoothing_changed=0.,
             selected_F=0.,fallback_M=0.,uncosted_raw_loss=.4,point_raw_loss=.4,selected_loss=.4,
             unsafe_dispatched=1.,admitted_severe=1.)])
    aggregate=pd.DataFrame([dict(design="LORO",candidate_regret_sel=.22,admission_regret=.07,ranking_regret=.15,
        correction_admitted=.75,point_to_lower_changed=.25,cost_changed=.25,smoothing_changed=0.,
        selected_F=0.,fallback_M=.25,uncosted_raw_loss=.325,point_raw_loss=.275,selected_loss=.275,
        unsafe_dispatched=.5,admitted_severe=.75)])
    counts=pd.DataFrame([dict(design="LORO",point_to_lower_changed=1,cost_changed=1,smoothing_changed=0,
                             fallback_M=1,correction_admitted=2,admitted_severe=2)])
    informative=pd.DataFrame([dict(design="LORO",horizon=h,model=model,covered_starts=3,informative_starts=2,
                                  top_correct=1,top_accuracy=.5,realized_value=-.05,best_eligible_value=.1)
                              for h in (5,10) for model in ("ridge","hgb","motion_bin","full_rate")])
    for name,table in (("by_record",record),("record_equal",aggregate),("counts",counts),("informative_choices",informative)):
        save_table(tmp_path,f"diagnostics/{name}.csv",table)
    return tmp_path,pd.DataFrame(decisions),pd.DataFrame(risk),pd.DataFrame(values),physical.loss,physical.valid


def test_diagnostics_rebuilds_gating_ranking_and_equal_record_means(diagnostics_example):
    diagnostics_readback(*diagnostics_example)


@pytest.mark.parametrize("name,field,value",[
    ("by_record","ranking_regret",.02),
    ("record_equal","candidate_regret_sel",.49/3),
    ("counts","admitted_severe",1),
    ("informative_choices","informative_starts",3),
    ("informative_choices","top_correct",2)])
def test_diagnostics_rejects_altered_aggregates(diagnostics_example,name,field,value):
    root=diagnostics_example[0]
    table=pd.read_csv(root/f"diagnostics/{name}.csv")
    table.loc[0,field]=value
    save_table(root,f"diagnostics/{name}.csv",table)
    with pytest.raises(AssertionError):
        diagnostics_readback(*diagnostics_example)


FROZEN_CRLF_SUFFIXES={".bat",".cmd",".ps1"}
FROZEN_TEXT_BLOB=hashlib.sha1(b"blob 13\0first\nsecond\n").hexdigest()
FROZEN_CRLF_PATHS=("build.bat","release/create.cmd","release/publish_private_repo.ps1",
                   "release/PRIVATE_RELEASE_AUDIT.json")


@pytest.mark.parametrize("name",FROZEN_CRLF_PATHS)
@pytest.mark.parametrize("raw",[b"first\nsecond\n",b"first\r\nsecond\r\n"])
def test_frozen_blob_accepts_only_allowed_uniform_checkout_newlines(name,raw):
    check_frozen_blob(name,raw,FROZEN_TEXT_BLOB,FROZEN_CRLF_SUFFIXES)


@pytest.mark.parametrize("name",["docs/protocol.md","tool.py","release/other.json","publish.PS1"])
def test_frozen_blob_does_not_normalize_other_paths(name):
    with pytest.raises(ValueError,match="bytes differ"):
        check_frozen_blob(name,b"first\r\nsecond\r\n",FROZEN_TEXT_BLOB,FROZEN_CRLF_SUFFIXES)


@pytest.mark.parametrize("name",FROZEN_CRLF_PATHS)
def test_frozen_blob_rejects_changed_content_after_allowed_normalization(name):
    with pytest.raises(ValueError,match="bytes differ"):
        check_frozen_blob(name,b"first\r\nchanged\r\n",FROZEN_TEXT_BLOB,FROZEN_CRLF_SUFFIXES)


@pytest.mark.parametrize("name",["release/publish_private_repo.ps1","release/PRIVATE_RELEASE_AUDIT.json"])
@pytest.mark.parametrize("raw",[b"first\r\nsecond\n",b"first\nsecond\r\n",
                                b"first\r\nsecond\r",b"first\rsecond\n"])
def test_frozen_blob_rejects_mixed_or_stray_carriage_returns(name,raw):
    with pytest.raises(ValueError,match="newline mismatch"):
        check_frozen_blob(name,raw,FROZEN_TEXT_BLOB,FROZEN_CRLF_SUFFIXES)


def test_frozen_blob_requires_a_rule_for_script_normalization():
    with pytest.raises(ValueError,match="bytes differ"):
        check_frozen_blob("release/publish_private_repo.ps1",b"first\r\nsecond\r\n",FROZEN_TEXT_BLOB,{".cmd"})
