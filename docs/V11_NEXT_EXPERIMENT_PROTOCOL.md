# SLAM-ABC follow-up protocol: unsafe admission and action ranking

Status: design complete; implementation and execution have not started.

This document specifies the next development study after the v11 canonical No-go. It records hypotheses, comparisons, data roles, bounded model search, evaluation and stopping rules. It does not change the v11 protocol, predictions, thresholds, promotion verdicts or released results.

## 1. Evidence motivating the study

The v11 constrained selector produced 15 severe pairs in LORO and 17 in LORGO while M produced zero. The primary logistic gate admitted 55 unsafe action opportunities among 17,747 admissions in LORO and 54 among 17,423 in LORGO. Severe-action rejection recall was 61.27% and 61.97%, respectively.

The v11 learned value heads did not outperform both motion-bin and historical Full-use baselines on the H5/H10 first-action objectives. Record-equal gate regret and ranking regret were 0.00010241776 and 0.00009313359 for LORO, and 0.00010732265 and 0.00008944007 for LORGO. Both mechanisms therefore require separate tests.

The v11 canonical screen retained 30.56%/35.13% of the constrained-oracle H5/H10 improvement in LORO and 31.12%/37.52% in LORGO. The frozen promotion requirement remains 80% at each horizon.

Sources: [risk results](../results/v11_validity_risk_value/risk/ANALYSIS.md), [value results](../results/v11_validity_risk_value/value/ANALYSIS.md), [regret decomposition](../results/v11_validity_risk_value/diagnostics/record_equal.csv), [development decision](../results/v11_validity_risk_value/promotion/DEVELOPMENT_GO_NO_GO.json).

## 2. Scope and immutable inputs

Use a new experiment branch, proposed name `exp/v12-safe-admission-ranking`, and new output namespace `results/v12_safe_admission_ranking/`. The names are reservations in this design; this document does not assert that either has been created.

Pin the final audited v11 commit, final-audit digest, environment lock, candidate/context bundle digests, original recording IDs, raw-data receipts and all fold membership before fitting. Store the resolved pins in the future run's protocol receipt. Preserve the entire v11 result tree and its initial and final audits. Never overwrite a v11 artifact to insert follow-up results.

The ten existing recordings have already been inspected during development. Every result from them is retrospective, exploratory development evidence, including outer-fold results. Fold-local training prevents direct computational leakage; it does not turn previously inspected recordings into new independent blind evidence.

Use the v11 canonical candidate table for label seed 11 and sampler seed 101. Reuse legal actions N, M, P25, P50, P75, P100, H and F with their frozen poses, masks, failure penalties and measured costs. T/TF actions and reference poses remain offline labels or diagnostics. New geometry, added datasets and different candidate generators are outside this first study.

Carry all 2,390 scheduled steps through causal state. Evaluate 2,381 reference-covered pairs. Preserve every missing-reference flag and every failed estimate. Use the same chronological transform composition, H3/H5/H10 windows and H10 width-64 oracle. Do not truncate histories to successful or covered steps.

## 3. Hypotheses

| ID | Hypothesis | Direct comparison | Required evidence |
| --- | --- | --- | --- |
| H1 | A grouped risk model with an upper loss-increase estimate rejects harmful actions missed by the v11 probability gate | A2 vs A0; A4 vs A3 | Lower unsafe-admission counts and no severe-harm increase on any recording |
| H2 | The ranking package improves decisions, and the preference term adds benefit beyond the same model fitted to point values | A3 vs A0 and A4 vs A2 for package effects; A3 vs C3 and A4 vs C4 for preference effects | Lower admitted-set ranking regret and lower first-action endpoint loss in the designated matched comparisons |
| H3 | The two changes retain complementary benefit | A4 vs A0, A2 and A3 | Original development gates pass; component effects are reported separately |
| H4 | Lower estimates, cost conversion and smoothing materially influence the choice | D0, D1 and D2 vs A4 | Paired action changes, severe counts and endpoint losses; diagnostic use only |

A failed hypothesis is a valid study result. Do not replace the primary hypothesis, swap the comparator or redefine the failure threshold after reading the outer results.

## 4. Data partition and fitting rules

Retain the exact 15 outer folds from v11: ten leave-one-record-out folds and five leave-one-motion-group-out folds. For each outer fold, retain its test group. Sort the other recording IDs by SHA-256 of UTF-8 `110101/<ID>`; use the first two recordings for calibration, the next two for tuning and the remainder for fitting.

Use only the v11 online feature allowlist, missing indicators, declared action identity and the declared correction strength. Fit imputation, scaling and all target scales on fitting records only. Give each fitting recording equal total weight. Keep calibration and tuning recording weights equal at their respective stages.

The exact base inputs are `correspondences`, `depth_median_m`, `depth_p10_m`, `depth_p90_m`, `flow_median_px`, `baseline_jac_condition`, `baseline_motion_m`, `baseline_motion_rad` and `previous_motion_m`. Define u as log(1 + correspondences), c as log(1 + baseline_jac_condition), m as baseline_motion_m, r as baseline_motion_rad and d as depth_p90_m minus depth_p10_m. The fixed interaction list is u·c, u·m, c·m, d·m, α·u, α·c, α·m, α·r and α·d, where α is 0 for N/M, 0.25/0.50/0.75/1.00 for P25/P50/P75/P100, 0.50 for H and 1.00 for F. Action identity distinguishes equal-strength methods. Compute these quantities from pre-reference context, propagate missing inputs and fit all scaling on fitting records. Do not add sequence IDs, pair indices, reference-derived geometry, observed losses, future availability, candidate success labels or post-dispatch information to features.

Calibration may estimate probability mapping and prediction residual allowances. Tuning may choose among the finite settings in Section 8 and determine a fold's nominated policy. Outer test labels are used only after the nomination is written and hashed. No fold-specific setting may be changed after its outer result is seen.

All ten outer results may be reported together for exploratory comparison. Choosing one method from their aggregate performance requires a new freeze before any genuinely new confirmatory recording is accessed.

## 5. Admission change

Use a shared action-conditional model to estimate severe harm and invalidity separately. The severe label remains candidate loss greater than N loss plus 0.001. Invalidity remains the recorded candidate estimator failure. A third head estimates the 95th conditional quantile of signed candidate loss minus N loss.

Start from regularized linear predictors over the fixed features and action interactions. Use logistic loss for binary events and pinball loss for the conditional quantile. Initial record weights are equal. At each of at most 50 optimization passes, update record weights with an exponentiated-gradient step of 0.1 using that record's average fitting loss. Project record weights to sum one, with each record between 0.2 and 2 times its initial equal weight. Record the weights at each pass. This makes worst-record emphasis explicit and inspectable.

Compare severe-positive loss weights 1 and 4. The severe weight is selected using tuning records; invalidity and quantile loss use weight 1. Fix L2 strength at 10 and model seed at 110101. A nonconverged fit is reported and cannot be silently replaced with another optimizer or setting.

Use the v11 sigmoid probability calibration and smoothed single-class fallback on the separate calibration records. Retain the v11 fixed probability bins and budget grid 0.02, 0.05, 0.10, 0.20. For the upper loss estimate, calculate the 95th percentile of positive underprediction residuals separately on each calibration recording and add the larger of the two allowances. A recording with no eligible support makes this estimate unavailable. An unavailable estimate excludes the action.

A learned action is admitted only when it satisfies the frozen v11 applicability requirements, its severe/invalidity upper probability satisfies the selected budget, and its calibrated upper signed loss increase is at most 0.001. M remains the unconditional zero-score fallback. These are empirical development rules. Two correlated calibration recordings do not support a formal distribution-free safety guarantee.

Select each action's probability budget on tuning records with the v11 ordering: minimize accepted unsafe mass, then missed severe fraction, then maximize coverage, then choose the smaller budget. Do not use a held-out severe event to alter a budget.

## 6. Ranking change

Keep the v11 first-action target: apply action a once, then M for the rest of the H5 or H10 window, and measure improvement relative to all-M. Train independent H5 and H10 score functions. M has exactly zero relative score.

The new score has two terms in its objective. A pairwise logistic term, multiplied by preference coefficient 1, favors the action with larger observed value, with preference weight equal to the absolute value difference clipped at the fitting-record 99th percentile. A squared-error anchor keeps the scores in the original combined-loss units. Pairs tied within 1e-12 contribute zero preference loss and still contribute to the anchor. Invalid combined paths retain loss 1.0; component contrasts require valid endpoints.

Set the anchor weight to 0.1 or 1.0, selected on tuning records. Use fitting-only scaling for value differences, fixed L2 strength 10, model seed 110101 and at most 200 optimization iterations. Fit all legal action labels on covered fitting windows; apply the risk mask at dispatch. This avoids making the new ranker's fitting population depend on an in-sample safety prediction. A3 vs A0 and A4 vs A2 therefore estimate the full ranking-package change, including the fitting population, and cannot alone identify the preference term's effect.

Fit a population-matched point-value control with preference coefficient 0. Keep the score architecture, feature/interactions, all-legal fitting rows, action order, target scaling, anchor weight, L2 strength, optimizer/iteration limit, initialization and M-zero constraint identical to the coefficient-1 model. Use identical calibration records and eligible action-window support and the same residual-allowance procedure, recalculating its numerical allowance from each model's own predictions. Invalid paths and ties receive the same treatment. At evaluation, pair each control with the selected ranking setting and the same gate, cost conversion and hysteresis of its associated A3 or A4 arm. Do not tune the control independently. Only these matched contrasts may support a preference-objective attribution.

On calibration records, estimate the positive part of the record-balanced 80th percentile of score minus observed value, as in v11. Subtract that allowance from the point score. No calibration support makes that action unavailable. Combine H5/H10 lower scores with equal weights, apply measured incremental cost, keep M at zero and use the existing causal tie-breaking and hysteresis.

Evaluate both the first-action objective and the actual chronological dispatch trajectory. A first-action rank improvement alone does not establish rolling-policy improvement.

## 7. Fixed experiment matrix

| Arm | Admission | Ranking | Role |
| --- | --- | --- | --- |
| A0 | Frozen v11 logistic gate | Frozen v11 ridge and residual allowance | Primary unchanged reference |
| A1 | Frozen maximum safe partial rule | Frozen rule | Safety and simple-policy reference |
| A2 | New grouped admission | Frozen v11 ridge and residual allowance | Admission-only change |
| A3 | Frozen v11 logistic gate | New preference-weighted ranking | Ranking-only change |
| A4 | New grouped admission | New preference-weighted ranking | Joint candidate |
| C3 | A3's frozen v11 gate | Matched new point-value model, preference coefficient 0 | Attribution control for A3 |
| C4 | A4's selected new gate | Matched new point-value model, preference coefficient 0 | Attribution control for A4 |
| D0 | A4 | A4 with cost conversion zero | Diagnostic cost ablation |
| D1 | A4 | A4 without hysteresis | Diagnostic temporal ablation |
| D2 | A4 | A4 using point scores | Diagnostic residual-allowance ablation |

C3/C4 and D0–D2 are fixed diagnostic contrasts and are not additional policy candidates for tuning or promotion. C3/C4 inherit their corresponding A3/A4 setting after tuning; their outer outcomes cannot change any nomination. Their harms and losses must be reported even when poor. Keep fixed N/M/H/F, frozen Balanced/Gain, motion-bin, historical Full-use, legal-pair oracle and admitted-pair oracle as comparison rows. Reuse their frozen outputs where the input contract is identical.

For each A2–A4 arm, write the setting chosen from tuning records before scoring the outer group. For a future nomination among A0–A4, use only tuning-record outcomes with this lexicographic order: minimize severe count, then failures, then the number of negative-gain records; maximize worst-record gain; minimize the equal-weight mean of H5 and H10 losses, then mean pair loss, then measured cost; finally choose the alphabetically first arm ID. Compute losses and gains with equal recording weights and retain the original strict severe threshold. Preserve every arm's outer result.

## 8. Search and compute budget

The complete learned search is two severe-positive weights, two ranking-anchor weights and two cost conversions from v11, 0.0001 and 0.001 loss units per second. This is at most eight joint settings per outer fold. Action-specific probability budgets follow the single fixed tuning procedure in Section 5; their grid is not an additional Cartesian policy search. Share fitted predictions across all arms and settings; do not refit identical models.

Across 15 outer folds, the upper limit is 90 shared admission-head fits (two weight settings, three targets, 15 folds) and 60 preference-ranking fits (two anchor weights, two horizons, 15 folds). The coefficient-0 attribution controls add at most 60 point-value fits on the same two anchor weights, two horizons and 15 folds; share those predictions between C3 and C4. Total new fits are therefore bounded at 210. The two additional reported control arms add no selectable policy candidates: A0–A4 and the eight learned joint settings per fold remain unchanged. A reused quantile fit may reduce the actual count. Reusing frozen baselines does not count as a new fit.

Use one numerical CPU worker and numerical thread limits of one. No GPU is required for this cached-candidate study. Set a four-hour wall-time budget and a 4 GiB process-memory ceiling. Record peak resident memory, elapsed time, fit counts and exit status. Stop on a contract violation, missing input, nonfinite objective, memory-limit breach or time-limit breach. Preserve partial outputs with an incomplete status; never label a truncated run as a complete comparison.

Before full development execution, run one deterministic shape/partition/replay smoke check with existing cached rows. Its purpose is implementation correctness and resource estimation, not hyperparameter selection. If the declared budget cannot accommodate the fixed design, report the measured limitation and revise the compute plan before executing the outer evaluation. Do not drop difficult recordings to fit the budget.

## 9. Metrics and unchanged development gates

Report pair denominators, estimator failures, severe harm, record-equal absolute loss, per-record normalized gain, median/worst gain, maximum positive-gain share, action usage and fallback rate. Keep the two gain aggregations distinct.

For admission, report each event's count, allowed/rejected denominators, unsafe admissions, severe rejection recall and risk calibration by action, recording and motion. For ranking, report admitted-set regret, informative-start top accuracy, first-action endpoint loss and actual dispatched H3/H5/H10 endpoints. Report admission and ranking regret additively on the same physical pairs.

All nine v11 gates remain mandatory separately for LORO and LORGO: nonnegative gain on every recording; severe harm and failure rates no greater than M on every recording; worst gain strictly better than H; no recording contributing more than half the positive gains; strict H5 and H10 improvement over M; and at least 80% of the fixed constrained-oracle improvement at both horizons when that oracle improves on M. No tolerance, denominator or primary metric is relaxed.

In addition to reporting those gates, attribute a component improvement only if its designated contrast reduces the corresponding regret and does not increase severe harm on any recording. A learned ranking claim also requires lower H5 and H10 first-action endpoint loss than both fixed simple value baselines. Attribute benefit specifically to preference weighting only when the corresponding A3 vs C3 and A4 vs C4 matched comparisons support it; otherwise describe the result as a ranking-package effect or an inconclusive component test. These are attribution checks, not substitutes for the original policy gates.

Use recordings as the inferential unit. Report paired recording deltas and exact sign/permutation diagnostics where applicable. Any bootstrap must resample recordings, preserving their complete trajectories and correlated frames. With ten reused development recordings, intervals and p-values are exploratory and cannot establish confirmatory significance.

## 10. Repeats, confirmation and downstream prerequisites

Only a candidate satisfying every canonical gate in both outer designs is eligible for the original six-repeat schedule. The `label_seeds`, `sampler_seeds` and `canonical_repeat` fields of [protocol_v11.json](../protocol_v11.json) specify label seeds 11, 23 and 37 crossed with sampler seeds 101 and 211, with canonical pair (11, 101). The six pairs are (11, 101), (11, 211), (23, 101), (23, 211), (37, 101) and (37, 211). Reuse the passing candidate's frozen architecture and selection procedure. Do not search new settings across repeat outcomes. Generate additional partial-candidate rows only after this prerequisite passes, in the new namespace.

Apply the original six-repeat aggregation: average repeats for each physical pair before the primary recording gains and severe-harm comparison; preserve per-repeat diagnostics. Any failed required gate keeps confirmation ineligible.

After all required development and repeat gates pass, freeze code, models, thresholds, data roles, full metric contract and hashes before selecting or processing new confirmatory data. No existing v10/v11 recording or derived crop counts as a new independent recording. The new-record inventory and sample-size rationale must be registered before result access. No confirmatory records are currently sealed by this design.

Independent confirmation must evaluate the frozen candidate on previously unused recordings and report dataset/sensor/regime coverage. This design does not promise a particular sample count without an acquisition inventory or variance estimate. Failure to obtain the registered inventory is an incomplete confirmation, not a positive or negative performance result.

Efficiency validation and local BA remain conditional on the frozen confirmatory accuracy/risk requirements. Native ORB-SLAM integration remains conditional on local BA. None of these downstream stages is authorized by a diagnostic ablation or an artifact-audit Go alone.

## 11. Required evidence and completion records

Before fitting, record the study version, frozen parent commit, all source/bundle digests, data roles, exact feature and action order, all candidate settings, model and label seeds, software lock and budget. For every fold record fit/calibration/tuning/test IDs, fit-only preprocessing, group weights, selected settings and a pre-score nomination digest.

Persist row-level probabilities, upper estimates, point/lower values, allowed-action masks, selected actions, missing-reference flags, failures, physical keys, all overlapping windows, per-record summaries, gate arithmetic and diagnostics. Include every planned arm with executed/incomplete/ineligible status and its reason. Hash the files and bind them to the producing source.

The independent readback must recompute losses from poses, reconstruct chronological decisions, verify partitions and feature timing, recompute each aggregate and gate, and reconcile the manifests. It must not certify the study by hashes alone. Hash verification and numerical readback are separate checks.

Stop optional testing once the required contracts, independent readback and complete regression gate are satisfied. Preserve negative results, audit failures and any superseded report with their actual provenance. Update the report only from validated artifacts; keep the v11 No-go intact.
