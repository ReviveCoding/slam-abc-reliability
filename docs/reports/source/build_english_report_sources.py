from pathlib import Path
import json,re
ROOT=Path(__file__).resolve().parent
registry=json.loads((ROOT/'evidence_registry.json').read_text(encoding='utf-8'))
source_rows={k: ('[Source]('+v['url']+')' if v.get('url') else '', '') for k,v in registry.items()}
titles=[
"Project overview","Claim ledger","Known limitations","Current development analysis","Frozen baseline evaluation analysis",
"Computation-selection development analysis","Repeated profile evaluation","Initial experiment report","Initial implementation and experiment archive",
"Additional-recording evaluation","Error-set and functional-estimation analysis","Targeted retrospective analysis","Branch-preserving correction and selection",
"Scale and temporal development experiments","Trajectory and temporal-profile analysis","Current development protocol","Risk and value learning protocol",
"Candidate and diagnostic protocol","Frozen baseline protocol","Sealed recording split","Acquisition and readiness receipt",
"Environment evidence","Candidates and predecision context","Offline path comparison and geometric admission rules","Action-risk outputs",
"First-action value outputs","Policy decisions and recording summaries","Selection diagnostics","Advancement decisions","Saved-output audit",
"Reproduction instructions","Frozen correction model manifest","Pose-recovery implementation","Intervention implementation",
"Observation-correction implementation","Geometry and evaluation implementation","Risk and value selection implementation","Data contracts and loaders",
"Dependency lock","Portable workspace instructions","Portable-workspace verification","Continuous integration records",
"Next algorithmic experiment protocol","Project and third-party conditions","Earlier development results","Sparse-baseline diagnostics",
"Comparison across input families","Frozen baseline execution and summaries","Coefficient-lineage verification"
]
descs=[
"README.md establishes project scope and the current entry points.",
"CLAIM_LEDGER.md records the supported scope of implementation and performance claims.",
"KNOWN_LIMITATIONS.md records unvalidated functionality and evaluation limits.",
"SLAM_ABC_v11_Analysis_KO.md summarizes the current risk, value, selection, and advancement results.",
"SLAM_ABC_v10_Analysis_KO.md reports calibration-selected sparse and direct RGB-D comparisons on the sealed recordings.",
"SLAM_ABC_v9_Analysis_KO.md reports the computation gate and fidelity requirements.",
"SLAM_ABC_v8_Analysis_KO.md reports profile repetition and aggregation differences.",
"SLAM_ABC_Initial_Experiment_Report.md describes the original A, B, and C models and experiments.",
"SLAM_ABC_Implementation_and_Experiments.zip contains original code, CSV outputs, and model JSON under slam_reliability_pilot/.",
"SLAM_ABC_v2_Analysis_KO.md records new-recording results, conservative policy selection, and the random-sampler audit.",
"SLAM_ABC_v3_Analysis_KO.md records geometric error sets, functional correction, and explicit correspondence schedules.",
"SLAM_ABC_v4_Targeted_Analysis_KO.md records retrospective residual and hypothesis-admission investigations.",
"SLAM_ABC_v5_Analysis_KO.md records hysteresis correction, learned selection, and execution limits.",
"SLAM_ABC_v6_Analysis_KO.md records adaptive weighting, whole-route evaluation, and the pair/trajectory tradeoff.",
"SLAM_ABC_v7_Analysis_KO.md records temporal profiles, corrected trajectory handling, and historical development results.",
"protocol_v11.json fixes the development role, canonical seeds, inputs, and progression criteria.",
"docs/V11_HEAD_PROTOCOL.md specifies partitions, allowed inputs, fitting, calibration, tuning, and dispatch before fitting.",
"docs/V11_VALIDITY_RISK_VALUE_PROTOCOL.md specifies candidate expansion, diagnostics, oracle paths, and development evaluation.",
"docs/V10_BASELINE_PROTOCOL.md specifies acquisition readiness, calibration/blind roles, baseline selection, timing, and progression.",
"results/v10_baselines/split/manifest.json is preserved locally and in the private release assets rather than as a Git blob. It identifies records, roles, archive/subset/content hashes, and readiness. Its digest is in Appendix D.",
"results/v10_baselines/data/ACQUISITION_AND_READINESS_RECEIPT.json links acquisition, exclusions, and the sealed split. SOURCE_SPLIT_AMENDMENT_001.json and SOURCE_SPLIT_AMENDMENT_002.json are under the external data root E:/SLAM-ABC/data/SLAM_ABC_v10/.",
"provenance/environment.json identifies the initial environment. results/v10_baselines/data/V10_ENVIRONMENT_VALIDATION.json is a local/private-release record of exact-lock readback and registry compatibility, with a stated limit on historical process provenance.",
"results/v11_validity_risk_value/candidates/, context/, and taxonomy/ contain candidate transforms, input identities, regimes, and descriptive failure categories.",
"results/v11_validity_risk_value/oracle_reuse/ and trust_region/ contain constrained path comparisons, geometric admission rules, and the earlier rule-selection diagnostics.",
"results/v11_validity_risk_value/risk/ includes predictions.csv.gz, metrics, and calibration outputs.",
"results/v11_validity_risk_value/value/ includes predictions.csv.gz and metrics for first-action targets, lower estimates, and comparison models.",
"results/v11_validity_risk_value/selector/ includes decisions.csv.gz, records.csv, summary.csv, folds.json, and regimes.csv.",
"results/v11_validity_risk_value/diagnostics/ contains pair-loss regret, sequential winner changes, and traceable case analysis.",
"results/v11_validity_risk_value/promotion/ contains DEVELOPMENT_GO_NO_GO.json, FULL_REPEAT_GO_NO_GO.json, CONFIRMATORY_GO_NO_GO.json, and DOWNSTREAM_GO_NO_GO.json.",
"results/v11_validity_risk_value/audit/ contains FINAL_AUDIT.json, FULL_TEST_RECEIPT.json, and historical receipts.",
"SLAM_ABC_v11_Reproduction_README.md distinguishes saved-result readback from refitting and identifies fields outside independent numerical rederivation.",
"results/v9_models/MODEL_MANIFEST.json identifies frozen_functional_seed_11.npz, frozen_functional_seed_23.npz, frozen_functional_seed_37.npz, frozen_functional_seed_53.npz, and frozen_functional_seed_71.npz.",
"slam_reliability/a_recovery.py, a_v3.py, and ac_v3.py implement the moment, error-set, and common-baseline candidate contracts.",
"slam_reliability/b_policy.py and b_v3.py implement intervention evaluation. experiments/run_b_v7_policy_eval.py records the later causal feature set and evaluation limits.",
"slam_reliability/c_correction.py, c_v2.py, and c_v3.py implement nuisance removal, estimability, and correction. experiments/run_rgbd_c.py defines controlled pixel labels and initial RGB-D evaluation.",
"slam_reliability/rgbd_backend.py, c_v3.py, c_v5.py, c_v7.py, evaluation/matrix.py, evaluation/metrics.py, and baselines/opencv.py define geometry, sampling, baseline calls, losses, and aggregation.",
"slam_reliability/v11/head_data.py, risk_heads.py, value_heads.py, dispatch.py, oracles.py, candidates.py, and online.py define the current pipeline. experiments/run_v11_heads.py, scripts/diagnose_v11_heads.py, and scripts/audit_v11_heads.py produce and verify outputs.",
"slam_reliability/contracts/dataset.py, dataset_v9.py, and evaluation/recordings.py define acquisition contracts and loading. Initial subset manifests are under provenance/.",
"requirements-v10-lock.txt fixes the dependency set; its SHA-256 is preserved in Appendix D.",
"docs/PORTABLE_WORKSPACE.md specifies rebuilding the environment, restoring Git history, relocated-data verification, and the limits of historical runner portability.",
"E:/SLAM-ABC/verification/ contains FINAL_HANDOFF.json, RESTORE_TEST.json, RUNTIME_IDENTITY.json, and PORTABLE_DATA_VERIFICATION.json. These are external local verification records, not Git-hosted artifacts.",
"Main run 46461628937 and v11 run 46461629567 completed successfully at the code snapshot. These are CI records, not new image-level performance evaluations.",
"docs/V11_NEXT_EXPERIMENT_PROTOCOL.md specifies the unexecuted admission/ranking study and the maximum 210-fit, four-hour, 4-GiB budget.",
"LICENSE, PRIVATE_REPOSITORY.md, DATA_LICENSES.md, and THIRD_PARTY.md distinguish project access from external data and software terms.",
"results/v7_trajectory/, v7_b/, v8_profiles/, and v9_pregate/ preserve pair, trajectory, intervention, profile, and computation summaries.",
"results/v10_baselines/sparse_diagnostics/ contains selected_record_metrics.csv, paired_record_statistics.csv, and diagnostic_summary.json.",
"results/v10_baselines/cross_family/CROSS_FAMILY_DECISION.json and compact/V10_COMPACT_SUMMARY.json record the direct/sparse comparison.",
"results/v10_baselines/sparse_blind/ and open3d_blind/ contain summary and completion records; calibration records identify the frozen baseline configuration.",
"The saved model_lineage_verification.json compares the initial archive member results/rgbd_c_frozen_models.json with the current beta_functional_nominal arrays after replacing only the intercept. Appendix D gives the hashes and exact serialization."
]
refs=["# References and project evidence {#references}",
"## Primary research and official documentation",
"External references establish scientific context, dataset conventions, or API definitions. Their reported performance is not presented as a reproduced project result. Access and evidence cutoff: 30 November 2026."]
rtitles={
'R01':'TUM RGB-D benchmark official dataset documentation',
'R02':'TUM RGB-D benchmark file formats',
'R03':'OpenCV 4.10.0 Perspective-n-Point pose computation',
'R04':'Rabiee S and Biswas J. IV-SLAM: Introspective Vision for Simultaneous Localization and Mapping. Proceedings of CoRL, PMLR 155, 2021, pp. 1100–1109.',
'R05':'De Maio A and Lacroix S. Simultaneously Learning Corrections and Error Models for Geometry-based Visual Odometry Methods. 2020. arXiv:2007.14943.',
'R06':'Messikommer N, Cioffi G, Gehrig M and Scaramuzza D. Reinforcement Learning Meets Visual Odometry. ECCV, 2024. arXiv:2407.15626.',
'R07':'Hu Y and Leus G. On a unified framework for linear nuisance parameters. EURASIP Journal on Advances in Signal Processing, 2017, article 4.',
'R08':'El Ghaoui L and Lebret H. Robust Solutions to Least-Squares Problems with Uncertain Data. SIAM Journal on Matrix Analysis and Applications, 1997.',
'R09':'Barath D, Cavalli L and Pollefeys M. Learning To Find Good Models in RANSAC. CVPR, 2022.',
'R10':'Parikh N and Boyd S. Proximal Algorithms. 2014.',
'R11':'Angelopoulos A N, Bates S, Candès E J, Jordan M I and Lei L. Learn then Test: Calibrating Predictive Algorithms to Achieve Risk Control. arXiv:2110.01052.',
'R12':'Mur-Artal R and Tardós J D. ORB-SLAM2: an Open-Source SLAM System for Monocular, Stereo and RGB-D Cameras. arXiv:1610.06475.',
'R13':'Campos C et al. ORB-SLAM3: An Accurate Open-Source Library for Visual, Visual-Inertial and Multi-Map SLAM. arXiv:2007.11898.',
'R14':'Maurer A and Pontil M. Empirical Bernstein Bounds and Sample Variance Penalization. 2009. arXiv:0907.3740.',
'R15':'Open3D 0.19.0 RGBD odometry official documentation'
}
for i in range(1,16):
    k=f'R{i:02d}';url=re.search(r'\]\(([^)]+)\)',source_rows[k][0]).group(1)
    refs += [f"### {k} {{#{k.lower()}}}",f"[{rtitles[k]}]({url})"]
refs += ["## Project evidence register",
"Repository links are pinned to a0db363bc224c85f5f11264005bf0d9595554b61 unless a release or CI run is named. Historical evidence E08–E15 is included under evidence/historical/ in the report package, with filenames and hashes recorded in source/evidence_registry.json. Its links identify report publication reports-v0.11.0-2026-11-30. Other repository and archive access is required where applicable."]
for i,(title,desc) in enumerate(zip(titles,descs),1):
    k=f'E{i:02d}';match=re.search(r'\]\(([^)]+)\)',source_rows[k][0]);url=match.group(1) if match else None
    refs += [f"### {k} {title} {{#{k.lower()}}}",desc+(f"\n\n[Source]({url})" if url else "")]
refs += ["The separate v11 CI record is [run 46461629567](https://github.com/ReviveCoding/slam-abc-reliability/actions/runs/46461629567). The research release is [v0.11.0-alpha.1](https://github.com/ReviveCoding/slam-abc-reliability/releases/tag/v0.11.0-alpha.1)."]
(ROOT/'english_report_references.md').write_text('\n\n'.join(refs)+'\n')
v10=json.loads((ROOT/'english_report_v10_summary_extract.json').read_text())
current=json.loads((ROOT/'english_report_record_extract.json').read_text())['records']
app=["# Appendix C Detailed numerical summaries",
"## C.1 All sparse methods in the frozen blind evaluation",
"Tables C.1 and C.2 reproduce all 17 sparse methods from the original summary. Data comprise six blind recordings and six label/sampler combinations. Rates are recording-equal percentages; they are not raw-row proportions. Repeated losses are averaged within physical pairs before the recorded harm classifications. Stored method identifiers are retained here for reproducibility. [E19][E46][E48]",
"Table C.1. Full sparse-method pair results.",
"| Stored method | Mean loss | Gain, % | Worst gain, % | Harm, % | Severe, % | Failure, % |",
"| --- | ---: | ---: | ---: | ---: | ---: | ---: |"]
for row in v10:
    def f(k,pct=False):return f"{float(row[k])*(100 if pct else 1):.6f}"
    app.append("| "+row['method']+" | "+' | '.join([f('mean_loss'),f('pair_gain',True),f('worst_pair_gain',True),f('pair_harm',True),f('pair_severe',True),f('failure_rate',True)])+" |")
app+=["The mask-LM primary comparator's tiny negative worst-gain value is a floating-point-scale difference, not evidence of a practically measurable loss. Table C.1 preserves its sign at display precision.",
"Table C.2. Full sparse-method segment and runtime results. These segment errors restart after failure or missing reference.",
"| Stored method | Translation RMSE, m | Rotation RMSE, deg | Translation reduction, % | Rotation reduction, % | Time, s/pair |",
"| --- | ---: | ---: | ---: | ---: | ---: |"]
for row in v10:
    vals=[float(row['translation_rmse_m']),float(row['rotation_rmse_deg']),100*float(row['translation_drift_reduction']),100*float(row['rotation_drift_reduction']),float(row['end_to_end_seconds'])]
    app.append("| "+row['method']+" | "+' | '.join(f"{v:.6f}" for v in vals)+" |")
app+=["## C.2 Every recording in the current selector evaluation",
"The following table uses the canonical label/sampler combination only. Gain is relative to the same recording's M loss. Both validation designs use the same ten development recordings under different holdout assignments. [E27]",
"Table C.3. Recording-level current results.",
"| Recording suffix | M mean loss | LORO gain, % | LORGO gain, % | LORO severe | LORGO severe | Failures each |",
"| --- | ---: | ---: | ---: | ---: | ---: | ---: |"]
for seq in sorted(set(r['sequence'] for r in current)):
    rows={(r['design'],r['policy']):r for r in current if r['sequence']==seq}
    m=rows['LORO','M']; l=rows['LORO','constrained'];g=rows['LORGO','constrained']
    assert l['failures']==g['failures']==m['failures']
    app.append(f"| {seq.removeprefix('rgbd_dataset_freiburg3_')} | {float(m['mean_pair_loss']):.8f} | {100*float(l['gain_vs_M']):.6f} | {100*float(g['gain_vs_M']):.6f} | {l['severe_pairs']} | {g['severe_pairs']} | {l['failures']} |")
app+=["The reporting package retains machine-readable extracts of the original summaries, together with figure-generation code. These are result readbacks, not newly fitted or independently rerun models. Full candidate, prediction, policy, and window records remain in E23–E28. The combined report does not treat their many rows as additional independent recordings."]
(ROOT/'english_report_appendix_c.md').write_text(('\n\n'.join(app)+'\n').replace('|\n\n|','|\n|'),encoding='utf-8')
lineage=json.loads((ROOT/'model_lineage_verification.json').read_text())
d=["# Appendix D Source identity and model lineage",
"## D.1 Version and input identity",
"The maintenance/document snapshot is a0db363bc224c85f5f11264005bf0d9595554b61. The scientific release v0.11.0-alpha.1 points to f1ceb0d38db01d1b342a8fe56ef578de1a9a5521. The historical baseline freeze is 7ddbc1d8b0fb96c6739591c1ffdd60dcb78168d5. The head protocol was fixed at fa8710f before fitting. These identifiers refer to different evidence layers. [E16][E17][E19][E30][E31]",
"Sealed split SHA-256:\n\n63ae668b8a4cf50f8e2d3ede15d57e175eb5c47628e3f22339ddbfd48f8dc3cd",
"Dependency lock SHA-256:\n\ne318062fd2d7e7ca283a8a371a7512b9cf3dd1ef100e707f9e575eafa97f920e",
"The raw-data split and acquisition receipts contain every recording's archive, selected-image, subset, and content identity. A matching hash establishes received-content identity; it does not independently authenticate an official publisher checksum or validate the scientific measurement. [E20][E21]",
"## D.2 Initial correction coefficients and current frozen arrays",
"The original archive SHA-256 is:\n\n"+lineage['source_archive_sha256'],
"The archive member slam_reliability_pilot/results/rgbd_c_frozen_models.json has SHA-256:\n\n"+lineage['source_member_sha256'],
"For each preserved seed, the robust_linear coefficient matrix has shape 5 by 2. Replacing only its first row with (0,0), preserving rows 1 through 4, and serializing as contiguous row-major little-endian float64 bytes gives the same array hash as beta_functional_nominal in the corresponding current NPZ. File-container hashes and coefficient-array hashes are separate checks. [E09][E32][E49]"]
for r in lineage['rows']:
    d += [f"### Seed {r['seed']}",f"Coefficient-array SHA-256:\n\n{r['transformed_source_array_sha256']}",f"Current NPZ SHA-256:\n\n{r['current_npz_sha256']}"]
d+=["All five arrays match. This verifies the saved coefficient lineage; it does not rerun the original estimation procedure or independently refit the current risk and value models.",
"## D.3 Linking a claim to an experimental row",
"A reproducible join uses recording identity, physical pair, label seed, sampler seed, action, validation design, and horizon as appropriate. Reference availability and input hash must also agree. Candidate transforms feed offline targets; risk and value predictions feed dispatch; chronological decisions feed rolling evaluation; recording summaries feed the advancement checks. A matching filename alone is insufficient evidence of the same experiment. [E23–E30]"]
(ROOT/'english_report_appendix_d.md').write_text('\n\n'.join(d)+'\n')
print(json.dumps({'references':len(refs),'sparse_methods':len(v10),'current_recordings':len(set(r['sequence'] for r in current))}))
