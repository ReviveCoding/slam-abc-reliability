from pathlib import Path
import json

ROOT = Path(__file__).resolve().parent
OUT = ROOT.parent
OUT.mkdir(exist_ok=True)
REPO = 'https://github.com/ReviveCoding/slam-abc-reliability'
SHA = 'a0db363bc224c85f5f11264005bf0d9595554b61'
BASE = f'{REPO}/blob/{SHA}/'
TREE = f'{REPO}/tree/{SHA}/'
REPORT = 'https://github.com/ReviveCoding/slam-abc-reliability/blob/reports-v0.11.0-2026-11-30/docs/reports/SLAM_ABC_Comprehensive_Technical_Report_EN.md'
ARCHIVE = 'https://github.com/ReviveCoding/slam-abc-reliability/blob/reports-v0.11.0-2026-11-30/docs/reports/evidence/historical/SLAM_ABC_Implementation_and_Experiments.zip'

def bullet(title, text, keywords, source):
    return {'title': title, 'text': text, 'keywords': keywords, 'source': source}

data = {
 'title': 'SLAM-ABC Reliability',
 'subtitle': 'Resume Brief',
 'date': '30 November 2026',
 'overview': [
  'A research software framework for visual pose estimation with components for observation-bias correction, uncertainty-aware pose updates, and selective computation, evaluated in controlled simulations and RGB-D experiments.',
  'The project comprises A for robust pose recovery, B for intervention and keyframe decisions, and C for observation correction under uncertain reference labels. The Balanced policy selects between partial and full correction using persistent disagreement between candidate poses.',
  'Contribution scope: mathematical formulation, algorithm design, Python implementation, RGB-D data preparation, model fitting and calibration, experimental evaluation, statistical analysis, automated verification, and reproducible release packaging.'
 ],
 'representative': [
  bullet('Temporal pose selection',
   'Developed the Balanced temporal pose selector to reduce accumulated odometry error using nuisance-aware observation correction and hysteresis over candidate pose disagreement, reducing recording-equal mean segment translation and rotation RMSE by 59.86% and 64.24% versus a prespecified fixed-mask Levenberg-Marquardt baseline on six held-out TUM RGB-D recordings with controlled injected bias.',
   ['Visual odometry', 'Robust estimation', 'Temporal hysteresis', 'Perspective-n-Point', 'Levenberg-Marquardt', 'TUM RGB-D'], 'S2'),
  bullet('Selective computation',
   'Optimized pose-candidate evaluation to reduce solver calls using logistic gating with correspondence and motion-history features, reducing full-correction computations by 24.80% while retaining 99.83% of pair-loss improvement and over 99% of translation and rotation improvement relative to ungated Balanced on average across six TUM RGB-D development recordings with injected observation bias.',
   ['Adaptive computation', 'Logistic regression', 'Feature engineering', 'Motion history', 'Recording-level validation', 'Compute-accuracy tradeoffs'], 'S3')
 ],
 'options': [
  bullet('Robust observation correction',
   'Developed a robust linear correction model to recover pixel displacements from noisy reference labels using nuisance removal and bounded-leakage minimax estimation, reducing correction MSE by 93.25% to 0.009914 px² versus 0.146826 px² for contrast generalized least squares on 198 held-out TUM RGB-D frame pairs with controlled injected bias across five label-noise seeds.',
   ['Robust linear estimation', 'Generalized least squares', 'Nuisance elimination', 'Minimax optimization', 'RGB-D correspondence correction'], 'S4'),
  bullet('Robust pose recovery',
   'Designed robust pose-update optimization to recover useful observation information using conditional second moments and positive-semidefinite constrained projected gradients, reducing mean weighted pose loss by 17.78% from 0.062824 to 0.051657 versus uncorrected estimates across 240 synthetic test routes with shared static noise and exact references.',
   ['Conditional moments', 'Robust optimization', 'Positive-semidefinite constraints', 'Projected gradient methods', 'Pose estimation'], 'S4'),
  bullet('Delay-aware intervention policy',
   'Developed an intervention policy to increase valid, timely tracking using direct effect prediction and paired state rollouts, increasing mean qualified tracking duration by 24.43% from 6.817 to 8.482 seconds versus the baseline scheduling policy across 72 synthetic 12-second routes with processing delays and resource constraints.',
   ['Sequential decision making', 'Intervention-effect prediction', 'Discrete-time simulation', 'State cloning', 'Resource-constrained scheduling'], 'S4'),
  bullet('Keyframe intervention',
   'Built a keyframe intervention policy to extend accurate tracking using hurdle regression and matched continuation rollouts, adding an average of 0.483 seconds per recording within 5 cm and 5 degrees of reference pose versus a fixed risk heuristic in retrospective leave-one-recording-out replay across six TUM RGB-D development recordings.',
   ['Keyframe selection', 'Hurdle models', 'Paired counterfactual replay', 'Logistic regression', 'Policy evaluation'], 'S5'),
  bullet('Learned risk and value selection',
   'Built a pose-action selector to improve correction decisions using calibrated logistic risk models, finite-horizon ridge value estimates, and computation-aware dispatch, reducing recording-equal mean pair loss by 2.72% and severe-degradation events by 61.54% from 39 to 15 versus Balanced in leave-one-recording-out evaluation of 2,381 transitions from ten TUM RGB-D development recordings with one fixed label/sampler seed pair.',
   ['Risk modeling', 'Value regression', 'Probability calibration', 'Cost-aware decisions', 'Grouped validation', 'scikit-learn'], 'S6'),
  bullet('Geometrically constrained partial correction',
   'Designed fixed-mask partial correction to improve pose reliability using correspondence support, inlier overlap, conditioning, and displacement checks, reducing mean pose loss in all ten development recordings versus a fixed-mask refinement baseline and recording zero severe-degradation events across 2,381 reference-covered TUM RGB-D transitions with one fixed label/sampler seed pair.',
   ['Geometric admissibility', 'Partial correction', 'Inlier consistency', 'Jacobian conditioning', 'Nonlinear pose refinement', 'Reliability evaluation'], 'S6'),
  bullet('Calibrated action-risk prediction',
   'Calibrated action-risk classifiers to estimate severe pose-degradation probability using logistic regression and separate-record calibration, achieving a 6.46% lower severe-event Brier score of 0.006411 versus 0.006854 for histogram gradient boosting in leave-one-recording-out evaluation of 19,048 action opportunities from ten TUM RGB-D development recordings.',
   ['Logistic regression', 'Sigmoid calibration', 'Brier score', 'Rare-event modeling', 'Calibration partitions', 'Histogram gradient boosting'], 'S7'),
  bullet('RGB-D data engineering',
   'Built a reproducible RGB-D data pipeline to prepare consistent geometry inputs using timestamp alignment, depth validation, reference-pose interpolation, and SHA-256 provenance, producing 2,400 synchronized frames and 2,381 reference-covered transitions across ten TUM recordings.',
   ['RGB-D data processing', 'Timestamp association', 'Pose interpolation', 'Data validation', 'Content hashing', 'Dataset provenance'], 'S8'),
  bullet('Frozen baseline benchmarking',
   'Engineered a pose-estimation benchmark to compare correction policies with standard solvers using an 82-configuration calibration search, frozen settings, and six label/sampler combinations, evaluating 17 sparse configurations in 146,268 method-pair-repeat records across six held-out TUM RGB-D recordings.',
   ['Benchmark design', 'Hyperparameter selection', 'Frozen evaluation', 'OpenCV', 'Repeated experiments', 'Recording-level aggregation'], 'S2'),
  bullet('Deterministic hypothesis evaluation',
   'Implemented reproducible pose-hypothesis evaluation to control sampling variation using physical correspondence identifiers, explicit schedules, and deterministic tie handling, sharing 48 six-correspondence sample sets for EPnP estimation between uncorrected and full-correction candidates in paired TUM RGB-D experiments across six label/sampler combinations.',
   ['Deterministic sampling', 'EPnP', 'Consensus estimation', 'Physical data identifiers', 'Paired experiments', 'Reproducible computer vision'], 'S9'),
  bullet('Paired statistical analysis',
   'Built statistical comparison tooling to quantify variation across recordings using 50,000 recording-bootstrap resamples, exact sign-flip tests, and Holm correction, producing confidence intervals and adjusted tests for 34 secondary comparisons across six held-out TUM RGB-D recordings.',
   ['Cluster bootstrap', 'Paired inference', 'Exact permutation tests', 'Multiple-comparison correction', 'Experimental statistics'], 'S2'),
  bullet('Experiment auditability',
   'Developed an experiment audit pipeline to verify result consistency using hashed input joins and independent reconstruction of targets, chronological decisions, and summary metrics, linking 535,360 stored risk, value, and policy records across 15 validation folds to frozen inputs for the ten-recording TUM RGB-D study.',
   ['Artifact provenance', 'SHA-256', 'Deterministic replay', 'Data lineage', 'Metric reconciliation', 'Validation automation'], 'S10'),
  bullet('Regression testing and continuous integration',
   'Implemented numerical and data-contract tests to preserve research-software correctness using pytest and GitHub Actions, achieving 376 passing tests and automated dependency verification, evidence restoration, and result audits on both main and experimental branches of the Python RGB-D research stack.',
   ['Python', 'pytest', 'GitHub Actions', 'Regression testing', 'Contract testing', 'JUnit reports', 'Dependency validation'], 'S11'),
  bullet('Offline reproducibility and recovery',
   'Packaged a portable research workspace to support continued development using Git bundles, pinned Python dependencies, offline wheels, and content manifests, verifying offline restoration and all ten TUM recordings in an 11.24 GB workspace containing 20,198 durable files.',
   ['Reproducible environments', 'Git bundles', 'Offline installation', 'Python virtual environments', 'PowerShell', 'Recovery verification'], 'S12')
 ],
 'skills': [
  ['Programming Languages and Libraries', 'Python', 'Implemented estimation modules, experiment runners, data loaders, policy evaluation, and audit tools.'],
  ['Programming Languages and Libraries', 'NumPy and SciPy', 'Performed matrix factorization, numerical optimization, rotation operations, uncertainty calculations, and scientific simulation.'],
  ['Programming Languages and Libraries', 'pandas', 'Joined candidate and prediction records, grouped repeated observations, and generated recording-level summaries.'],
  ['Programming Languages and Libraries', 'scikit-learn', 'Fitted ridge, logistic, and histogram gradient-boosting models for pose errors, intervention effects, action risk, and value.'],
  ['Machine Learning Modeling and Algorithms', 'Conditional-moment estimation and geometry-conditioned regression', 'Modeled correlations between baseline pose error and observation innovations and compared geometry-specific recovery predictors.'],
  ['Machine Learning Modeling and Algorithms', 'Nuisance elimination and functional estimability', 'Used contrasts, whitening, singular value decomposition, null-space checks, and column scaling to identify estimable correction targets.'],
  ['Machine Learning Modeling and Algorithms', 'Generalized least squares and best linear unbiased estimation', 'Constructed covariance-weighted correction estimators subject to signal-preservation and nuisance-removal constraints.'],
  ['Machine Learning Modeling and Algorithms', 'Direct effect regression and hurdle models', 'Predicted intervention effects and decomposed sparse keyframe benefits into event probability, sign, and magnitude.'],
  ['Machine Learning Modeling and Algorithms', 'Action-specific classification and finite-horizon value regression', 'Predicted risk and the effect of an initial action over 3, 5, and 10 transitions using fixed continuation targets.'],
  ['Machine Learning Modeling and Algorithms', 'Temporal hysteresis and exponential smoothing', 'Selected correction modes from persistent translation and rotation disagreement and smoothed direction history.'],
  ['Data Processing and Data Quality', 'RGB-D synchronization and reference interpolation', 'Associated RGB/depth timestamps, converted depth to metres, interpolated reference poses, and recorded reference availability.'],
  ['Data Processing and Data Quality', 'Correspondence filtering and controlled bias generation', 'Applied descriptor ratio filtering, target deduplication, depth checks, and known pixel-displacement perturbations.'],
  ['Data Processing and Data Quality', 'Grouped weak labels, anchors, and covariance calibration', 'Generated controlled weak labels and anchors with shared offsets, leakage, and noise, and calibrated covariance models using repeated-noise differences.'],
  ['Data Processing and Data Quality', 'Targeted and random checkpoint sampling', 'Collected intervention branches at targeted and randomly selected checkpoints for effect learning and recording-level policy evaluation.'],
  ['Data Processing and Data Quality', 'Fit-only preprocessing and recording-balanced weights', 'Applied weighted-median imputation, missingness indicators, weighted standardization, and feature clipping within fitting partitions.'],
  ['Data Processing and Data Quality', 'Feature allowlists and temporal information boundaries', 'Restricted learned risk and value inputs to available correspondence and baseline-motion information and preserved chronological state.'],
  ['Data Processing and Data Quality', 'SHA-256 manifests and structured experiment artifacts', 'Linked archives, selected images, subsets, models, and outputs using hashes and CSV, JSON, compressed CSV, and NPZ records.'],
  ['Evaluation Benchmarking and Experimental Design', 'Frozen calibration and held-out recording evaluation', 'Selected standard baselines on calibration recordings and evaluated fixed configurations on separate recordings.'],
  ['Evaluation Benchmarking and Experimental Design', 'Nested grouped validation', 'Separated fitting, calibration, tuning, and evaluation in leave-one-recording-out and leave-one-motion-group-out designs.'],
  ['Evaluation Benchmarking and Experimental Design', 'Explicit sampling schedules and paired controls', 'Shared physical correspondence subsets across matched candidates and controlled label/sampler combinations.'],
  ['Evaluation Benchmarking and Experimental Design', 'Paired counterfactual replay', 'Cloned complete states and compared intervention branches using common inputs, continuation policies, budgets, and endpoints.'],
  ['Evaluation Benchmarking and Experimental Design', 'Pose and decision metrics', 'Computed pixel MSE, weighted pose loss, segment RMSE, endpoint loss, qualified tracking time, Brier score, ECE, and event rates.'],
  ['Statistics Calibration and Optimization', 'Recording and seed-cluster bootstrap', 'Estimated uncertainty using the recording or fitted-design cluster as the resampling unit.'],
  ['Statistics Calibration and Optimization', 'Exact sign-flip tests and Holm correction', 'Performed paired permutation and sign tests and controlled the declared family of secondary comparisons.'],
  ['Statistics Calibration and Optimization', 'Sigmoid calibration and Wilson upper estimates', 'Calibrated probabilities on separate recordings and computed Wilson risk-upper estimates using weighted effective counts.'],
  ['Statistics Calibration and Optimization', 'Signed-residual quantile adjustment', 'Adjusted action values by subtracting the positive part of the recording-balanced 80th percentile of all signed prediction-minus-target calibration residuals.'],
  ['Statistics Calibration and Optimization', 'PSD-constrained accelerated projected gradients', 'Optimized full and diagonal pose-recovery operators under contraction and trace constraints, with numerical gap checks.'],
  ['Statistics Calibration and Optimization', 'Bounded-leakage minimax and Frank-Wolfe dual optimization', 'Balanced random error and bounded nuisance leakage while checking primal-dual gaps and original linear constraints.'],
  ['Statistics Calibration and Optimization', 'Convex error sets and support functions', 'Computed admissible pose-update gains using bounded uncertainty, unbounded directions, Euclidean projection, and endpoint checks.'],
  ['Statistics Calibration and Optimization', 'Robust weighted Gauss-Newton and Huber penalties', 'Implemented and evaluated soft inlier weighting, scale adaptation, backtracking, and robust nonlinear pose refinement.'],
  ['Statistics Calibration and Optimization', 'Custom Huber regression and L-BFGS-B', 'Implemented the Huber objective and analytic gradients for intervention-value regression using the SciPy L-BFGS-B optimizer.'],
  ['ML Systems Inference and Performance Engineering', 'Candidate generation and cost-aware dispatch', 'Constructed eight legal pose actions and combined calibrated risk, value estimates, geometry cost, deterministic ties, and fallback.'],
  ['ML Systems Inference and Performance Engineering', 'Adaptive computation and feature-based gating', 'Predicted when full candidate estimation was needed from correspondence, residual, and motion-history features.'],
  ['ML Systems Inference and Performance Engineering', 'Finite-state scheduling simulation', 'Modeled queued work, processing, reflection, cooldown, refusal, and cancellation to evaluate intervention timing.'],
  ['ML Systems Inference and Performance Engineering', 'Runtime instrumentation and concurrency controls', 'Measured declared geometry intervals and process memory and controlled recording workers and numerical-library threads.'],
  ['ML Systems Inference and Performance Engineering', 'Exact and beam search diagnostics', 'Compared constrained candidate paths with exact short-horizon search and beam search and separated admission and selection regret.'],
  ['Software Engineering Testing and Reliability', 'pytest regression and contract tests', 'Verified geometry, feature restrictions, fold isolation, target construction, action fallback, and chronological execution.'],
  ['Software Engineering Testing and Reliability', 'Independent saved-output audits', 'Reconstructed targets, decisions, and reported summaries from stored inputs and predictions and checked output identities.'],
  ['Software Engineering Testing and Reliability', 'GitHub Actions and JUnit XML reporting', 'Automated frozen-environment checks, evidence restoration, full tests, audits, and verification artifact retention.'],
  ['Software Engineering Testing and Reliability', 'Numerical validation and model lineage', 'Checked finite values, positive depth, valid rotations, rank and constraint residuals, and all five frozen coefficient arrays.'],
  ['Tools Infrastructure and Execution Environments', 'Git and GitHub releases', 'Versioned code and evaluation protocols and preserved research checkpoints, release assets, checksums, and complete history.'],
  ['Tools Infrastructure and Execution Environments', 'CPython virtual environments and offline wheelhouses', 'Locked scientific dependencies and rebuilt a portable Windows x64 runtime from local installation assets.'],
  ['Tools Infrastructure and Execution Environments', 'PowerShell and command-line automation', 'Automated environment setup, data verification, archive checks, and restoration from local Git bundles.'],
  ['Tools Infrastructure and Execution Environments', 'Reproduction protocols and portable workspace design', 'Documented data preparation, execution, audit commands, model identities, and offline continuation procedures.'],
  ['Domain-Specific Methods', 'OpenCV ORB and binary descriptor matching', 'Extracted image features, performed Hamming nearest-neighbor matching, and projected registered depth into 3D-2D correspondences.'],
  ['Domain-Specific Methods', 'EPnP P3P AP3P iterative PnP and RANSAC', 'Generated and benchmarked sparse relative-pose hypotheses under controlled correspondences and sampling settings.'],
  ['Domain-Specific Methods', 'Levenberg-Marquardt and inlier-mask refinement', 'Compared fixed-mask partial correction, inlier hysteresis, and full hypothesis re-estimation.'],
  ['Domain-Specific Methods', 'Rigid transforms and SO(3) geometry', 'Managed transform direction, composed relative poses, applied rotation exponential/logarithm maps, and measured endpoint errors.'],
  ['Domain-Specific Methods', 'Open3D color and hybrid RGB-D odometry', 'Executed direct RGB-D baselines and summarized their pose, tracking, and runtime measurements.']
 ],
 'summary': [
  ['Programming and tools', 'Python, NumPy, SciPy, pandas, scikit-learn, OpenCV, Open3D, pytest, Git, GitHub Actions, PowerShell.'],
  ['Modeling and optimization', 'Robust estimation, generalized least squares, nuisance elimination, minimax optimization, projected gradients, L-BFGS-B, convex error sets, ridge, Huber and logistic regression, hurdle models, histogram gradient boosting.'],
  ['Computer vision and decisions', 'RGB-D processing, ORB, feature matching, PnP, RANSAC, Levenberg-Marquardt, robust Gauss-Newton, SO(3), temporal hysteresis, risk calibration, finite-horizon value modeling, adaptive computation.'],
  ['Evaluation and reproducibility', 'Grouped cross-validation, paired counterfactual replay, cluster bootstrap, exact permutation tests, Holm correction, Brier score, ECE, deterministic sampling, SHA-256 provenance, artifact audits, offline environment restoration.']
 ],
 'sources': [
  {'id':'S1','title':'Comprehensive technical report','scope':'Project overview, implementation, skills, and evidence register. Sections 3 through 8; Appendices A through F.','links':[['SLAM-ABC Reliability Comprehensive Technical Report',REPORT]]},
  {'id':'S2','title':'Frozen baseline evaluation and statistical comparison','scope':'Representative 1 and Options 9 and 11. Report Section 8.3 and Tables C.1 and C.2; original summary and paired statistics. RMSE percentages compare recording-equal mean RMSE values.','links':[['Baseline protocol',BASE+'docs/V10_BASELINE_PROTOCOL.md'],['Sparse summary',BASE+'results/v10_baselines/sparse_blind/summary.csv'],['Execution receipt',BASE+'results/v10_baselines/sparse_blind/completion.json'],['Paired statistics',BASE+'results/v10_baselines/sparse_diagnostics/paired_record_statistics.csv']]},
  {'id':'S3','title':'Computation selection','scope':'Representative 2. Report Section 8.2; stored computation reduction and improvement-retention summaries.','links':[['Computation-gate results',BASE+'results/v9_pregate/summary.json']]},
  {'id':'S4','title':'Original estimation and intervention experiments','scope':'Options 1 through 3. Report Sections 3.1, 4.2, 4.4, 4.5, and 8.1, including Table 8.1. Archive members: results/rgbd_c_summary.json, results/a_summary.json, and results/b_summary.json. Option 3 compares with the original native scheduling policy.','links':[['Original implementation and experiment archive',ARCHIVE]]},
  {'id':'S5','title':'Keyframe policy replay','scope':'Option 4. Six-recording retrospective evaluation with one additional intervention at most per recording; the two Freiburg2 recordings use the first 120 frames.','links':[['Recording-level results',BASE+'results/v7_b/whole_route_loro.csv'],['Policy evaluation implementation',BASE+'experiments/run_b_v7_policy_eval.py']]},
  {'id':'S6','title':'Risk and value selection and partial correction','scope':'Options 5 and 6. Report Sections 5.3 through 5.6 and 8.4, Table 8.5; label/sampler seeds 11/101. Severe events use a composite pose-loss increase greater than 0.001 against the uncorrected estimate.','links':[['Policy summaries and recording results',TREE+'results/v11_validity_risk_value/selector'],['Geometric-rule evaluation',TREE+'results/v11_validity_risk_value/trust_region'],['Learning and validation protocol',BASE+'docs/V11_HEAD_PROTOCOL.md']]},
  {'id':'S7','title':'Action-risk calibration','scope':'Option 7. Report Section 5.4 and Table 8.6. Brier comparison uses the leave-one-recording-out severe-event outputs.','links':[['Risk predictions and metrics',TREE+'results/v11_validity_risk_value/risk']]},
  {'id':'S8','title':'Dataset construction and provenance','scope':'Option 8. Report Section 3; ten recordings with 240 selected RGB-D frames each.','links':[['Acquisition and readiness receipt',BASE+'results/v10_baselines/data/ACQUISITION_AND_READINESS_RECEIPT.json'],['Dataset contract',BASE+'slam_reliability/contracts/dataset.py']]},
  {'id':'S9','title':'Geometry and deterministic sampling','scope':'Option 10 and geometry skills. Report Sections 5.2 and 6.2; explicit physical-ID subsets, scoring, and refinement.','links':[['Geometry implementation',BASE+'slam_reliability/c_v3.py'],['Paired evaluation matrix',BASE+'slam_reliability/evaluation/matrix.py'],['RGB-D backend',BASE+'slam_reliability/rgbd_backend.py']]},
  {'id':'S10','title':'Stored-output audit','scope':'Option 12. Report Section 6.3 and Appendix E. Audited record counts: 114,720 risk, 344,160 value, and 76,480 policy rows.','links':[['Final audit record',BASE+'results/v11_validity_risk_value/audit/FINAL_AUDIT.json'],['Audit implementation',BASE+'scripts/audit_v11_heads.py']]},
  {'id':'S11','title':'Tests and continuous integration','scope':'Option 13. Report Table E.1 records the 376-test maintenance and restoration result; the Windows workflow verifies main and experimental branches.','links':[['Verification workflow',BASE+'.github/workflows/v11-ci.yml'],['Experimental-branch CI run',REPO+'/actions/runs/46461629567'],['Report verification table',REPORT]]},
  {'id':'S12','title':'Portable workspace and restoration','scope':'Option 14. Report Section 6.3 and Appendix E; E:/SLAM-ABC/verification/FINAL_HANDOFF.json and PORTABLE_DATA_VERIFICATION.json. The 11.24 GB figure is the decimal-size durable workspace inventory.','links':[['Portable workspace instructions',BASE+'docs/PORTABLE_WORKSPACE.md'],['Report restoration evidence',REPORT]]}
 ],
 'source_note': 'Evidence date: 30 November 2026. Repository references identify source snapshot '+SHA+'.'
}

(ROOT/'brief_report_content.json').write_text(json.dumps(data,indent=2,ensure_ascii=False)+'\n',encoding='utf-8')
print(json.dumps({'representative_bullets':len(data['representative']),'additional_bullets':len(data['options']),'skills':len(data['skills']),'sources':len(data['sources'])}))
