# Known limitations

## Evidence scope

- V10 includes six independent blind recordings, but the frozen Balanced policy produced negative pair gain on four of them and did not pass the preregistered pairwise or trajectory gates.
- The blind data are all TUM Freiburg3 recordings. Broader camera, building, sensor, and dataset generalization remains untested.
- Current correction evidence uses controlled injected post-matching pixel bias. Natural feature-localization bias has not been validated.
- Direct Open3D methods consume sealed raw RGB-D frames, while sparse methods consume perturbed correspondences. Cross-family results are not same-input ablations.
- The method has not established improvement over native ORB-SLAM2, ORB-SLAM3, local bundle adjustment, loop closure, or visual-inertial SLAM.
- No safety guarantee is established for selected corrections.

## Metric behavior

- Record-normalized pair gain can be dominated by recordings with very small baseline loss. It must be read together with absolute loss, worst-record gain, median gain, harm, severe harm, failures, and trajectory metrics.
- Pairwise improvements and composed trajectory improvements can disagree. Iterative PnP improved mean pair gain in V10 while substantially worsening trajectory drift.
- The strongest Balanced mean gain depended heavily on one structured, textured recording; leave-best-record mean gain was negative.

## Efficiency

- The post-gate computes Half and Full candidates before selecting a mode.
- The latest regret-weighted Pre-gate retained about 99 percent of development performance but reduced Full computation by only about 25 percent and did not pass the frozen efficiency gate.
- Balanced blind runtime was higher than Half, Full, No correction, and the calibrated OpenCV baselines. Open3D hybrid was much slower still.

## Data and artifacts

- Original TUM RGB-D archives are not included in Git.
- Large V10 raw matrices exceed ordinary GitHub object limits and must be distributed as private release assets with SHA-256 verification.
- The V10 environment validation binds the current audited artifacts to the exact lock and stored library receipts. It does not retroactively prove every original process executable beyond those receipts.
- The six blind recordings are final evidence and must never be moved into development or calibration.

## Integration

- Local BA and native SLAM interfaces remain contracts only. Their performance was not evaluated because the frozen accuracy gates failed.
- ORB-SLAM2/3 integration may resume only after a new method passes a new independent pairwise and trajectory evaluation.
