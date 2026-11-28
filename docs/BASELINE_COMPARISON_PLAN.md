# Baseline Comparison Plan

## Purpose

This document preserves the current SLAM-ABC findings without replacing, reinterpreting,
or deleting any frozen v7-v9 result. It defines the next baseline study needed to show
where the dual-mode method adds value relative to conventional, reproducible RGB-D pose
and odometry methods.

The comparison must include standard baselines that are not unnecessarily strong, while
also retaining compute-matched and complete-system references. Weak baselines are useful
for measuring the minimum practical value of the method, but they must not be the only
comparators.

## Evidence preservation rule

The following evidence remains frozen:

- the six-recording development results
- canonical and stochastic seed/sampler summaries
- Conservative, Balanced, and Gain-oriented policy hashes
- Half, Full, No-correction, Pre-gate, A, and B results
- all negative, inconclusive, and No-go decisions
- the claim and limitation boundaries in the private release

New baseline results must be stored in a new versioned result directory and must not
rewrite existing CSV, JSON, report, audit, or release artifacts.

## Baseline tiers

### Tier 0: identity and internal controls

These remain necessary controls rather than external standards.

| ID | Method | Purpose |
|---|---|---|
| T0-0 | No correction | Measures the absolute value of any correction |
| T0-1 | Fixed Half hysteresis | Current conservative correction baseline |
| T0-2 | Full corrected RANSAC | Current aggressive correction baseline |
| T0-3 | Extra RANSAC, compute matched | Tests whether more sampling alone explains the gain |

### Tier 1: weak but legitimate standard PnP baselines

These are the first new comparisons. They are conventional methods available in OpenCV
and should be evaluated without learned measurement correction.

| ID | Method | Frozen implementation |
|---|---|---|
| T1-1 | Iterative PnP RANSAC | `solvePnPRansac(..., SOLVEPNP_ITERATIVE)` followed by LM refinement |
| T1-2 | EPnP RANSAC | `solvePnPRansac(..., SOLVEPNP_EPNP)` followed by LM refinement |
| T1-3 | AP3P RANSAC | `solvePnPRansac(..., SOLVEPNP_AP3P)` followed by LM refinement when eligible |
| T1-4 | P3P RANSAC | `solvePnPRansac(..., SOLVEPNP_P3P)` followed by LM refinement when eligible |
| T1-5 | Baseline-mask LM | No new RANSAC; refine the baseline inlier set with `solvePnPRefineLM` |

These baselines are intentionally simple, but not intentionally weakened. OpenCV defaults
are reported together with one calibration-only configuration selected before blind
execution.

### Tier 2: moderate standard RGB-D odometry baselines

These methods provide a recognizable standard comparison without immediately jumping to
the strongest modern SLAM stack.

| ID | Method | Purpose |
|---|---|---|
| T2-1 | Open3D color-term RGB-D odometry | Standard direct RGB-D pairwise baseline |
| T2-2 | Open3D hybrid RGB-D odometry | Standard direct geometric-photometric baseline |
| T2-3 | DVO-SLAM odometry mode, if reproducibly buildable | Classical dense RGB-D odometry reference |

Direct odometry uses a different measurement family from sparse PnP. Its results must be
reported in a separate block and must not be described as a same-correspondence ablation.

### Tier 3: complete-system references

These do not replace the pairwise study. They answer whether the frontend contribution
survives inside a recognizable SLAM system.

| ID | Method | Purpose |
|---|---|---|
| T3-1 | ORB-SLAM2 RGB-D, loop closure disabled | Moderate feature-based odometry/system reference |
| T3-2 | ORB-SLAM2 RGB-D, default full system | Complete-system reference with local BA and loop closure |
| T3-3 | ORB-SLAM3 RGB-D, later stage only | Strong reference after the earlier gates pass |

ORB-SLAM2 is the preferred first full-system standard because it is established,
open-source, supports RGB-D input, and is less likely than a modern high-end system to
obscure the frontend contribution.

## Fairness contract

1. All thresholds, RANSAC budgets, and refinement settings are frozen using calibration
   recordings only.
2. No baseline is tuned on blind recordings.
3. Every sparse PnP method receives the same object points, image points, camera model,
   validity filters, physical pairs, and seed schedule whenever its solver contract permits.
4. Default settings and calibration-tuned settings are both reported; only the frozen
   calibration-tuned setting may be used as the primary comparator.
5. Failures remain in the denominator and receive the preregistered failure loss.
6. Results are first averaged across repeated seeds for each physical pair, then within
   recording, then equally across recordings.
7. End-to-end wall time and incremental time are reported separately.
8. Direct odometry and full-SLAM systems are evaluated on the same recording split, but
   are reported separately from same-correspondence PnP comparisons.
9. The current six recordings remain development evidence and are not renamed as blind
   records.
10. Existing claims are not upgraded unless the corresponding baseline tier and blind gate
    are passed.

## Metrics

The study retains all current metrics:

- pairwise bounded pose-loss gain
- translation and rotation error
- worst-record and median-record gain
- physical-pair harm and severe harm
- estimator failure rate
- short-horizon and segment-relative drift
- mode use and mode switching
- end-to-end runtime, incremental runtime, and peak memory

For full-system references, add:

- ATE RMSE
- translational and rotational RPE
- tracking completion
- relocalization and reset counts
- keyframe count
- local BA and loop-closure runtime

## Interpretation ladder

| Evidence obtained | Defensible conclusion |
|---|---|
| Beats No correction only | Correction is useful under the controlled mechanism |
| Beats Tier 1 PnP baselines | Value exceeds a conventional sparse pose-estimation implementation |
| Beats Tier 2 direct RGB-D odometry | Value is competitive across different odometry families |
| Improves ORB-SLAM2 odometry mode | Frontend benefit survives sequential integration |
| Improves ORB-SLAM2 full system | Benefit survives local BA and loop closure |
| Improves ORB-SLAM3 | Strong modern-system evidence, not required for the first paper claim |

## Minimum next experiment

The first baseline expansion should implement T1-1 through T1-5 and T2-1 through T2-2.
It should run first on the frozen six-recording development set for debugging and then on
new calibration and blind recordings. ORB-SLAM2 integration begins only after the frozen
Balanced post-gate passes the independent pairwise and trajectory gates.

## Primary comparison statement

The first paper-quality comparison should not say that SLAM-ABC was tested only against a
weak baseline. It should state that the method was compared against:

1. no correction and fixed correction controls,
2. standard OpenCV PnP/RANSAC solvers with LM refinement,
3. compute-matched additional sampling,
4. standard Open3D direct RGB-D odometry, and
5. an ORB-SLAM2 system reference after the integration gate.

## References

- OpenCV PnP and refinement documentation:
  https://docs.opencv.org/4.x/d5/d1f/calib3d_solvePnP.html
- Open3D RGB-D odometry documentation:
  https://www.open3d.org/docs/latest/tutorial/pipelines/rgbd_odometry.html
- ORB-SLAM2 paper:
  https://doi.org/10.1109/TRO.2017.2705103
- ORB-SLAM2 source repository:
  https://github.com/raulmur/ORB_SLAM2
- DVO-SLAM source repository:
  https://github.com/tum-vision/dvo_slam
