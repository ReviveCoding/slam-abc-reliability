"""Render development readouts directly from the same tables as the signed receipts."""
from __future__ import annotations

from collections import Counter

import pandas as pd

from ..evaluation.artifacts import write_json


def table(headers, records):
    lines = ["| " + " | ".join(headers) + " |", "| " + " | ".join(["---"] * len(headers)) + " |"]
    lines.extend("| " + " | ".join(map(str, record)) + " |" for record in records)
    return "\n".join(lines)


def write(path, *sections):
    path.write_text("\n\n".join(sections) + "\n", encoding="utf-8", newline="\n")


def write_reports(ctx, tax, trust, candidate, pairs, rows, gaps, objective, freq, summary, decision, folds):
    records = gaps[gaps.dimension == "sequence"]
    means = records.select_dtypes("number").mean()
    def short(name):
        return name.removeprefix("rgbd_dataset_freiburg3_")
    gap_table = table(["Recording", "P100 − T100", "TF − T100", "Balanced − oracle4",
                       "Selected − legal minimum", "Legal − all-action minimum"],
                      [(short(r.group), *(f"{v:.9g}" for v in (
                          r.model_P100_minus_T100, r.branch_TF_minus_T100, r.policy_balanced_minus_oracle4,
                          r.selector_fold_selected_minus_expanded, r.candidate_regret))) for r in records.itertuples()])
    horizons = pd.concat(objective)
    horizons = horizons[(horizons.dimension == "sequence") & (horizons.constraint == "unconstrained")]
    objective_table = table(["Horizon", "Covered windows", "Feasible first-step comparisons",
                             "First-action disagreements", "Mean endpoint gap, record equal"],
                            [(h, g.windows.sum(), g.feasible.sum(), int(g.disagreements.sum()),
                              f"{g.mean_endpoint_gap.mean():.9g}") for h, g in horizons.groupby("horizon")])
    write(ctx / "ANALYSIS.md", "# Canonical candidate and context readback",
          f"The ten sealed recordings supply {candidate['covered']:,} reference-covered pairs out of "
          f"{candidate['scheduled']:,} scheduled pairs. Each covered pair has all 13 candidates. "
          f"All {candidate['invalid']:,} failed candidate rows retain loss 1.0. The recomputation matched "
          f"{candidate['verified_v10_method_rows']:,} available v10 method rows using the original ordered input "
          "hash, reference, pose, inlier count, failure and seed. The blind matrix also permits H, F and frozen "
          "profile checks. Calibration supplies N and the selected mask-LM grid entry.",
          "Online measurements are in `online.csv.gz`. The feature contract enumerates every accepted column. "
          "The pair identifier joins the analysis tables. A recording contributes all its earlier physical steps "
          "to lagged context, including those with missing evaluation references. The regime atlas derives motion "
          "and scene from the recording name and stratifies support using fixed correspondence counts.",
          "## Correction, branch and policy gaps", gap_table,
          "The model comparison holds the baseline initializer, inlier IDs, LM criteria and alpha fixed. "
          "Positive P−T values favor cancellation of the true injected component. Negative values favor the "
          "predicted correction under the pose objective. TF−T100 isolates scheduled reselection at full true "
          "correction. All signed contrasts include invalidity penalties.",
          table(["Fixed alpha", "Mean predicted minus true loss, record equal"],
                [(f"{i / 100:.2f}", f"{means[f'model_P{i}_minus_T{i}']:.12g}") for i in (25, 50, 75, 100)]),
          f"The expanded online menu leaves {means.candidate_regret:.12g} mean pair loss above the minimum "
          f"obtained by adding the five truth-only candidates. The fold-selected rule leaves "
          f"{means.selector_fold_selected_minus_expanded:.12g} above the expanded online minimum. "
          f"The larger component is **{decision['larger_mean_component']} regret** on this canonical "
          "development repeat. These nested minima telescope and include selector mistakes and failures. "
          "They bound headroom within the tested action menus.",
          "## Pair and horizon objectives", objective_table,
          "The pair-greedy and sequence oracles share the frozen N/M/H/F menu. The objective gap subtracts "
          "the sequence-oracle endpoint loss from the composed pair-greedy endpoint loss. H=3 and H=5 "
          "enumerate all feasible paths. H=10 uses a deterministic beam of width 64. Only contiguous "
          "fully referenced windows enter the denominator. A window with no feasible path costs 1.0. "
          "The detailed files retain both unconstrained and severe-constrained outcomes, every start ID, "
          "the expanded pair oracle, and every recording and regime contrast.")

    all_freq = freq[freq.dimension == "all"]
    total = int(all_freq["count"].sum())
    unknown = int(all_freq[all_freq.category == "unclassified"]["count"].sum())
    taxonomy_table = table(["Category", "Severe rows", "Share", "Representative row"],
                           [(r.category, r.count, f"{r.share_of_tail:.2%}", r.representative_row_id or "—")
                            for r in all_freq.itertuples()])
    action_freq = freq[freq.dimension == "action"].drop_duplicates("group")
    record_freq = freq[freq.dimension == "sequence"].drop_duplicates("group")
    write(tax / "ANALYSIS.md", "# Catastrophic-tail taxonomy",
          f"Loss exceeds N loss + 0.001 on {total:,} of {len(rows):,} candidate rows "
          f"({total / len(rows):.2%}). Explicit proxies assign {total - unknown:,} of these rows "
          f"({(total - unknown) / max(total, 1):.2%}). Multiple actions may flag the same physical pair. "
          "An invalid action can fall outside the tail when N also fails.", taxonomy_table,
          "The first matching predicate in the table order determines the category. Invalidity means an absent "
          "estimate. Low support means fewer than 40 correspondences or 16 inliers. Branch swap requires F or TF "
          "to change the scheduled winning hypothesis and move over 0.02 m or 0.015 rad from N. Topology collapse "
          "requires solver-mask or post-fit residual-consensus Jaccard with N below 0.5. Excessive correction "
          "requires the 95th percentile pixel shift above 4 and a 3-pixel crossing fraction above 0.25. "
          "The degeneracy proxy requires baseline Jacobian condition above 200, fewer than three occupied "
          "inlier quadrants or inlier bounding-box coverage below 8%. Remaining severe rows stay unclassified. "
          "Representatives maximize observed loss increase with row ID as a deterministic tiebreak. "
          "These geometry proxies describe co-occurrence and cannot establish a cause.",
          table(["Action", "Severe rows", "Eligible rows"], [(r.group, r.severe_rows, r.candidate_rows)
                                                             for r in action_freq.itertuples()]),
          table(["Recording", "Severe rows", "Eligible rows"], [(short(r.group), r.severe_rows, r.candidate_rows)
                                                                for r in record_freq.itertuples()]))
    performance = table(["Held-out rule", "Severe", "Failures", "Worst record loss", "H=5", "H=10",
                         "Mean pair loss", "Mean ms"],
                        [(r.evaluation, r.severe_pairs, r.failures, f"{r.worst_record_loss:.7g}",
                          f"{r.h5_loss:.7g}", f"{r.h10_loss:.7g}", f"{r.mean_pair_loss:.7g}",
                          f"{1000*r.runtime_s:.3f}") for r in summary.itertuples()])
    choices = Counter(f["selected_rule"] for f in folds)
    write(trust / "ANALYSIS.md", "# Held-out fallback and trust-region ablations",
          f"**{decision['decision']} for confirmatory execution.** The held-out results below cover ten "
          "development recordings at label seed 11 and sampler seed 101. The fold-selected row evaluates "
          f"the joint selection procedure. Its training-fold winners were {', '.join(f'{k} ({v})' for k,v in sorted(choices.items()))}.",
          performance,
          "Each outer fold ranks threshold profiles and rule families on the other nine recordings. "
          "The six ascending criteria are severe count versus N, failure count, worst recording mean loss, "
          "the average of the H=5 and H=10 record-equal endpoint losses, record-equal mean pair loss, and "
          "record-equal mean runtime. Exact ties follow the declared rule and profile order. Each fixed-rule "
          "row uses its own training-selected profile. The fold-selected row applies the overall training "
          "winner to the held-out recording. The results table is descriptive across these held-out predictions.",
          "Applicability rules probe P100 and otherwise return N or M. The maximum-safe-alpha rule tests "
          "P25 through P100 and uses the largest passing alpha, with M as fallback. Guarded F admits a full "
          "RANSAC run only after P100 passes and otherwise chooses M. The checks use finite support, "
          "threshold crossings, residual-mask stability, correction magnitude, baseline conditioning, "
          "baseline motion and fixed-candidate displacement. The three threshold vectors, training "
          "identities and selected profiles are in `folds.json`. Every training score and held-out "
          "pair decision is exported for readback.",
          "Runtime sums measured frontend, schedule, correction, solver and required feature stages once "
          "per pair. A rejected probe still incurs its preparation, solve and context cost. Full and "
          "fallback solves are charged when reached. Offline vectorized rule comparisons and dispatch "
          "are excluded. These measurements depend on the host and the concurrent workload.",
          table(["Canonical promotion check", "Passed"],
                [(k, str(v)) for k, v in decision["canonical_loro_checks"].items()]),
          table(["Horizon", "M endpoint loss", "Selected", "Constrained oracle", "Improvement retained"],
                [(h, f"{v['M']:.9g}", f"{v['selected']:.9g}", f"{v['constrained_oracle']:.9g}",
                  "n/a" if v["fraction"] is None else f"{v['fraction']:.4%}")
                 for h, v in decision["endpoint_retention"].items()]),
          "Promotion also requires the full repeat schedule and leave-one-regime-out evidence. Phase 2 "
          "covers the canonical repeat and leave-one-record-out threshold selection. All ten recordings "
          "remain development-only.")
    write_json(ctx / "GO_NO_GO.json", dict(decision="Go", scope="canonical development readback",
        split_sha256=candidate["split_sha256"], counts=dict(scheduled=len(pairs), covered=int(pairs.reference_valid.sum()),
        candidates=len(rows), frozen_comparisons=candidate["verified_v10_method_rows"]),
        confirmatory_eligible=False))
