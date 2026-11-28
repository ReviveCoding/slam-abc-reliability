# V10 standard-baseline protocol

This pre-blind study uses the controlled injected target-pixel bias and the frozen v9 correction models. Its primary sparse comparison uses calibration-selected OpenCV configurations. Balanced remains the primary dual profile. Conservative and Gain are sensitivity analyses. The development evidence and claim boundaries are documented in the [baseline comparison plan](BASELINE_COMPARISON_PLAN.md) and [claim ledger](../CLAIM_LEDGER.md).

## Frozen execution environment

All v10 calibration, freeze, blind execution, readback, diagnostics, and figures use the exact `requirements-v10-lock.txt` environment under `.venv-v10`:

```text
Python 3.11.9
NumPy 2.2.6
SciPy 1.16.3
OpenCV contrib 4.10.0.84, runtime 4.10.0
pandas 2.3.2
scikit-learn 1.9.1
matplotlib 3.10.9
Open3D 0.19.0
pytest 9.2.0
```

`OPENBLAS_NUM_THREADS`, `OMP_NUM_THREADS`, and `MKL_NUM_THREADS` must equal 1. Every public v10 runner fails closed when the Python version, virtual-environment name, package versions, or thread contract differs. Registry library versions and final artifacts are bound by `V10_ENVIRONMENT_VALIDATION.json`. Results from another OpenCV version must not be mixed with the frozen calibration or blind matrices.

## Source identity and offline preflight

Supply an ordered JSON list of already-extracted local TUM recordings and their local source archives. Assign the roles before scoring any calibration candidate. Each entry has the following form.

```json
{
  "name": "walking example",
  "role": "calibration",
  "canonical_id": "rgbd_dataset_freiburg3_walking_xyz",
  "root": "/data/extracted/rgbd_dataset_freiburg3_walking_xyz",
  "source_archive": "/data/archives/rgbd_dataset_freiburg3_walking_xyz.tgz",
  "intrinsics": [[525, 0, 319.5], [0, 525, 239.5], [0, 0, 1]],
  "depth_scale": 5000,
  "intrinsics_verified": true,
  "depth_scale_verified": true
}
```

Use the camera verification flags only after checking registered intrinsics and raw depth units for that source. The sparse correction controls use the frozen camera matrix above. Four calibration and at least six blind recordings must share one seal for blind evaluation. A development-only seal supports debugging with the library defaults. Include previously exposed local sources in the development inventory so their source-root identities and archive hashes participate in collision checks.

The registry resolves known display aliases and archive names to TUM IDs. The seal checks canonical IDs, resolved extraction and source roots, source archive names, archive SHA-256, and selected-content hashes across records. It also rejects contradictions between known source names and identities. A subset or corruption may carry its original `source_root` and `source_recording_id`. Known development recordings remain excluded even when omitted from the input list.

Preflight hashes the local archive. It verifies the indexes, ground truth and selected frame bytes against regular members under the canonical recording directory inside that archive. A supplied `expected_sha256` must agree with any pinned digest. An archive mismatch requires a `manual_override` object with `canonical_id`, `expected_sha256`, `observed_sha256`, `reviewer`, and a specific `reason`. Create its `sha256` with `slam_reliability.contracts.dataset.signed(payload)`. This digest binds the review contents. Reviewer identity is operator-attested.

Structural screening checks monotonic timestamps, association and ground-truth coverage of at least 90%, at least 101 associated frames, missing files and duplicate RGB frames. Historical development roots retain their frozen every-third-frame schedule. Independent v10 records use an explicit 240-frame uniform subset over RGB-depth associations with depth within 20 ms and ground-truth coverage within 30 ms; the subset, original archive and selected images are SHA-256 bound before readiness or method evaluation. Invalid references break trajectory segments.

Readiness requires at least 100 reference-covered physical pairs with eight or more correspondences, at least 40 mean correspondences and at least 80% successful scheduled baseline poses across all reference-covered pairs. Preflight uses sampler 101, verified intrinsics, verified depth scale and enabled wall-clock logging. Sealing requires structural eligibility and evaluation readiness. Matrix entry points revalidate the seal and verify the selected input bytes on readback.

## Sparse comparisons

The point order follows the frozen backend's depth-valid ORB matches. All Tier 1 methods receive the same immutable reference-frame XYZ, biased current-frame UV and registered pinhole intrinsics. The hash covers array shapes, types, values and ordering. The returned pose maps current-camera coordinates to reference-camera coordinates, with translation in metres. Every attempt records its seed, input hash, configuration and configuration hash.

| Method | Evaluation |
| --- | --- |
| No correction | Frozen 48-hypothesis scheduled EPnP and refinement on injected pixels |
| Half | Baseline branch, half-strength correction and 3/4 px hysteresis |
| Full | Full-strength correction with the original 48-hypothesis schedule |
| Extra RANSAC | Existing compute-matched control with 144 hypotheses on injected pixels. Measured wall time is reported separately |
| Dual profiles | Frozen Half and Full candidates with persistent v9 thresholds, separately initialized state per record, profile and seed combination |
| Iterative, EPnP, AP3P, P3P | OpenCV RANSAC with the named flag followed by LM on the returned inliers |
| Baseline-mask LM | The scheduled no-correction pose and its mask, refined on the common injected pixels |

AP3P and P3P are admitted with their legitimate four-correspondence minimal kernel. Iterative and EPnP use a conservative six-correspondence admission contract so every admitted run can be refined uniformly. Degenerate geometry, invalid source depth, inadequate consensus, invalid transforms and nonpositive target depth among refined inliers produce explicit failure rows. The receipt records the requested flag. OpenCV implements its own minimal and all-inlier solver choices. [OpenCV pose estimation](https://docs.opencv.org/4.x/d5/d1f/calib3d_solvePnP.html)

Library-default runs omit optional RANSAC and LM settings. Candidate runs use the preregistered Cartesian grid of 100 or 300 iterations, 2, 3, 4, 6 or 8 px, confidence 0.99 and 20 or 50 LM iterations. Mask-only LM compares 20 and 50 iterations. The selector minimizes physical-pair severe-harm rate, failure count averaged across repetitions then summed over records, worst-record mean loss, record-equal mean loss and record-equal end-to-end runtime, in that order. Candidate ID breaks exact ties. Severe-harm rates give records equal weight. The best calibration-selected solver/configuration across the five Tier-1 families is frozen as the primary standard comparator before blind execution.

The calibration bundle retains its raw rows, candidate scores and library-versioned registry. The write-once freeze binds the selected configurations and their hashes to that calibration bundle and split. Blind evaluation reads back the scores and selected configuration hashes before executing both default and frozen variants.

## Direct RGB-D comparisons

Color and hybrid objectives each consume two registered RGB/uint16-depth frames and the camera model. Identity initialization is primary. The optional PnP-assisted variants use the same pair's scheduled pose, invert it to Open3D source-to-target convention and charge its construction time. The output inverts Open3D's transform to the common pose convention. Optional imports generate a timed `dependency_unavailable` failure receipt when the library cannot load.

Defaults are 5000 depth units per metre, 4 m truncation, 0.03 m maximum depth difference and pyramid iterations 20, 10, 5. The adapter constructor exposes each option. The blind runner checks the registered configuration and library version. Raw image colors retain their measured values. The sparse pixel perturbation is applied when constructing the sparse comparator and assisted initialization. Each direct row carries its scheduled sparse reference pose for offline loss comparisons. Direct results live in their own matrix. [Open3D odometry options](https://www.open3d.org/docs/release/python_api/open3d.pipelines.odometry.OdometryOption.html)

## Metrics and timing

The schedule crosses model seeds 11, 23, 37 with samplers 101, 211. The per-pair RNG seed is `sampler * 1000003 + current_frame_index`. Each reference-covered estimator failure scores 1.0. Successful poses use the frozen squared translation error plus 0.1 times squared rotation error in radians. The raw file also reports metres, degrees, inlier diagnostics, failure reasons and the actual poses.

1. Average loss across the six repeats of each physical pair. Harm means the resulting loss increase exceeds 1e-12. Severe harm uses 0.001.
2. Average physical pairs within each recording. Record gain is the sum of pair improvements divided by the sum of baseline losses, floored at 1e-30.
3. Give recordings equal weight. Report the worst and median record gain separately.
4. Compose contiguous valid poses within each repeat, resetting at missing references or estimator failures. Report segment-relative RMSE and overlapping 3-, 5- and 10-step RMSE, then average across runs and records. Undefined trajectory comparisons remain missing. Failure rates and counts retain their own denominators.

End-to-end time is the sum of measured, disjoint wall-clock stages for that method. Sparse input time includes frame decoding, both ORB extractions, matching, injection and construction of the immutable input. Direct input time includes decoding and raw-input construction. Shared work is measured and charged once to every consuming method. This measures standalone pair cost, with both frames prepared for each pair. Model loading, offline scoring and artifact serialization are outside the online timing interval.

Half includes baseline construction. Dual includes baseline, Half, Full and the frozen step that computes disagreement, updates temporal state and selects the endpoint. Incremental time measures the method's additional work after its shared input and, for dependent methods, its baseline. Solver time is a separate diagnostic. The runtime contract checks positive finite stage times, completeness and their sum. Skipped solvers may have an empty solver-only diagnostic.

The completion receipt records peak resident memory of the matrix process through export. This includes shared inputs, all methods and reporting buffers.

## Decisions

Balanced must gain on every blind record or break even, beat Half's record-equal mean gain by at least two percentage points, improve worst-record gain, increase physical-pair harm by at most three points and have zero severe harm and no increase in estimator failures.

Both translation and rotation must retain at least 80% of Full's positive mean drift reduction. For each axis, the minimum Balanced record reduction must equal or exceed the minimum Half record reduction. Undefined ratios fail. Balanced record-equal mean end-to-end time must be at most twice Full's. All methods must have complete traces and the full repeat schedule.

The output exposes `pairwise_accuracy_passed`, `trajectory_accuracy_passed`, `runtime_contract_passed`, `local_ba_accuracy_go` and `realtime_deployment_go`. Local BA requires independent pairwise, trajectory and runtime passes. Real-time deployment also requires independent, record-aligned Pre-gate efficiency evidence satisfying every frozen v9 efficiency threshold. A successful infrastructure audit supplies no blind evidence.

## Entry points

Run from the repository root. All public runners write under `results/v10_baselines/`. Sealing, calibration, freezing and both matrix runs need local recordings.

```sh
python experiments/run_v10_baseline_calibration.py --seal-spec /path/to/record-specs.json
python experiments/run_v10_baseline_calibration.py
python experiments/freeze_v10_baselines.py
python experiments/run_v10_baseline_matrix.py --role blind
python experiments/run_v10_open3d_matrix.py --role blind --pnp-assisted
python experiments/run_v10_baseline_smoke.py
python experiments/run_v10_audit.py
```

Use `--role development` for an eligible development seal. The default manifest is `split/manifest.json` under the v10 output root. Install the optional dense dependency with `python -m pip install ".[open3d]"`. The `preblind/` snapshot records an empty calibration table and a blocked freeze receipt when independent calibration is unavailable. Only `freeze/BASELINE_FREEZE_RECEIPT.json` backed by a verified calibration bundle supplies configurations to a blind runner.
