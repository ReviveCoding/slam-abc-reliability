"""Physical row schemas and validation shared by publication and offline readback."""
import numpy as np
import pandas as pd

from .candidates import ONLINE
from .head_data import COMPONENTS, HORIZONS
from .risk_heads import MODELS

DESIGNS = ("LORO", "LORGO")
PROMOTION_CHECKS = {"nonnegative_each", "failures_each", "severe_each", "worst_gain_exceeds_H",
                    "gain_concentration", "h5_strict_improvement", "h5_retention",
                    "h10_strict_improvement", "h10_retention"}
POLICIES = ("constrained", "pre_smoothing", "value_only", "simple_regime", "full_use_rate",
            "risk_only", "N", "M", "H", "F", "Balanced", "Gain", "max_safe_partial", "guarded_F",
            "pair_greedy", "pair_oracle")
BASE = ("design", "sequence", "pair")
CONTRACTS = {
    "risk": (("model", "action"), (MODELS, ONLINE), ("covered", "p_severe", "p_invalid", "p_tail", "safe")),
    "value": (("horizon", "component", "action"), (HORIZONS, COMPONENTS, ONLINE),
              ("eligible", "window", "target", "endpoint", "ridge", "hgb", "motion_bin", "full_rate")),
    "selector": (("policy",), (POLICIES,), ("action", "loss", "valid", "severe", "measured_geometry_s")),
}
STATUSES = {"risk": ["evaluated"], "value": ["fitted", "empty_safe_fit", "identity"],
            "selector": ["evaluated"], "regime": ["evaluated"], "promotion": ["Go", "No-go"],
            "execution": ["evaluated", "ineligible", "pending"], "audit": ["verified"]}


def check_table(kind, frame, meta):
    fields, levels, columns = CONTRACTS[kind]
    key = [*BASE, *fields]
    if not set(key).union(columns).issubset(frame.columns) or frame.duplicated(key).any():
        raise ValueError(f"{kind} schema or duplicate key")
    expected = len(meta) * len(DESIGNS) * int(np.prod([len(v) for v in levels]))
    if len(frame) != expected or set(frame.design) != set(DESIGNS):
        raise ValueError(f"{kind} scheduled denominator")
    expected_index = meta.set_index(["sequence", "pair"], verify_integrity=True).index
    indices = pd.MultiIndex.from_frame(frame[["sequence", "pair"]])
    if not indices.isin(expected_index).all():
        raise ValueError("unknown physical key")
    for field, options in zip(fields, levels, strict=True):
        if set(frame[field]) != set(options):
            raise ValueError(f"{kind} unexpected {field}")
    if "action" in frame and not set(frame.action.dropna()) <= {*ONLINE, ""}:
        raise ValueError("denied action")


def decisions_document(checks):
    passed = set(checks) == set(DESIGNS) and all(
        set(v.get("checks",{})) == PROMOTION_CHECKS and all(flag is True for flag in v["checks"].values())
        and v.get("all_pass") is True for v in checks.values())
    shared = dict(schema="slam-abc-v11-promotion-1", evidence_role="development_only")
    dev = dict(**shared, stage="development", executed=True, status="evaluated", checks_by_design=checks,
               schedule="canonical 11/101", decision="Go" if passed else "No-go")
    def blocked(stage, prerequisite, eligible=False):
        return dict(**shared, stage=stage, prerequisite=prerequisite, eligible=eligible, executed=False,
                    status="pending" if eligible else "ineligible", decision="Go" if eligible else "No-go")
    return {"DEVELOPMENT": dev, "FULL_REPEAT": blocked("full_repeat", "all canonical LORO and LORGO checks", passed),
            "CONFIRMATORY": dict(**blocked("confirmatory", "all canonical and six-repeat development checks"),
                                 archives_searched=0, records_sealed=0, runs=0),
            "DOWNSTREAM": dict(**blocked("downstream", "confirmatory accuracy and risk"),
                               stages=[blocked("efficiency", "confirmatory accuracy and risk"),
                                       blocked("local_BA", "confirmatory pairwise and trajectory gates"),
                                       blocked("ORB_SLAM", "local_BA passes")])}
