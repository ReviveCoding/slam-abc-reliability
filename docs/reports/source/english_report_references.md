# References and project evidence {#references}

## Primary research and official documentation

External references establish scientific context, dataset conventions, or API definitions. Their reported performance is not presented as a reproduced project result. Access and evidence cutoff: 30 November 2026.

### R01 {#r01}

[TUM RGB-D benchmark official dataset documentation](https://cvg.cit.tum.de/data/datasets/rgbd-dataset)

### R02 {#r02}

[TUM RGB-D benchmark file formats](https://cvg.cit.tum.de/data/datasets/rgbd-dataset/file_formats)

### R03 {#r03}

[OpenCV 4.10.0 Perspective-n-Point pose computation](https://docs.opencv.org/4.10.0/d5/d1f/calib3d_solvePnP.html)

### R04 {#r04}

[Rabiee S and Biswas J. IV-SLAM: Introspective Vision for Simultaneous Localization and Mapping. Proceedings of CoRL, PMLR 155, 2021, pp. 1100–1109.](https://proceedings.mlr.press/v155/rabiee21a.html)

### R05 {#r05}

[De Maio A and Lacroix S. Simultaneously Learning Corrections and Error Models for Geometry-based Visual Odometry Methods. 2020. arXiv:2007.14943.](https://arxiv.org/abs/2007.14943)

### R06 {#r06}

[Messikommer N, Cioffi G, Gehrig M and Scaramuzza D. Reinforcement Learning Meets Visual Odometry. ECCV, 2024. arXiv:2407.15626.](https://arxiv.org/abs/2407.15626)

### R07 {#r07}

[Hu Y and Leus G. On a unified framework for linear nuisance parameters. EURASIP Journal on Advances in Signal Processing, 2017, article 4.](https://link.springer.com/article/10.1186/s13634-016-0438-8)

### R08 {#r08}

[El Ghaoui L and Lebret H. Robust Solutions to Least-Squares Problems with Uncertain Data. SIAM Journal on Matrix Analysis and Applications, 1997.](https://epubs.siam.org/doi/10.1137/S0895479896298130)

### R09 {#r09}

[Barath D, Cavalli L and Pollefeys M. Learning To Find Good Models in RANSAC. CVPR, 2022.](https://openaccess.thecvf.com/content/CVPR2022/html/Barath_Learning_To_Find_Good_Models_in_RANSAC_CVPR_2022_paper.html)

### R10 {#r10}

[Parikh N and Boyd S. Proximal Algorithms. 2014.](https://web.stanford.edu/~boyd/papers/prox_algs.html)

### R11 {#r11}

[Angelopoulos A N, Bates S, Candès E J, Jordan M I and Lei L. Learn then Test: Calibrating Predictive Algorithms to Achieve Risk Control. arXiv:2110.01052.](https://arxiv.org/abs/2110.01052)

### R12 {#r12}

[Mur-Artal R and Tardós J D. ORB-SLAM2: an Open-Source SLAM System for Monocular, Stereo and RGB-D Cameras. arXiv:1610.06475.](https://arxiv.org/abs/1610.06475)

### R13 {#r13}

[Campos C et al. ORB-SLAM3: An Accurate Open-Source Library for Visual, Visual-Inertial and Multi-Map SLAM. arXiv:2007.11898.](https://arxiv.org/abs/2007.11898)

### R14 {#r14}

[Maurer A and Pontil M. Empirical Bernstein Bounds and Sample Variance Penalization. 2009. arXiv:0907.3740.](https://arxiv.org/abs/0907.3740)

### R15 {#r15}

[Open3D 0.19.0 RGBD odometry official documentation](https://www.open3d.org/docs/0.19.0/tutorial/pipelines/rgbd_odometry.html)

## Project evidence register

Repository links are pinned to a0db363bc224c85f5f11264005bf0d9595554b61 unless a release or CI run is named. Historical evidence E08–E15 is included under evidence/historical/ in the report package, with filenames and hashes recorded in source/evidence_registry.json. Its links identify report publication reports-v0.11.0-2026-11-30. Other repository and archive access is required where applicable.

### E01 Project overview {#e01}

README.md establishes project scope and the current entry points.

[Source](https://github.com/ReviveCoding/slam-abc-reliability/blob/a0db363bc224c85f5f11264005bf0d9595554b61/README.md)

### E02 Claim ledger {#e02}

CLAIM_LEDGER.md records the supported scope of implementation and performance claims.

[Source](https://github.com/ReviveCoding/slam-abc-reliability/blob/a0db363bc224c85f5f11264005bf0d9595554b61/CLAIM_LEDGER.md)

### E03 Known limitations {#e03}

KNOWN_LIMITATIONS.md records unvalidated functionality and evaluation limits.

[Source](https://github.com/ReviveCoding/slam-abc-reliability/blob/a0db363bc224c85f5f11264005bf0d9595554b61/KNOWN_LIMITATIONS.md)

### E04 Current development analysis {#e04}

SLAM_ABC_v11_Analysis_KO.md summarizes the current risk, value, selection, and advancement results.

[Source](https://github.com/ReviveCoding/slam-abc-reliability/blob/a0db363bc224c85f5f11264005bf0d9595554b61/SLAM_ABC_v11_Analysis_KO.md)

### E05 Frozen baseline evaluation analysis {#e05}

SLAM_ABC_v10_Analysis_KO.md reports calibration-selected sparse and direct RGB-D comparisons on the sealed recordings.

[Source](https://github.com/ReviveCoding/slam-abc-reliability/blob/a0db363bc224c85f5f11264005bf0d9595554b61/SLAM_ABC_v10_Analysis_KO.md)

### E06 Computation-selection development analysis {#e06}

SLAM_ABC_v9_Analysis_KO.md reports the computation gate and fidelity requirements.

[Source](https://github.com/ReviveCoding/slam-abc-reliability/blob/a0db363bc224c85f5f11264005bf0d9595554b61/SLAM_ABC_v9_Analysis_KO.md)

### E07 Repeated profile evaluation {#e07}

SLAM_ABC_v8_Analysis_KO.md reports profile repetition and aggregation differences.

[Source](https://github.com/ReviveCoding/slam-abc-reliability/blob/a0db363bc224c85f5f11264005bf0d9595554b61/SLAM_ABC_v8_Analysis_KO.md)

### E08 Initial experiment report {#e08}

SLAM_ABC_Initial_Experiment_Report.md describes the original A, B, and C models and experiments.

[Source](https://github.com/ReviveCoding/slam-abc-reliability/blob/reports-v0.11.0-2026-11-30/docs/reports/evidence/historical/SLAM_ABC_Initial_Experiment_Report.md)

### E09 Initial implementation and experiment archive {#e09}

SLAM_ABC_Implementation_and_Experiments.zip contains original code, CSV outputs, and model JSON under slam_reliability_pilot/.

[Source](https://github.com/ReviveCoding/slam-abc-reliability/blob/reports-v0.11.0-2026-11-30/docs/reports/evidence/historical/SLAM_ABC_Implementation_and_Experiments.zip)

### E10 Additional-recording evaluation {#e10}

SLAM_ABC_v2_Analysis_KO.md records new-recording results, conservative policy selection, and the random-sampler audit.

[Source](https://github.com/ReviveCoding/slam-abc-reliability/blob/reports-v0.11.0-2026-11-30/docs/reports/evidence/historical/SLAM_ABC_v2_Analysis_KO.md)

### E11 Error-set and functional-estimation analysis {#e11}

SLAM_ABC_v3_Analysis_KO.md records geometric error sets, functional correction, and explicit correspondence schedules.

[Source](https://github.com/ReviveCoding/slam-abc-reliability/blob/reports-v0.11.0-2026-11-30/docs/reports/evidence/historical/SLAM_ABC_v3_Analysis_KO.md)

### E12 Targeted retrospective analysis {#e12}

SLAM_ABC_v4_Targeted_Analysis_KO.md records retrospective residual and hypothesis-admission investigations.

[Source](https://github.com/ReviveCoding/slam-abc-reliability/blob/reports-v0.11.0-2026-11-30/docs/reports/evidence/historical/SLAM_ABC_v4_Targeted_Analysis_KO.md)

### E13 Branch-preserving correction and selection {#e13}

SLAM_ABC_v5_Analysis_KO.md records hysteresis correction, learned selection, and execution limits.

[Source](https://github.com/ReviveCoding/slam-abc-reliability/blob/reports-v0.11.0-2026-11-30/docs/reports/evidence/historical/SLAM_ABC_v5_Analysis_KO.md)

### E14 Scale and temporal development experiments {#e14}

SLAM_ABC_v6_Analysis_KO.md records adaptive weighting, whole-route evaluation, and the pair/trajectory tradeoff.

[Source](https://github.com/ReviveCoding/slam-abc-reliability/blob/reports-v0.11.0-2026-11-30/docs/reports/evidence/historical/SLAM_ABC_v6_Analysis_KO.md)

### E15 Trajectory and temporal-profile analysis {#e15}

SLAM_ABC_v7_Analysis_KO.md records temporal profiles, corrected trajectory handling, and historical development results.

[Source](https://github.com/ReviveCoding/slam-abc-reliability/blob/reports-v0.11.0-2026-11-30/docs/reports/evidence/historical/SLAM_ABC_v7_Analysis_KO.md)

### E16 Current development protocol {#e16}

protocol_v11.json fixes the development role, canonical seeds, inputs, and progression criteria.

[Source](https://github.com/ReviveCoding/slam-abc-reliability/blob/a0db363bc224c85f5f11264005bf0d9595554b61/protocol_v11.json)

### E17 Risk and value learning protocol {#e17}

docs/V11_HEAD_PROTOCOL.md specifies partitions, allowed inputs, fitting, calibration, tuning, and dispatch before fitting.

[Source](https://github.com/ReviveCoding/slam-abc-reliability/blob/a0db363bc224c85f5f11264005bf0d9595554b61/docs/V11_HEAD_PROTOCOL.md)

### E18 Candidate and diagnostic protocol {#e18}

docs/V11_VALIDITY_RISK_VALUE_PROTOCOL.md specifies candidate expansion, diagnostics, oracle paths, and development evaluation.

[Source](https://github.com/ReviveCoding/slam-abc-reliability/blob/a0db363bc224c85f5f11264005bf0d9595554b61/docs/V11_VALIDITY_RISK_VALUE_PROTOCOL.md)

### E19 Frozen baseline protocol {#e19}

docs/V10_BASELINE_PROTOCOL.md specifies acquisition readiness, calibration/blind roles, baseline selection, timing, and progression.

[Source](https://github.com/ReviveCoding/slam-abc-reliability/blob/a0db363bc224c85f5f11264005bf0d9595554b61/docs/V10_BASELINE_PROTOCOL.md)

### E20 Sealed recording split {#e20}

results/v10_baselines/split/manifest.json is preserved locally and in the private release assets rather than as a Git blob. It identifies records, roles, archive/subset/content hashes, and readiness. Its digest is in Appendix D.

[Source](https://github.com/ReviveCoding/slam-abc-reliability/releases/tag/v0.10.0-alpha.1)

### E21 Acquisition and readiness receipt {#e21}

results/v10_baselines/data/ACQUISITION_AND_READINESS_RECEIPT.json links acquisition, exclusions, and the sealed split. SOURCE_SPLIT_AMENDMENT_001.json and SOURCE_SPLIT_AMENDMENT_002.json are under the external data root E:/SLAM-ABC/data/SLAM_ABC_v10/.

[Source](https://github.com/ReviveCoding/slam-abc-reliability/blob/a0db363bc224c85f5f11264005bf0d9595554b61/results/v10_baselines/data/ACQUISITION_AND_READINESS_RECEIPT.json)

### E22 Environment evidence {#e22}

provenance/environment.json identifies the initial environment. results/v10_baselines/data/V10_ENVIRONMENT_VALIDATION.json is a local/private-release record of exact-lock readback and registry compatibility, with a stated limit on historical process provenance.

[Source](https://github.com/ReviveCoding/slam-abc-reliability/tree/a0db363bc224c85f5f11264005bf0d9595554b61/provenance)

### E23 Candidates and predecision context {#e23}

results/v11_validity_risk_value/candidates/, context/, and taxonomy/ contain candidate transforms, input identities, regimes, and descriptive failure categories.

[Source](https://github.com/ReviveCoding/slam-abc-reliability/tree/a0db363bc224c85f5f11264005bf0d9595554b61/results/v11_validity_risk_value)

### E24 Offline path comparison and geometric admission rules {#e24}

results/v11_validity_risk_value/oracle_reuse/ and trust_region/ contain constrained path comparisons, geometric admission rules, and the earlier rule-selection diagnostics.

[Source](https://github.com/ReviveCoding/slam-abc-reliability/tree/a0db363bc224c85f5f11264005bf0d9595554b61/results/v11_validity_risk_value)

### E25 Action-risk outputs {#e25}

results/v11_validity_risk_value/risk/ includes predictions.csv.gz, metrics, and calibration outputs.

[Source](https://github.com/ReviveCoding/slam-abc-reliability/tree/a0db363bc224c85f5f11264005bf0d9595554b61/results/v11_validity_risk_value/risk)

### E26 First-action value outputs {#e26}

results/v11_validity_risk_value/value/ includes predictions.csv.gz and metrics for first-action targets, lower estimates, and comparison models.

[Source](https://github.com/ReviveCoding/slam-abc-reliability/tree/a0db363bc224c85f5f11264005bf0d9595554b61/results/v11_validity_risk_value/value)

### E27 Policy decisions and recording summaries {#e27}

results/v11_validity_risk_value/selector/ includes decisions.csv.gz, records.csv, summary.csv, folds.json, and regimes.csv.

[Source](https://github.com/ReviveCoding/slam-abc-reliability/tree/a0db363bc224c85f5f11264005bf0d9595554b61/results/v11_validity_risk_value/selector)

### E28 Selection diagnostics {#e28}

results/v11_validity_risk_value/diagnostics/ contains pair-loss regret, sequential winner changes, and traceable case analysis.

[Source](https://github.com/ReviveCoding/slam-abc-reliability/tree/a0db363bc224c85f5f11264005bf0d9595554b61/results/v11_validity_risk_value/diagnostics)

### E29 Advancement decisions {#e29}

results/v11_validity_risk_value/promotion/ contains DEVELOPMENT_GO_NO_GO.json, FULL_REPEAT_GO_NO_GO.json, CONFIRMATORY_GO_NO_GO.json, and DOWNSTREAM_GO_NO_GO.json.

[Source](https://github.com/ReviveCoding/slam-abc-reliability/tree/a0db363bc224c85f5f11264005bf0d9595554b61/results/v11_validity_risk_value/promotion)

### E30 Saved-output audit {#e30}

results/v11_validity_risk_value/audit/ contains FINAL_AUDIT.json, FULL_TEST_RECEIPT.json, and historical receipts.

[Source](https://github.com/ReviveCoding/slam-abc-reliability/tree/a0db363bc224c85f5f11264005bf0d9595554b61/results/v11_validity_risk_value/audit)

### E31 Reproduction instructions {#e31}

SLAM_ABC_v11_Reproduction_README.md distinguishes saved-result readback from refitting and identifies fields outside independent numerical rederivation.

[Source](https://github.com/ReviveCoding/slam-abc-reliability/blob/a0db363bc224c85f5f11264005bf0d9595554b61/SLAM_ABC_v11_Reproduction_README.md)

### E32 Frozen correction model manifest {#e32}

results/v9_models/MODEL_MANIFEST.json identifies frozen_functional_seed_11.npz, frozen_functional_seed_23.npz, frozen_functional_seed_37.npz, frozen_functional_seed_53.npz, and frozen_functional_seed_71.npz.

[Source](https://github.com/ReviveCoding/slam-abc-reliability/blob/a0db363bc224c85f5f11264005bf0d9595554b61/results/v9_models/MODEL_MANIFEST.json)

### E33 Pose-recovery implementation {#e33}

slam_reliability/a_recovery.py, a_v3.py, and ac_v3.py implement the moment, error-set, and common-baseline candidate contracts.

[Source](https://github.com/ReviveCoding/slam-abc-reliability/tree/a0db363bc224c85f5f11264005bf0d9595554b61/slam_reliability)

### E34 Intervention implementation {#e34}

slam_reliability/b_policy.py and b_v3.py implement intervention evaluation. experiments/run_b_v7_policy_eval.py records the later causal feature set and evaluation limits.

[Source](https://github.com/ReviveCoding/slam-abc-reliability/tree/a0db363bc224c85f5f11264005bf0d9595554b61/slam_reliability)

### E35 Observation-correction implementation {#e35}

slam_reliability/c_correction.py, c_v2.py, and c_v3.py implement nuisance removal, estimability, and correction. experiments/run_rgbd_c.py defines controlled pixel labels and initial RGB-D evaluation.

[Source](https://github.com/ReviveCoding/slam-abc-reliability/tree/a0db363bc224c85f5f11264005bf0d9595554b61/slam_reliability)

### E36 Geometry and evaluation implementation {#e36}

slam_reliability/rgbd_backend.py, c_v3.py, c_v5.py, c_v7.py, evaluation/matrix.py, evaluation/metrics.py, and baselines/opencv.py define geometry, sampling, baseline calls, losses, and aggregation.

[Source](https://github.com/ReviveCoding/slam-abc-reliability/tree/a0db363bc224c85f5f11264005bf0d9595554b61/slam_reliability)

### E37 Risk and value selection implementation {#e37}

slam_reliability/v11/head_data.py, risk_heads.py, value_heads.py, dispatch.py, oracles.py, candidates.py, and online.py define the current pipeline. experiments/run_v11_heads.py, scripts/diagnose_v11_heads.py, and scripts/audit_v11_heads.py produce and verify outputs.

[Source](https://github.com/ReviveCoding/slam-abc-reliability/tree/a0db363bc224c85f5f11264005bf0d9595554b61/slam_reliability/v11)

### E38 Data contracts and loaders {#e38}

slam_reliability/contracts/dataset.py, dataset_v9.py, and evaluation/recordings.py define acquisition contracts and loading. Initial subset manifests are under provenance/.

[Source](https://github.com/ReviveCoding/slam-abc-reliability/tree/a0db363bc224c85f5f11264005bf0d9595554b61/slam_reliability)

### E39 Dependency lock {#e39}

requirements-v10-lock.txt fixes the dependency set; its SHA-256 is preserved in Appendix D.

[Source](https://github.com/ReviveCoding/slam-abc-reliability/blob/a0db363bc224c85f5f11264005bf0d9595554b61/requirements-v10-lock.txt)

### E40 Portable workspace instructions {#e40}

docs/PORTABLE_WORKSPACE.md specifies rebuilding the environment, restoring Git history, relocated-data verification, and the limits of historical runner portability.

[Source](https://github.com/ReviveCoding/slam-abc-reliability/blob/a0db363bc224c85f5f11264005bf0d9595554b61/docs/PORTABLE_WORKSPACE.md)

### E41 Portable-workspace verification {#e41}

E:/SLAM-ABC/verification/ contains FINAL_HANDOFF.json, RESTORE_TEST.json, RUNTIME_IDENTITY.json, and PORTABLE_DATA_VERIFICATION.json. These are external local verification records, not Git-hosted artifacts.

### E42 Continuous integration records {#e42}

Main run 46461628937 and v11 run 46461629567 completed successfully at the code snapshot. These are CI records, not new image-level performance evaluations.

[Source](https://github.com/ReviveCoding/slam-abc-reliability/actions/runs/46461628937)

### E43 Next algorithmic experiment protocol {#e43}

docs/V11_NEXT_EXPERIMENT_PROTOCOL.md specifies the unexecuted admission/ranking study and the maximum 210-fit, four-hour, 4-GiB budget.

[Source](https://github.com/ReviveCoding/slam-abc-reliability/blob/a0db363bc224c85f5f11264005bf0d9595554b61/docs/V11_NEXT_EXPERIMENT_PROTOCOL.md)

### E44 Project and third-party conditions {#e44}

LICENSE, PRIVATE_REPOSITORY.md, DATA_LICENSES.md, and THIRD_PARTY.md distinguish project access from external data and software terms.

[Source](https://github.com/ReviveCoding/slam-abc-reliability/tree/a0db363bc224c85f5f11264005bf0d9595554b61/)

### E45 Earlier development results {#e45}

results/v7_trajectory/, v7_b/, v8_profiles/, and v9_pregate/ preserve pair, trajectory, intervention, profile, and computation summaries.

[Source](https://github.com/ReviveCoding/slam-abc-reliability/tree/a0db363bc224c85f5f11264005bf0d9595554b61/results)

### E46 Sparse-baseline diagnostics {#e46}

results/v10_baselines/sparse_diagnostics/ contains selected_record_metrics.csv, paired_record_statistics.csv, and diagnostic_summary.json.

[Source](https://github.com/ReviveCoding/slam-abc-reliability/tree/a0db363bc224c85f5f11264005bf0d9595554b61/results/v10_baselines/sparse_diagnostics)

### E47 Comparison across input families {#e47}

results/v10_baselines/cross_family/CROSS_FAMILY_DECISION.json and compact/V10_COMPACT_SUMMARY.json record the direct/sparse comparison.

[Source](https://github.com/ReviveCoding/slam-abc-reliability/tree/a0db363bc224c85f5f11264005bf0d9595554b61/results/v10_baselines/cross_family)

### E48 Frozen baseline execution and summaries {#e48}

results/v10_baselines/sparse_blind/ and open3d_blind/ contain summary and completion records; calibration records identify the frozen baseline configuration.

[Source](https://github.com/ReviveCoding/slam-abc-reliability/tree/a0db363bc224c85f5f11264005bf0d9595554b61/results/v10_baselines)

### E49 Coefficient-lineage verification {#e49}

The saved model_lineage_verification.json compares the initial archive member results/rgbd_c_frozen_models.json with the current beta_functional_nominal arrays after replacing only the intercept. Appendix D gives the hashes and exact serialization.

[Source](https://github.com/ReviveCoding/slam-abc-reliability/actions/runs/46461629567)

The separate v11 CI record is [run 46461629567](https://github.com/ReviveCoding/slam-abc-reliability/actions/runs/46461629567). The research release is [v0.11.0-alpha.1](https://github.com/ReviveCoding/slam-abc-reliability/releases/tag/v0.11.0-alpha.1).
