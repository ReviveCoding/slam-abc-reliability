# SLAM-ABC v0.11.0-alpha.1

Private research prerelease for calibrated risk, horizon-value prediction, and constrained action selection in RGB-D relative pose estimation.

## Included

- Canonical candidate and context evidence, partial-correction comparisons, and preserved upstream results.
- Fold-local risk calibration and H3/H5/H10 value prediction with linear, histogram-boosting, and simple reference models.
- Chronological action selection with explicit baseline fallback, cost accounting, and temporal smoothing.
- Row-level forecasts, selected actions, composed trajectory windows, recording-level results, and promotion decisions.
- Independent readback, regression evidence, reproducible environment configuration, and a designed next study with matched controls.

## Development result

All ten recordings from v10 are reused as development evidence. The evaluation covers 2,390 scheduled steps and 2,381 reference-covered pairs, with ten leave-one-recording-out folds and five leave-one-motion-group-out folds.

| Metric | Leave one recording out | Leave one motion group out |
| --- | ---: | ---: |
| Reduction of recording-equal mean pair loss relative to baseline-mask LM | 0.12375% | 0.12048% |
| Mean recording-normalized relative pair gain | 3.90593% | 4.28682% |
| Recordings with negative pair gain | 1 | 1 |
| Severe harmful pairs | 15 | 17 |
| Estimator failures | 81 | 81 |
| H5 constrained-oracle improvement retention | 30.56% | 31.12% |
| H10 constrained-oracle improvement retention | 35.13% | 37.52% |

The baseline-mask LM comparator has zero severe harmful pairs and 81 failures. The two gain rows use different denominators. Oracle retention measures the fraction of available improvement over that comparator, not a percentage reduction in trajectory error.

Both designs fail the nonnegative-per-record, severe-harm, H5-retention, and H10-retention conditions. Development promotion remains No-go.

## Verification and provenance

The release includes saved predictions, independent numerical readback, test receipts, source hashes, and checksums. The earlier verification records and the corrected checkout-line-ending failure are preserved. Successful artifact verification establishes consistency within the documented audit scope and does not promote the method's performance claim.

Use the attached release manifest and SHA-256 file to identify the packaged source, completed verification, and asset bytes. The [tagged source](https://github.com/ReviveCoding/slam-abc-reliability/tree/v0.11.0-alpha.1), [audit receipt](https://github.com/ReviveCoding/slam-abc-reliability/blob/v0.11.0-alpha.1/results/v11_validity_risk_value/audit/FINAL_AUDIT.json), and [test receipt](https://github.com/ReviveCoding/slam-abc-reliability/blob/v0.11.0-alpha.1/results/v11_validity_risk_value/audit/FULL_TEST_RECEIPT.json) provide the corresponding evidence.

## Scope

The next algorithm study is specified and has not been executed. The full six-repeat schedule, new confirmatory evaluation, efficiency promotion, local BA, and native SLAM integration remain conditional on the original prerequisites.

This release evaluates controlled injected post-matching pixel bias. It does not establish natural feature-bias correction, full-SLAM improvement, real-time readiness, or a safety guarantee. Original TUM RGB-D recordings are not included.

See the [analysis](https://github.com/ReviveCoding/slam-abc-reliability/blob/v0.11.0-alpha.1/SLAM_ABC_v11_Analysis_KO.md), [reproduction guide](https://github.com/ReviveCoding/slam-abc-reliability/blob/v0.11.0-alpha.1/SLAM_ABC_v11_Reproduction_README.md), and [next study protocol](https://github.com/ReviveCoding/slam-abc-reliability/blob/v0.11.0-alpha.1/docs/V11_NEXT_EXPERIMENT_PROTOCOL.md).
