# SLAM-ABC Claim Ledger

## Supported by frozen v7-v9 development evidence

- The frozen v8 profiles were reproduced on the six development recordings to a maximum aggregate difference of 1.78e-15.
- On the six development recordings, Balanced and Gain-oriented dual-mode policies showed a better internal accuracy-risk trade-off than fixed Half or Full correction.
- The regret-weighted v9 Pre-gate retained approximately 99.8% of pair gain and approximately 99.2% of trajectory gain on development records, but reduced Full computation by only approximately 24.8% and missed too many important Full decisions.
- The v9 local-BA and native-integration gates were not passed.

## Supported by v10 independent baseline evidence

- Four independent calibration recordings and six independent blind recordings passed canonical-identity, archive-hash, structural, correspondence, pose-validity, and runtime-readiness gates.
- The standard matrix included calibration-frozen OpenCV Iterative, EPnP, AP3P, P3P, baseline-mask LM, compute-matched extra sampling, Open3D color odometry, and Open3D hybrid odometry.
- On the six blind recordings, Balanced had a record-equal mean pair gain of approximately 1.14%, but four of six recording gains were negative, the median was approximately -0.81%, and the worst was approximately -6.18%.
- Balanced reduced segment-relative translation and rotation drift by approximately 42.49% and 53.84% relative to No correction, but severe pair harm remained nonzero.
- Balanced did not pass the preregistered pairwise, trajectory, standard Tier-1 PnP, or cross-family competitiveness gates.
- The calibration-selected primary Tier-1 comparator was baseline-mask LM under the frozen reliability-first lexicographic rule. Balanced did not meet the required two-percentage-point advantage or the frozen reliability constraints against it.
- Open3D hybrid had substantially lower pairwise bounded loss and zero estimator failures, while Balanced had lower segment trajectory RMSE, pair harm, severe harm, and runtime. The preregistered cross-family gate still failed.
- Local BA, ORB-SLAM2, ORB-SLAM3, and real-time deployment remained No-go under the frozen protocol.
- The exact v10 environment was isolated and validated with Python 3.11.9, OpenCV 4.10.0, Open3D 0.19.0, pinned numerical dependencies, one BLAS thread, and an environment validation receipt.

## Not supported

- Balanced generally outperforms conventional sparse PnP on unseen recordings.
- Gain-oriented is superior on independent recordings.
- SLAM-ABC dominates Open3D hybrid RGB-D odometry.
- The v9 or v10 Pre-gate is deployment-ready.
- Local BA, ORB-SLAM2, ORB-SLAM3, or full-SLAM performance improved.
- Natural feature-localization bias was corrected.
- The observed trajectory improvements imply pairwise safety.
- Any safety guarantee for selected corrections.

## Interpretation rule

The v10 blind set is final evidence and must not be reused for threshold or model tuning. Future improvements require separate development recordings and a new independent test set.


## V11 development evidence and data roles

The restrictions above describe the frozen v10 evaluation. The preregistered v11 study explicitly reuses all ten v10 recordings as development data; their original v10 results remain frozen. V11 results on these recordings are not new independent confirmation.

- The canonical v11 evaluation retains 2,390 scheduled steps, including nine with missing references, and scores 2,381 reference-covered pairs.
- Ten leave-one-recording-out folds and five leave-one-motion-group-out folds separate fitting, calibration, tuning, and outer evaluation records.
- Relative to baseline-mask LM, the reduction of recording-equal mean pair loss is approximately 0.12375% for LORO and 0.12048% for LORGO. The corresponding means of recording-normalized relative gains are 3.90593% and 4.28682%; these are different aggregations.
- Both designs retain 81 estimator failures, have one recording with negative gain, and produce 15 and 17 severe harmful pairs, respectively, compared with zero severe harmful pairs for baseline-mask LM.
- Both designs fail the nonnegative-per-record, severe-harm, H5 oracle-retention, and H10 oracle-retention requirements. The development decision is No-go.
- The independent readback verifies saved evidence within its documented scope. It does not establish that the learned risk and value models meet the performance requirements.

The six-repeat schedule, new confirmatory evaluation, efficiency promotion, local BA, and native SLAM integration remain ineligible. The next algorithm study is specified but has not been executed. Any future confirmatory claim requires previously unused recordings.

Sources: [v11 analysis](SLAM_ABC_v11_Analysis_KO.md), [head protocol](docs/V11_HEAD_PROTOCOL.md), [development decision](results/v11_validity_risk_value/promotion/DEVELOPMENT_GO_NO_GO.json), and [independent audit](results/v11_validity_risk_value/audit/FINAL_AUDIT.json).
