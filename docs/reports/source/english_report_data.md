## 3. Data and Evidence Lineage

### 3.1 Real observations, controlled perturbations, and derived targets

SLAM-ABC uses three distinct evidence layers: controlled simulations of estimation and intervention problems; real TUM RGB-D images, depth maps, and reference poses; and synthetic perturbations applied to correspondences extracted from those recordings. Candidate poses, risk labels, and horizon values are derived from these inputs. Real imagery supplies realistic matching and geometry, while the injected component has known construction. This distinction limits what the experiments establish about naturally occurring feature bias. [E08][E09][E23][E35][E38]

The initial A experiments generated shared and local reference errors under beneficial, harmful, mixed-axis, and weak-signal conditions. Their training, calibration, and test partitions contained 960, 720, and 960 original routes, respectively, across three seeds and four regimes. B simulated texture, motion, load, and processing delay on 12-second routes with 0.1-second inputs; its partitions contained 96 training, 36 calibration, 72 primary test, and 36 shifted-condition routes. The 4,498 paired checkpoints were repeated opportunities within routes. Initial synthetic C experiments combined known signal, shared offsets, bounded leakage, and random measurement noise, with 80 training routes, 200 calibration routes, 80 test routes, and 40 anchor identifiers. Its 51,200 evaluation rows included repeated noise draws within five fitted-design seed clusters. None of these row counts represents an equal number of independent physical environments. [E08][E09][E33][E34][E35]

The initial real-image C experiment trained on `rgbd_dataset_freiburg1_xyz`, calibrated on `rgbd_dataset_freiburg1_rpy`, and opened `rgbd_dataset_freiburg1_desk` for evaluation after freezing the models. The selected frame counts were 240, 240, and 199, giving 198 adjacent test transitions on desk. The manifest's 240-frame limit was a cap. Selection used every third RGB frame and a maximum RGB-depth timestamp difference of 20 ms. These recordings subsequently became development evidence. [E08][E09][E38]

For the injected-bias study, source-image coordinates and depth define

\[
\phi=\left[1,k,k\frac{u-c_x}{f_x},k\frac{v-c_y}{f_y},k\frac{z}{4}\right],
\qquad
\Theta_{\mathrm{inj}}=
\begin{bmatrix}
0&0\\3&-2.2\\1&0.5\\-0.6&0.8\\0.5&-0.3
\end{bmatrix}.
\]

The target pixel receives the displacement \(\phi\Theta_{\mathrm{inj}}\). The strength \(k\) is known by construction. Sixty-four source groups at strengths 0, 0.5, and 1 yield 192 weak vector labels, supplemented by 20 vector anchors. Weak-label noise, anchor noise, and shared group offsets have standard deviations of 0.10, 0.50, and 4.0 pixels. Leakage coefficients are (0.75, −0.60), with an assumed radius of 1.0 per output; covariance inflation is 1.5 and anchor ridge regularization is 0.001. Label seeds are 11, 23, 37, 53, and 71. [E09][E35]

These labels and repeated calibration-noise differences are simulated measurements. The original detected target pixel identifies the added component but remains subject to natural detection and matching error. Source selection precedes label generation and does not filter on PnP success or pose ground truth. External poses are used for offline evaluation after model freezing. The construction supports controlled identifiability and robustness tests, while natural bias estimation requires additional evidence. [E09][E35]

### 3.2 Recording inventory and changes in evaluation role

Version 10 introduced ten Freiburg3 recordings, with four assigned to calibration and six to blind evaluation of frozen methods. Each recording contributes 240 uniformly selected RGB-D frames and 239 scheduled transitions. Version 11 reused all ten for development. Their historical blind designation remains relevant to the v10 comparison, but none is eligible for v11 confirmation. Further seeds or corruptions of these recordings do not restore independence. [E16][E19][E20][E21]

Table 3.1. Current recording inventory. Every identifier has the prefix `rgbd_dataset_freiburg3_`. Failures refer to the current canonical N baseline, not the acquisition-readiness solver.

| Identifier suffix | v10 role | Motion group | Reference-covered transitions | Missing-reference pair | N failures |
| --- | --- | --- | ---: | --- | ---: |
| sitting_static | Calibration | static | 238 | 1 | 0 |
| sitting_xyz | Calibration | xyz | 238 | 1 | 3 |
| walking_static | Calibration | static | 237 | 1, 239 | 0 |
| walking_xyz | Calibration | xyz | 239 | None | 17 |
| sitting_rpy | Blind | rpy | 238 | 1 | 24 |
| sitting_halfsphere | Blind | halfsphere | 238 | 1 | 10 |
| walking_rpy | Blind | rpy | 239 | None | 21 |
| walking_halfsphere | Blind | halfsphere | 238 | 1 | 4 |
| nostructure_texture_far | Blind | mixed | 238 | 1 | 2 |
| structure_texture_far | Blind | mixed | 238 | 239 | 0 |
| Total | 4 calibration, 6 blind | Five groups | 2,381 | 9 transitions | 81 |

The eight sitting/walking archives were acquired from the `lumpin/monst3r_data` Hugging Face mirror of TUM data. The two texture-far archives came from TUM's official webshare endpoint. Archive, subset metadata, selected images, and split receipts are bound by SHA-256. These hashes identify the received content; they are not presented as independent authentication against officially published checksums. [E20][E21][E38][E44]

Two acquisition amendments are preserved. The first replaced planned `fr3_long_office` and `fr2_pioneer_slam` downloads because their large archives were slow to acquire, before extraction or evaluation. The second replaced `rgbd_dataset_freiburg3_nostructure_notexture_far` after it failed preregistered readiness checks, before correction or baseline loss comparison. Its mean correspondence count was 9.2353 against a minimum of 40, and its baseline validity fraction was 0.684874 against a minimum of 0.8. The rejected archive and inspection record remain available. Consequently, the evaluated population is conditional on readiness, with limited evidence for extremely texture-poor scenes. [E21]

### 3.3 Preparation, quality checks, and reference coverage

Candidate RGB-depth associations require timestamp differences no greater than 20 ms and a reference timestamp within 30 ms. The current subsets uniformly select 240 candidates; the earlier stride-three rule is not reapplied. Structural checks require strictly increasing timestamps, RGB-depth association and reference coverage of at least 90%, at least 101 associated frames, no missing indexed images, and no duplicate indexed RGB file bytes. Timestamp normalization retains the first duplicate entry; one duplicate ground-truth timestamp was removed from walking_static. These checks do not establish error-free depth, feature matches, or physical reference poses. [E19][E21][E38]

Readiness additionally requires at least 100 reference-covered transitions with eight or more correspondences, mean correspondence count at least 40, baseline pose validity at least 80%, and verified intrinsics, depth scale, and runtime logging. All ten retained recordings passed. The receipt field `valid_physical_pairs` includes the eight-correspondence condition, whereas `timed_pairs` counts reference-covered transitions. Neither should be confused with current canonical estimator failures. [E19][E20][E21][E38]

Depth values are converted from unsigned 16-bit PNG values to metres by division by 5,000. The project uses the registered-depth ROS intrinsics \(f_x=f_y=525\), \(c_x=319.5\), and \(c_y=239.5\). Correspondence depths must lie strictly between 0.2 and 6 m. Extraction uses ORB with 1,800 requested features and FAST threshold 15, Hamming two-neighbour matching, a 0.75 ratio test, and target-descriptor deduplication. Source depth supplies 3D points; corresponding target pixels supply 2D observations. [E36][E38][R02][R03]

Reference translation is linearly interpolated and rotation uses SLERP. No pose is extrapolated beyond the reference time range. All nine reference gaps in Table 3.1 arise at selected boundary timestamps that satisfy the 30 ms nearest-reference rule but lie outside the interpolation interval. They are retained in the causal dispatch schedule, with reference-based objectives unavailable. They are not estimator failures. [E23][E38]

The 2,390 scheduled transitions therefore yield 2,381 reference-covered transitions and, separately, 81 canonical baseline failures. Horizons of 3, 5, and 10 count selected transitions. Their scheduled window counts are 2,370, 2,350, and 2,300; reference-covered counts are 2,361, 2,341, and 2,291. Median transition spacing varies approximately from 0.068 to 0.168 seconds across recordings, so equal step horizons span different physical durations. Overlapping windows share observations. [E23][E27][E38]

### 3.4 Access and evidence boundaries

TUM's current notice provides the dataset under CC BY 4.0 unless otherwise stated, with accompanying source code under BSD-2-Clause. The project's private research license is separate. Attribution, derivative-data obligations, and project-code permissions must be considered individually when distributing material. Raw RGB/depth archives are external to the Git source history. [E44][R01]

The evidence reviewed includes initial reports and packages, subsequent analysis documents, current source and result bundles, and the E-drive transfer records. The complete contents of the two earlier conversation links were unavailable. Earlier v2-v6 conclusions are identified where supported by reports without a complete reconstruction of every historical raw run. Current scientific claims take precedence from identifiable code, settings, and result files rather than recollected conversation summaries. [E08][E09][E10][E11][E12][E13][E14][E41]

## 7. Experimental Design and Evaluation Validity

### 7.1 Questions, comparators, and experimental units

The experiments test different questions. Initial A/B/C studies examine assumptions and mechanisms; later development compares correction strength, hypothesis stability, temporal decisions, and computation. The v10 evaluation tests frozen methods on previously unused recordings. Version 11 diagnoses and models risks and action values using those same recordings as development data. Results across these stages therefore do not form a single controlled version-improvement curve. [E08][E15][E19][E23][E29]

The v10 sparse methods share immutable 3D points, injected 2D observations, camera intrinsics, and label/sampler seed combinations. N and F share an explicit 48-subset schedule based on physical correspondence IDs; H refines from N's pose and mask. Standard OpenCV methods receive common pair seeds but retain solver-specific sampling and iteration counts. Equal seeds do not imply identical internal hypothesis sets. A calibration search of 82 configurations selected baseline-mask LM as the primary standard comparator, using severe harm, failures, worst-record loss, mean loss, and runtime in that order. Higher blind mean gain from another solver does not change this prespecified comparator. [E19][E36][E48]

Open3D color and hybrid odometry use the original registered RGB-D images. The sparse injected bias changes matched target coordinates, not image pixels. Direct odometry is consequently a comparison across method families with different corruption exposure, rather than an ablation on identical corrupted inputs. Its metrics retain that distinction. [E19][E47][E48][R15]

### 7.2 Whole-recording validation and leakage controls

Leave-one-recording-out validation, LORO, has ten outer folds. Each holds out one recording and allocates the remaining nine to five fitting, two calibration, and two tuning recordings. Leave-one-motion-group-out validation, LORGO, has five folds, each holding out two recordings from one motion group and allocating the remaining eight as four fitting, two calibration, and two tuning recordings. Available identifiers are ordered by the SHA-256 bytes of `110101/<ID>`; the first two calibrate, the next two tune, and the remainder fit. Saved fold manifests preserve every assignment. [E17][E27][E37]

No window crosses recording boundaries. Overlapping windows remain within the same partition. Preprocessing learns recording-balanced medians, missingness indicators, centres, and scales from fitting data alone. Nine features and nine indicators produce 18 transformed dimensions, clipped to [−8,8]. Infinite values are rejected rather than silently converted into missing observations. Recording-balanced weights assign equal total mass to each participating recording. [E17][E37]

Allowed predictors describe correspondence support, depth, flow, baseline conditioning, current baseline motion, and previous baseline motion. Recording IDs, physical pair numbers, candidate outcomes, reference poses, future objective availability, and future actions are excluded. A separate historical-use comparator may inspect the preceding eight Balanced actions. Dispatch advances through all 239 scheduled transitions, including reference gaps. These controls address direct computational leakage, while repeated research use still makes the ten recordings development evidence. [E16][E17][E37]

### 7.3 Repeats, losses, and aggregation

Version 10 uses label seeds 11, 23, and 37 crossed with sampler seeds 101 and 211. Repeated losses are averaged within each physical pair before harm/severe classification and recording aggregation. The current learned-head study executes only the canonical 11/101 combination. Its two outer validation designs are not independent noise repeats. [E16][E19][E29]

For a reference-covered valid estimate,

\[
L=\|\Delta t\|_2^2+0.1\theta(\Delta R)^2,
\]

where translation is in metres and the principal rotation angle is in radians. A failed estimate receives 1.0; unavailable references remain unavailable. Valid losses are not clipped at 1.0, so the failure penalty is not an upper bound. Ordinary harm uses an increase exceeding \(10^{-12}\); severe harm uses \(L(a)>L(N)+0.001\). Current progression compares each method's severe incidence with M, while the event itself remains defined relative to N. [E19][E23][E36][E37]

If \(B_r\) and \(A_r\) are M and selected-policy mean losses for recording \(r\), the report distinguishes

\[
\bar L_A=R^{-1}\sum_r A_r,\qquad
\bar g=R^{-1}\sum_r(B_r-A_r)/B_r,\qquad
g_{\mathrm{mean}}=(\bar L_M-\bar L_A)/\bar L_M.
\]

The mean recording-relative gain \(\bar g\) differs from reduction in the recording-balanced mean loss \(g_{\mathrm{mean}}\). Small recording-specific baseline losses can produce large relative gains. Absolute loss, worst-record performance, negative-record count, failures, and severe events are therefore reported alongside relative gains. [E27][E46]

Table 7.1. Evaluation quantities and denominators.

| Quantity | Definition or population | Aggregation and limitation |
| --- | --- | --- |
| Pair loss | 2,381 reference-covered transitions per current design | Average within recording, then equally across recordings |
| Failure | Invalid estimate with an available reference | Retained with penalty; separate from nine reference gaps |
| Unsafe admission | Admitted actions that are severe or invalid / all admitted actions | Action opportunities, not selected physical pairs |
| Risk evaluation | 19,048 covered action opportunities per design and model | Eight actions on 2,381 transitions; Brier/ECE summaries pool opportunities |
| Endpoint loss | Composed chronological transforms over a reference-covered window | Recording-balanced; failed paths retained |
| Oracle retention | (M loss − selected loss) / (M loss − constrained oracle loss) | Same horizon and aggregation; positive denominator required |
| Value ranking | First action followed by M, among eligible starts | Distinct from the executed policy's later choices |

The 114,720 risk rows, 344,160 value rows, and 76,480 decision rows expand scheduled pairs across designs, models, actions, objectives, or policies. They are not independent environmental samples. [E30]

### 7.4 Horizon objectives and progression criteria

Value targets compare all-M continuation with one initial action followed by M. Actual selected-policy trajectories instead compose the actions dispatched chronologically. The target is therefore not an optimal action-value function or the return of the future learned policy. Translation and rotation contrasts require valid component paths; combined objectives preserve failed paths with loss 1.0. [E17][E26][E37]

The progression oracle searches N/M/H/F paths, although current online candidates contain eight actions. It allows valid poses without stepwise severe harm relative to N. H3 and H5 use exact search; H10 uses beam width 64. Reference-covered windows without a feasible path remain in the endpoint objective with penalty 1.0. First-action disagreement statistics instead use feasible-path windows, with denominators 2,241, 2,187, and 2,069. These are smaller than the reference-covered window counts. [E24][E37]

The nine progression checks require nonnegative gain, no additional failures, and no additional severe events in every recording; worst-record gain strictly above H; no recording contributing more than 50% of summed positive recording-relative gains; strict H5 and H10 improvement over M; and retention of at least 80% of positive constrained-oracle improvement at each horizon. Both outer designs must pass. Current failure of four conditions leaves the full six-repeat study, new confirmatory evaluation, efficiency assessment, local BA, and native SLAM integration ineligible or unexecuted. [E16][E29]

### 7.5 Statistical interpretation

The v10 analysis uses six recording-level paired differences, 50,000 recording-bootstrap resamples with seed 20261128, percentile limits at 2.5% and 97.5%, an exact \(2^6\) sign-flip permutation test, a two-sided sign test, and Holm adjustment across 34 secondary comparisons. These procedures quantify variation across a small observed recording set. They do not repeat model development, and their interpretation depends on recording independence and the relevant symmetry or exchangeability assumptions. [E46]

Current risk calibration uses a one-sided 95% Wilson estimate with weighted effective count \((\sum w)^2/\sum w^2\). Empty bins receive upper estimate 1. Temporal correlation is not removed by this effective-count calculation. The protocol treats these as descriptive marginal estimates, not guaranteed conditional safety. Similarly, the value margin uses the positive part of the recording-balanced 0.8 quantile of signed overprediction residuals; it is not a guaranteed confidence interval. Current single-repeat development does not supply independent confirmatory uncertainty estimates. [E17][E25][E26][E37]

### 7.6 Timing, memory, and reproducibility scope

The v10 standalone pair time includes input preparation and consumed processing stages, with shared work charged once per method. Model loading, offline scoring, and artifact serialization lie outside that measurement. Sparse and Open3D matrix runs used three and four recording workers, respectively, with numerical-library threads limited to one. Their reported process peak RSS values, 527,699,968 and 208,076,800 bytes, describe the matrix process, not an isolated model or the complete simultaneous worker tree. [E19][E48]

Current v11 policy cost is a geometry subtotal. It does not measure the complete feature, learned-inference, and I/O path, so it does not establish deployed latency or throughput. Historical CPU model, RAM, and power-state details are absent from the reviewed receipts. The v10 trajectory metric also resets composition after estimation failures or reference gaps, whereas v11 endpoint objectives retain failed reference-covered paths. Their trajectory summaries are different estimands. [E22][E27][E39][E48]

Independent readback reconstructs targets, dispatch, trajectories, selected diagnostics, summaries, and progression decisions from saved forecasts. It does not independently refit the heads or probability calibration. Secondary risk-budget tuning scores and some value statistics remain outside independent numerical rederivation; matching hashes do not validate every numerical field. [E30][E31]

## Appendix A. Exact Configuration

### A.1 Software and execution generations

Table A.1. Frozen v10/v11 environment.

| Component | Recorded version or constraint |
| --- | --- |
| Interpreter | CPython 3.11.9; `.venv-v10` |
| Recorded platform | `Windows-10-10.0.26300-SP0` |
| NumPy / SciPy | 2.2.6 / 1.16.3 |
| pandas / scikit-learn | 2.3.2 / 1.9.1 |
| OpenCV distribution / runtime | opencv-contrib-python 4.10.0.84 / 4.10.0 |
| Open3D / matplotlib / pytest | 0.19.0 / 3.10.9 / 9.2.0 |
| Current head numerical worker | 1 |
| Numerical thread variables | OPENBLAS, OMP, MKL, BLIS, VECLIB, NUMEXPR, GOTO limits all 1 |

The lock file is `requirements-v10-lock.txt`, SHA-256 `e318062fd2d7e7ca283a8a371a7512b9cf3dd1ef100e707f9e575eafa97f920e`. The earlier provenance record describes Python 3.12.14 on Linux, NumPy 2.3.5, SciPy 1.17.0, and opencv-python-headless 4.13.0.92. It is a different execution generation. The later environment validation establishes exact-lock readback and registry compatibility, without retroactively proving the executable used by every original process. [E22][E39]

### A.2 Learned models and decision settings

Table A.2. Current head and selection configuration. [E17][E37]

| Setting | Fixed value or selection rule |
| --- | --- |
| Model seed | 110101 |
| Logistic regression | C=1; maximum 300 iterations |
| Histogram boosting | 16 iterations; 7 leaves; minimum leaf size 20; learning rate 0.1; no early stopping |
| Probability bin edges | 0, 0.01, 0.05, 0.10, 0.25, 0.50, 1 |
| Calibration | Separate-record sigmoid; smoothed constant for single-class or constant-score cases |
| Wilson setting | One-sided 95%; z=1.6448536269514722; empty-bin upper estimate 1 |
| Risk budgets | 0.02, 0.05, 0.10, 0.20 |
| Applicability | Correspondences ≥20; baseline condition ≤500; finite baseline motion |
| Value model | Ridge alpha=10; horizons 3/5/10; primary fitting on admitted rows |
| Value margin | Maximum of zero and recording-balanced 0.8 quantile of signed calibration overprediction |
| Comparator bins | Motion boundaries 0.01/0.05 m; prior Full-use boundaries 0.25/0.75 |
| Cost coefficient | 0.0001 or 0.001 composite-loss units per second |
| Temporal retention | Previous currently admitted, positive-score action within 10⁻⁶ of best score |

Risk-budget tuning prioritizes unsafe admitted mass, missed-severe fraction, coverage, then smaller budget. Cost-coefficient tuning prioritizes severe count, failures, recording-balanced pair loss, then smaller coefficient. N/F use 48 explicit six-correspondence hypotheses; extra RANSAC uses 144. M uses the calibration-frozen 50-iteration mask-LM configuration. These budgets are distinct from standard OpenCV internal RANSAC settings. [E17][E19][E36][E37]

The sealed split digest is `63ae668b8a4cf50f8e2d3ede15d57e175eb5c47628e3f22339ddbfd48f8dc3cd`. Per-record archive, subset, and content hashes remain in the split and acquisition receipts. Their original path strings are preserved as historical metadata. [E20][E21][E40]

## Appendix E. Reproducibility Procedure and Verification Status

### E.1 Recovering the preserved checkpoint

The current maintenance commit is `a0db363bc224c85f5f11264005bf0d9595554b61`; the research release is `v0.11.0-alpha.1` at `f1ceb0d38db01d1b342a8fe56ef578de1a9a5521`. The portable workspace at `E:\SLAM-ABC` includes complete Git history, release assets, original data, an offline Git bundle, CPython, and wheels. A source ZIP alone is insufficient for every reproduction path. Private assets require authorized access. [E31][E40][E41]

On a fresh Windows x64 destination, preserve any copied virtual environment and rebuild it with the bundled runtime. From the repository directory, the documented setup and verification sequence is:

```powershell
$slamWorkspace = (Resolve-Path ..).Path
$env:Path = (Join-Path $slamWorkspace 'environment\git\cmd') + ';' + $env:Path
& ..\environment\python311\python.exe scripts/setup_v11_workspace.py --wheelhouse ..\environment\wheelhouse

$threadVariables = @('OPENBLAS_NUM_THREADS','OMP_NUM_THREADS','MKL_NUM_THREADS',
    'BLIS_NUM_THREADS','VECLIB_MAXIMUM_THREADS','NUMEXPR_NUM_THREADS','GOTO_NUM_THREADS')
foreach ($threadVariable in $threadVariables) {
    Set-Item -Path "Env:$threadVariable" -Value '1'
}
$env:PYTHONDONTWRITEBYTECODE = '1'
$env:PYTHONUTF8 = '1'

& .\.venv-v10\Scripts\python.exe scripts/check_v10_environment.py --environment-only
& .\.venv-v10\Scripts\python.exe -m pytest -p no:cacheprovider -q
& .\.venv-v10\Scripts\python.exe scripts/audit_v11_phase2.py
& .\.venv-v10\Scripts\python.exe scripts/audit_v11_heads.py
& .\.venv-v10\Scripts\python.exe scripts/verify_portable_data.py --data-root ..\data\SLAM_ABC_v10
```

Each command must finish successfully before proceeding. Audits are invoked without `--save` to preserve committed receipts. Raw-data verification checks relocated archives, subsets, and selected content. The portable-record adapter changes paths in memory without changing the sealed split. Historical geometry runners do not automatically use this adapter; an image-level rerun must explicitly consume verified relocated records. New training, geometry evaluation, and exported summaries require separate output destinations. [E31][E40]

### E.2 What the preserved checks establish

Table E.1. Verification levels at the current checkpoint.

| Level | Observed status | Boundary |
| --- | --- | --- |
| Release regression record | 339 passing tests | Earlier release-verification checkpoint |
| Maintenance and restoration | 376 tests; zero failures, errors, or skips; both audits passed | Current checkpoint, same physical host |
| Saved-result readback | Targets, dispatch, trajectories, selected summaries and decisions reconciled | Saved predictions; no independent model/calibration refit |
| Raw-data relocation | Ten recordings verified; original split digest retained | Content identity, not new geometry performance |
| Offline restoration | New directory restored from bundle and local wheels | Different physical computer remains untested |
| External scientific reproduction | Not established | Independent refitting and image-to-result reproduction remain outstanding |

The final handoff records 20,198 durable files and 11,241,133,504 bytes. Its workspace-manifest digest is `c0c11537c6ad0176de9675a6d503abc99ae0426ca5b27032fe7e9ee4730baea0`. The saved final head-audit digest is `743ce01bbb3d5d9cb5ababfc25dea6b471ddd979e06e22e784a4f5e681e1dcc5`. Main and v11 CI succeeded at the maintenance commit. These checks support preserved code and evidence integrity; the scientific decision remains No-go. [E30][E41][E42]
