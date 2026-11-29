# SLAM-ABC v11 Codex Goal

Implement and execute `SLAM-ABC v11: Validity, Risk, and Horizon-Value Decomposition` on the current branch `exp/v11-validity-risk-value`.

## Non-negotiable preservation

- Do not edit or overwrite any v7, v8, v9, or v10 result, protocol, release, tag, or raw matrix.
- Treat `v0.10.0-alpha.1` and `results/v10_baselines` as frozen evidence.
- Write all new outputs under `results/v11_validity_risk_value/` and versioned v11 source files.
- Use only `.venv-v10\Scripts\python.exe` with the exact `requirements-v10-lock.txt` environment and all BLAS thread variables set to `1`.
- Do not claim natural-bias, local-BA, ORB-SLAM, production, real-time, or safety superiority.
- V10 blind recordings become v11 development evidence only. A v11 confirmatory claim requires unused recordings.
- Fail closed on missing references, invalid poses, duplicated keys, changed hashes, environment mismatch, or split leakage.

## Resource contract

- This computer runs other authorized Project11 work. Use one BLAS thread and at most two worker processes.
- Prefer readback from frozen v10 raw matrices before recomputing image features.
- Run expensive image-level experiments first on canonical `(label_seed=11, sampler_seed=101)`; expand to the full 3x2 schedule only for candidates that satisfy the preregistered development criteria.
- Log commands and receipts. Preserve negative, inconclusive, and No-go outcomes.

## Stage 0: protocol, schema, environment, and tests

Create:

- `protocol_v11.json`
- `docs/V11_VALIDITY_RISK_VALUE_PROTOCOL.md`
- v11 result schemas and status enums
- tests for hashes, frozen v10 immutability, action definitions, failure retention, oracle determinism, split isolation, no future features, and readback arithmetic

The action set is:

- `N`: original no-correction baseline
- `M`: no-correction baseline-mask LM
- `P25`, `P50`, `P75`, `P100`: predicted correction at alpha 0.25, 0.50, 0.75, 1.00 with the baseline branch/mask preserved
- `H`: existing alpha-0.5 hysteresis candidate
- `F`: existing full predicted-correction RANSAC candidate
- `T25`, `T50`, `T75`, `T100`: true injected-bias correction at the same strengths with fixed baseline branch/mask, offline oracle diagnostic only
- `TF`: true injected-bias full RANSAC, offline oracle diagnostic only

True-bias actions must never be available to an online policy.

## Stage 1: oracle decomposition

Implement an independent v11 oracle runner.

### Reuse first

From v10 raw matrices, reconstruct aligned N, M, H, F candidates for every calibration and v10 blind recording and all 3x2 repeats. Verify pose/reference hashes and recompute pose loss independently.

### Recompute canonical candidate table

For all ten v10 recordings under the canonical repeat, recompute predicted fixed-branch alpha candidates and true-bias candidates using the frozen controlled injection coefficients from `experiments/run_rgbd_c.py`.

Store candidate poses, masks, failures, runtimes, pose loss, translation/rotation error, input hashes, baseline/full branch diagnostics, and context features.

### Decompose gaps

Quantify by recording and regime:

- model gap: predicted fixed-branch versus true fixed-branch
- branch gap: true full RANSAC versus true fixed-branch
- policy gap: frozen policy versus best legal N/M/H/F action
- objective gap: pairwise oracle action versus H=3, H=5, and H=10 sequence-oracle action

Compute:

- pair oracle over N/M/H/F and over the expanded partial-action set
- exact H=3 and H=5 sequence oracle
- deterministic beam H=10 oracle
- action frequencies, oracle gain, severe-harm ceiling, failure ceiling, and regret of Balanced/Gain/Full/Half

Do not call an oracle result deployable.

## Stage 2: catastrophic-tail taxonomy

Create a deterministic taxonomy for all v10 and v11 candidate rows whose loss increase exceeds the frozen severe threshold.

Features should include where available:

- correspondence count and depth distribution
- baseline/full/partial inlier counts and Jaccard overlap
- threshold crossings
- top-1/top-2 hypothesis gap or replay proxy
- multi-seed pose dispersion
- endpoint translation/rotation disagreement
- pose jump, cycle or motion-prior proxy
- residual quantiles
- spatial coverage and quadrant coverage
- Hessian or numeric conditioning proxies
- failure reasons and action
- recording/motion/scene regime

Classify into explicit categories such as branch swap, low support, low parallax/degeneracy proxy, inlier-topology collapse, excessive correction, estimator invalidity, and unclassified. Report category coverage and keep an `unclassified` bucket. Do not invent causal certainty from proxies.

## Stage 3: N/M/H/F and trust-region fallback experiments

Using development recordings only, evaluate:

- N fallback
- M fallback
- existing H fallback
- continuous/frozen grid alpha in {0, .25, .5, .75, 1.0} with fixed branch
- F only after fixed-branch safety checks

Implement a deterministic trust-region selector using only online features. It must abstain to N or M when correction applicability or branch stability is weak.

Development criteria:

- no increase in estimator failure versus N/M
- severe harm no worse than M plus a preregistered tolerance
- worst-record pair gain improves over H
- at least 80% of the best legal trajectory-oracle improvement retained

## Stage 4: context and regime features

Build a deployable context feature table without reference pose, future loss, future action, sequence length, remaining episode fraction, or any oracle label in the feature columns.

Include recent and current features for motion, geometry, parallax, depth support, texture/descriptor quality, spatial support, inlier topology, correction magnitude, disagreement, condition proxies, mode duration, and recent residual trends. Explicitly document unavailable ideal features and their proxies.

Create a regime atlas for motion (`static`, `xyz`, `rpy`, `halfsphere`, `mixed`), scene structure/texture, range, correspondence support, and baseline validity. Use canonical recording metadata plus measured online features, not result-based regime labels.

## Stage 5: immediate risk head

Train interpretable candidate-specific immediate-risk models on development data only.

Primary targets:

- severe harm indicator
- estimator invalidity
- upper-tail loss delta or quantile proxy

Models:

- regularized logistic regression with calibrated probability
- small histogram gradient boosting sensitivity model
- monotone/threshold rule baseline

Validation:

- leave-one-record-out
- leave-one-regime-out
- group-balanced weighting
- calibration curves, Brier, ECE, recall at risk budget, false-safe rate, worst-group metrics

The risk model must be trained fold-locally. No global label-derived normalization may leak held-out records.

## Stage 6: horizon-value heads

For safe candidate actions, train separate H=3, H=5, and H=10 value models. Predict translation and rotation trajectory value separately, plus a combined preregistered value for selection.

Compare logistic/linear, small HGB, and transparent threshold/ranking rules. Evaluate leave-one-record-out and leave-one-regime-out. Report whether value is learnable beyond Full-use rate and simple motion baselines.

## Stage 7: constrained selector

Implement a selector that:

1. forms a safe action set using calibrated risk upper bounds and applicability checks
2. chooses the action with the largest lower-confidence horizon value minus measured computation cost
3. falls back to M or N if no action is safe
4. applies temporal smoothing only after risk/value decisions

Compare against N, M, H, F, frozen Balanced, frozen Gain, pair oracle, horizon oracle, risk-only, value-only, and simple regime rules.

Preregister development promotion requirements before viewing aggregated results:

- all held-out records nonnegative against M on the declared primary objective
- no failure increase versus M
- severe harm within the declared bound
- worst-record improvement versus H
- H=5 and H=10 trajectory improvement
- no single recording contributes more than half of total positive gain

## Stage 8: regime-stratified calibration

Use the ten v10 recordings only as v11 development/calibration. Run leave-one-record-out and leave-one-regime-out. Do not tune on any newly acquired confirmatory recordings.

If the constrained selector does not pass development promotion, stop before new blind execution and issue No-go receipts. Still complete the oracle, taxonomy, risk, value, and ablation reports.

## Stage 9: unused confirmatory recordings

Only if the development promotion requirements pass, identify and seal at least four unused TUM recordings and preferably one external RGB-D dataset/sensor group. Reuse the v10 canonical-ID and archive-hash admission contracts. Do not use any v7-v10 development, calibration, or blind recording as v11 confirmatory data.

Run the selector once after freeze. If new data cannot be obtained, state this clearly and do not rename development data as blind.

## Stage 10: efficiency, local BA, and SLAM gates

Efficiency cascade runs only if the accuracy/risk selector passes confirmatory evaluation. Local BA runs only if pairwise and trajectory gates pass. ORB-SLAM integration runs only after local BA passes. Otherwise produce explicit No-go receipts. Do not bypass these gates to create a positive result.

## Required outputs

Under `results/v11_validity_risk_value/` create inspectable CSV/JSON artifacts for:

- oracle candidates and decomposition
- pair and sequence oracle summaries
- catastrophic taxonomy and examples
- context features and feature contract
- risk and value cross-validation
- trust-region and fallback ablations
- constrained selector results
- regime-stratified results
- confirmatory or No-go receipts
- independent audit and hashes

Also create:

- `SLAM_ABC_v11_Analysis_KO.md`
- `SLAM_ABC_v11_Reproduction_README.md`
- tests and an independent v11 audit script

## Execution and completion

- Run focused tests during implementation and the full test suite at the end.
- Run all feasible stages in priority order.
- Analyze results honestly, including failure mechanisms and exact Go/No-go decisions.
- Commit coherent checkpoints and push the branch.
- Do not merge to main or create a release unless explicitly asked.
