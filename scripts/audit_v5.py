#!/usr/bin/env python3
from __future__ import annotations

import hashlib
import json
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
RES = ROOT / "results"
OUT = RES / "v5_audits"
OUT.mkdir(parents=True, exist_ok=True)

checks: list[dict] = []

def add(name: str, ok: bool, observed=None, expected=None, note: str | None = None):
    checks.append({"name": name, "ok": bool(ok), "observed": observed, "expected": expected, "note": note})

# C: independently rebuild per-record/method summaries from raw rows.
c_rows = pd.read_csv(RES / "v5_c" / "evaluation_rows_all.csv")
c_summary = pd.read_csv(RES / "v5_c" / "evaluation_summary_all.csv")
add("c_raw_rows_nonempty", len(c_rows) > 0, len(c_rows), ">0")
add("c_six_records", c_rows.sequence.nunique() == 6, int(c_rows.sequence.nunique()), 6)
add("c_methods_18", c_rows.method.nunique() == 18, int(c_rows.method.nunique()), 18)

for (seq, method), g in c_rows.groupby(["sequence", "method"], sort=True):
    s = c_summary[(c_summary.sequence == seq) & (c_summary.method == method)]
    add(f"c_summary_row_exists:{seq}:{method}", len(s) == 1, len(s), 1)
    if len(s) != 1:
        continue
    s = s.iloc[0]
    valid = g.reference_valid.astype(bool)
    gv = g[valid].copy()
    rows = len(g)
    valid_rows = len(gv)
    # Saved summaries assign loss 1 to estimator failure while retaining reference-valid rows.
    key_cols = ["sequence", "pair", "label_seed", "sampler_seed"]
    b = c_rows[(c_rows.sequence == seq) & (c_rows.method == "no_correction")][key_cols + ["pose_loss"]].rename(columns={"pose_loss": "base_pose_loss"})
    gv = gv.merge(b, on=key_cols, how="left", validate="many_to_one")
    gv["eff_loss"] = gv.pose_loss.fillna(1.0)
    gv["eff_base"] = gv.base_pose_loss.fillna(1.0)
    gv["gain_recomputed"] = gv.eff_base - gv.eff_loss
    mean_loss = float(gv.eff_loss.mean()) if valid_rows else np.nan
    harm = float((gv.gain_recomputed < -1e-12).mean()) if valid_rows else np.nan
    severe = float((gv.gain_recomputed < -0.001).mean()) if valid_rows else np.nan
    acted = gv.alpha > 0
    action = float(acted.mean()) if valid_rows else np.nan
    conditional = float((gv.loc[acted, "gain_recomputed"] < -1e-12).mean()) if acted.any() else np.nan
    trans = float(np.sqrt(np.nanmean(gv.translation_error_m.astype(float) ** 2))) if valid_rows else np.nan
    rot = float(np.sqrt(np.nanmean(gv.rotation_error_deg.astype(float) ** 2))) if valid_rows else np.nan
    def close(a, b, atol=1e-12, rtol=1e-8):
        return (pd.isna(a) and pd.isna(b)) or bool(np.isclose(a, b, atol=atol, rtol=rtol))
    add(f"c_rows:{seq}:{method}", rows == int(s.rows), rows, int(s.rows))
    add(f"c_valid:{seq}:{method}", valid_rows == int(s.valid_reference_rows), valid_rows, int(s.valid_reference_rows))
    add(f"c_mean_loss:{seq}:{method}", close(mean_loss, float(s.mean_loss)), mean_loss, float(s.mean_loss))
    add(f"c_harm:{seq}:{method}", close(harm, float(s.harm_fraction)), harm, float(s.harm_fraction))
    add(f"c_severe:{seq}:{method}", close(severe, float(s.severe_harm_fraction)), severe, float(s.severe_harm_fraction))
    add(f"c_action:{seq}:{method}", close(action, float(s.action_fraction)), action, float(s.action_fraction))
    add(f"c_cond_harm:{seq}:{method}", close(conditional, float(s.conditional_harm)), conditional, float(s.conditional_harm))
    add(f"c_trans_rmse:{seq}:{method}", close(trans, float(s.translation_rmse_m)), trans, float(s.translation_rmse_m))
    add(f"c_rot_rmse:{seq}:{method}", close(rot, float(s.rotation_rmse_deg)), rot, float(s.rotation_rmse_deg))

# Verify physical-pair aggregate for the v5 reliability candidate.
valid = c_rows[c_rows.reference_valid].copy()
pair = valid.groupby(["sequence", "pair", "method"], as_index=False).agg(
    loss=("pose_loss", "mean"), seconds=("seconds", "mean"), calls=("pnp_equivalent_calls", "mean")
)
base = pair[pair.method == "no_correction"][["sequence", "pair", "loss"]].rename(columns={"loss": "baseline_loss"})
pair = pair.merge(base, on=["sequence", "pair"], how="inner")
pair["gain"] = pair.baseline_loss - pair.loss
cand = pair[pair.method == "hyst_i3_o4_a0.5"].copy()
record = cand.groupby("sequence", as_index=False).apply(
    lambda x: pd.Series({
        "gain_fraction": x.gain.sum() / x.baseline_loss.sum(),
        "harm_fraction": (x.gain < 0).mean(),
        "severe_fraction": (x.gain < -0.001).mean(),
        "seconds": x.seconds.mean(),
        "calls": x.calls.mean(),
    }), include_groups=False
)
add("c_candidate_six_records", len(record) == 6, len(record), 6)
add("c_candidate_all_positive", bool((record.gain_fraction > 0).all()), record.gain_fraction.tolist(), "all > 0")
add("c_candidate_no_pair_severe", bool((record.severe_fraction == 0).all()), record.severe_fraction.tolist(), "all 0")
add("c_candidate_one_pnp_equiv", bool(np.allclose(record.calls, 1.0)), record.calls.tolist(), "all 1")

# A: independently aggregate LORO rows to summary.
a_rows = pd.read_csv(RES / "v5_a" / "loro_results.csv")
a_summary = pd.read_csv(RES / "v5_a" / "summary.csv")
add("a_six_records", a_rows.heldout_record.nunique() == 6, int(a_rows.heldout_record.nunique()), 6)
for (model, policy), g in a_rows.groupby(["model", "policy"], sort=True):
    s = a_summary[(a_summary.model == model) & (a_summary.policy == policy)]
    add(f"a_summary_exists:{model}:{policy}", len(s) == 1, len(s), 1)
    if len(s) != 1:
        continue
    s = s.iloc[0]
    vals = {
        "record_equal_gain": g.gain_fraction.mean(),
        "record_median_gain": g.gain_fraction.median(),
        "worst_record_gain": g.gain_fraction.min(),
        "record_equal_harm": g.overall_harm.mean(),
        "record_equal_action": g.action_fraction.mean(),
        "record_equal_regret": g.regret_fraction.mean(),
        "records": len(g),
    }
    for k, v in vals.items():
        exp = getattr(s, k)
        ok = (int(v) == int(exp)) if k == "records" else np.isclose(v, exp, atol=1e-12, rtol=1e-8)
        add(f"a_{k}:{model}:{policy}", bool(ok), float(v) if k != "records" else int(v), float(exp) if k != "records" else int(exp))

# B: rebuild collection totals and guarded summary.
b_files = sorted((RES / "v5_b").glob("*_labels.csv"))
b = pd.concat([pd.read_csv(p) for p in b_files], ignore_index=True)
b_saved = json.loads((RES / "v5_b" / "summary.json").read_text())
add("b_total_rows", len(b) == int(b_saved["rows"]), len(b), int(b_saved["rows"]))
add("b_six_records", b.tag.nunique() == 6, int(b.tag.nunique()), 6)
add("b_positive_count", int((b.delta_qualified_seconds > .05).sum()) == int(b_saved["positive_U"]), int((b.delta_qualified_seconds > .05).sum()), int(b_saved["positive_U"]))
add("b_negative_count", int((b.delta_qualified_seconds < -.05).sum()) == int(b_saved["negative_U"]), int((b.delta_qualified_seconds < -.05).sum()), int(b_saved["negative_U"]))
add("b_failure_effect_count", int((b.delta_failure_seconds.abs() > 1e-9).sum()) == int(b_saved["failure_effect"]), int((b.delta_failure_seconds.abs() > 1e-9).sum()), int(b_saved["failure_effect"]))

b_guard = pd.read_csv(RES / "v5_b" / "guarded_loro_results.csv")
b_guard_summary = pd.read_csv(RES / "v5_b" / "guarded_summary.csv")
for keys, g in b_guard.groupby(["family", "gamma", "guard"], sort=True):
    family, gamma, guard = keys
    s = b_guard_summary[(b_guard_summary.family == family) & np.isclose(b_guard_summary.gamma, gamma) & (b_guard_summary.guard == guard)]
    add(f"b_guard_summary_exists:{family}:{gamma}:{guard}", len(s) == 1, len(s), 1)
    if len(s) != 1:
        continue
    s = s.iloc[0]
    vals = {
        "records": len(g),
        "actions": int(g.action_checkpoint.notna().sum()),
        "mean_U": g.actual_U.mean(),
        "positive": int((g.actual_U > .05).sum()),
        "negative": int((g.actual_U < -.05).sum()),
        "failure_increase": int((g.actual_failure > 1e-9).sum()),
        "mean_wait_adv": g.actual_wait_difference.mean(),
    }
    for k, v in vals.items():
        exp = getattr(s, k)
        ok = int(v) == int(exp) if k in {"records", "actions", "positive", "negative", "failure_increase"} else np.isclose(v, exp, atol=1e-12, rtol=1e-8)
        add(f"b_{k}:{family}:{gamma}:{guard}", bool(ok), float(v) if k not in {"records", "actions", "positive", "negative", "failure_increase"} else int(v), float(exp) if k not in {"records", "actions", "positive", "negative", "failure_increase"} else int(exp))

# Source hashes for v5 code and experiments.
files = [
    ROOT / "slam_reliability" / "c_v5.py",
    ROOT / "experiments" / "run_c_v5.py",
    ROOT / "experiments" / "run_c_v5_cached_eval.py",
    ROOT / "experiments" / "run_a_v5_selector.py",
    ROOT / "experiments" / "run_b_v5_active.py",
    ROOT / "experiments" / "analyze_b_v5_guarded.py",
    ROOT / "tests" / "test_c_v5.py",
]
hashes = {}
for p in files:
    ok = p.exists()
    add(f"source_exists:{p.relative_to(ROOT)}", ok, ok, True)
    if ok:
        hashes[str(p.relative_to(ROOT))] = hashlib.sha256(p.read_bytes()).hexdigest()

failed = [x for x in checks if not x["ok"]]
summary = {
    "checks": len(checks),
    "passed": len(checks) - len(failed),
    "failed": len(failed),
    "source_sha256": hashes,
    "candidate_record_metrics": record.to_dict(orient="records"),
    "failures": failed,
}
(OUT / "v5_independent_audit.json").write_text(json.dumps(summary, indent=2, sort_keys=True) + "\n")
pd.DataFrame(checks).to_csv(OUT / "v5_independent_audit_checks.csv", index=False)
print(json.dumps({k: summary[k] for k in ("checks", "passed", "failed")}, indent=2))
if failed:
    raise SystemExit(1)
