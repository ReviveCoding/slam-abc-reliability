# Known limitations

## Evidence scope

- The strongest dual-mode results are retrospective results on six development
  recordings, not independent blind-sequence evidence.
- The method has not established improvement over native ORB-SLAM3, local bundle
  adjustment, loop closure, or visual-inertial SLAM.
- The frozen study has not yet completed the planned standard-baseline matrix covering
  OpenCV PnP/RANSAC variants, Open3D RGB-D odometry, and ORB-SLAM2. The comparison
  contract is preserved in `docs/BASELINE_COMPARISON_PLAN.md`.
- Natural feature-localization bias has not been validated. Current correction evidence
  uses controlled injected pixel bias.
- No safety guarantee is established for selected corrections.

## Efficiency

- The post-gate computes Half and Full candidates before selecting a mode.
- The latest regret-weighted Pre-gate retained about 99 percent of development
  performance but reduced Full computation by only about 25 percent and did not pass
  the frozen efficiency gate.

## Data

- Independent blind RGB-D archives were not available in the execution environment.
- Development recordings must never be renamed or reused as blind recordings.
- Original TUM RGB-D archives are not included in this repository.

## Integration

- Local BA and native SLAM interfaces are implemented as contracts only. Their
  performance has not been evaluated.
