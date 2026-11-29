"""Enumerate reference-aware denominators and summarize the offline oracles."""
from __future__ import annotations

import numpy as np
import pandas as pd

from .oracles import (ACTIONS, METHODS, ROLE, fixed_path_losses, pair_oracle,
                      sequence_oracle, severe)


def pair_diagnostics(evidence):
    table = evidence.keys.copy()
    table.insert(0, "evidence_role", ROLE)
    covered = table.reference_valid.to_numpy()
    for j, name in enumerate(METHODS):
        table[f"{name}_loss"] = np.where(covered, evidence.losses[:, j], np.nan)
        table[f"{name}_failure_reason"] = evidence.reasons[:, j]
    table[["Balanced_mode", "Gain_mode"]] = evidence.modes
    best = pair_oracle(evidence.losses[:, :4])
    idx = np.arange(len(best))
    table["oracle_action"] = np.where(covered, np.asarray(ACTIONS)[best], "")
    table["oracle_loss"] = np.where(covered, evidence.losses[idx, best], np.nan)
    table["oracle_failure_reason"] = np.where(covered, evidence.reasons[idx, best], "")
    for name in ("Balanced", "Gain"):
        table[f"{name}_regret"] = table[f"{name}_loss"] - table.oracle_loss

    records = []
    for sequence, group in table.groupby("sequence", sort=True):
        scored = group[group.reference_valid]
        physical = scored.groupby("pair").mean(numeric_only=True)
        baseline = physical.N_loss
        for name in (*METHODS, "oracle"):
            loss = physical[f"{name}_loss"]
            records.append({
                "evidence_role": ROLE, "sequence": sequence, "method": name,
                "scheduled_pair_repeats": len(group), "scored_pair_repeats": len(scored),
                "physical_pairs": len(physical), "mean_loss": loss.mean(),
                "gain_vs_N": (baseline - loss).sum() / max(baseline.sum(), 1e-30),
                "mean_regret_to_pair_oracle": (loss - physical.oracle_loss).mean(),
                "severe_physical_pairs": int(severe(loss, baseline).sum()),
                "failed_estimates": int(scored[f"{name}_failure_reason"].ne("").sum()),
            })
    return table, pd.DataFrame(records)


FIXED_PATHS = (*METHODS, "pair_greedy")


def window_diagnostics(evidence, protocol):
    label, sampler = protocol["canonical_repeat"]
    canonical = evidence.keys.query("label_seed == @label and sampler_seed == @sampler")
    spec = protocol["horizons"]
    rows = []
    for sequence, group in canonical.groupby("sequence", sort=True):
        indices = group.sort_values("pair").index.to_numpy()
        pairs = evidence.keys.pair.to_numpy()[indices]
        if np.any(np.diff(pairs) != 1):
            raise ValueError("canonical window schedule has a gap")
        poses, refs = evidence.poses[indices], evidence.references[indices]
        covered = group.sort_values("pair").reference_valid.to_numpy()
        losses = evidence.losses[indices, :4]
        best = pair_oracle(losses)
        greedy = poses[np.arange(len(poses)), best]
        fixed = np.concatenate((poses, greedy[:, None]), axis=1)
        admissible = ~severe(losses, losses[:, :1])
        for horizon in [*spec["exact"], spec["beam"]]:
            width = spec["beam_width"] if horizon == spec["beam"] else None
            for start in range(len(indices) - horizon + 1):
                window = slice(start, start + horizon)
                valid_ref = covered[window].all()
                row = {
                    "evidence_role": ROLE, "sequence": sequence, "label_seed": label,
                    "sampler_seed": sampler, "start_pair": pairs[start], "end_pair": pairs[start+horizon-1],
                    "horizon": horizon, "search": "exact" if width is None else f"beam_{width}",
                    "pair_first_action": ACTIONS[best[start]] if covered[start] else "",
                }
                scores = (fixed_path_losses(fixed[window], refs[window]) if valid_ref
                          else np.full(len(FIXED_PATHS), np.nan))
                row.update({f"{name}_loss": score for name, score in zip(FIXED_PATHS, scores, strict=True)})
                for constraint in protocol["sequence_constraints"]:
                    result = None
                    if valid_ref:
                        allowed = (admissible[window] if constraint == "no_severe_pair_vs_N"
                                   else np.ones((horizon, len(ACTIONS)), dtype=bool))
                        result = sequence_oracle(poses[window, :4], refs[window], allowed, beam_width=width)
                    path = result.path if result else ""
                    severe_steps = None
                    if path:
                        severe_steps = sum(not admissible[start+i, ACTIONS.index(action)]
                                           for i, action in enumerate(path))
                    rows.append({
                        **row, "constraint": constraint,
                        "status": result.status if result else "missing_reference",
                        "oracle_path": path, "first_action": path[:1],
                        "first_disagrees": int(path[0] != row["pair_first_action"]) if path else None,
                        "severe_steps": severe_steps, "oracle_loss": result.loss if result else None,
                    })
    return pd.DataFrame(rows)


def summarize_windows(windows):
    rows = []
    for (seq, h, rule), group in windows.groupby(["sequence", "horizon", "constraint"]):
        feasible = group.status == "feasible"
        rows.append({
            "evidence_role": ROLE, "sequence": seq, "horizon": h, "constraint": rule,
            "scheduled_windows": len(group),
            "scored_windows": int(group.oracle_loss.count()),
            "feasible_windows": int(feasible.sum()),
            "no_feasible_path": int(group.status.eq("no_feasible_path").sum()),
            "first_disagreements": int(group.first_disagrees.sum()),
            "disagreement_rate_feasible": group.first_disagrees.mean(),
            "feasible_paths_with_severe_step": int(group.severe_steps.gt(0).sum()),
            **{f"{name}_mean_loss": group[f"{name}_loss"].mean() for name in (*FIXED_PATHS, "oracle")},
        })
    return pd.DataFrame(rows)


def overall_summary(pairs, pair_records, window_records):
    pair_metrics = []
    for name, group in pair_records.groupby("method"):
        pair_metrics.append({
            "method": name, "mean_loss": group.mean_loss.mean(),
            "mean_gain_vs_N": group.gain_vs_N.mean(), "worst_gain_vs_N": group.gain_vs_N.min(),
            "mean_regret_to_pair_oracle": group.mean_regret_to_pair_oracle.mean(),
            "severe_physical_pairs": int(group.severe_physical_pairs.sum()),
            "failed_estimates": int(group.failed_estimates.sum()),
        })
    window_metrics = []
    for (h, rule), group in window_records.groupby(["horizon", "constraint"]):
        totals = ["scheduled_windows", "scored_windows", "feasible_windows", "no_feasible_path",
                  "first_disagreements", "feasible_paths_with_severe_step"]
        window_metrics.append({
            "horizon": int(h), "constraint": rule,
            **{col: int(group[col].sum()) for col in totals},
            "record_equal_disagreement_rate_feasible": group.disagreement_rate_feasible.mean(),
            **{col: group[col].mean() for col in group if col.endswith("_mean_loss")},
        })
    counts = pairs.loc[pairs.reference_valid, "oracle_action"].value_counts()
    return {
        "scheduled_pair_repeats": len(pairs), "scored_pair_repeats": int(pairs.reference_valid.sum()),
        "scored_physical_pairs": int(pair_records.query("method == 'N'").physical_pairs.sum()),
        "pair_oracle_action_counts": {k: int(counts.get(k, 0)) for k in ACTIONS},
        "pair_metrics": pair_metrics, "window_metrics": window_metrics,
    }
