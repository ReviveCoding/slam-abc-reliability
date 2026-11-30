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


## V11 development qualification

The data-use restrictions above belong to the original v10 evaluation. The preregistered v11 study reuses all ten recordings as development data after their v10 outcomes are known. Their original evidence remains frozen; no reused recording or derived crop provides a new independent confirmation.

- V11 evaluates one canonical repeat under controlled injected pixel bias. It does not establish robustness over the complete six-repeat schedule or previously unused recordings.
- The learned selector reduces recording-equal mean pair loss by approximately 0.12% relative to baseline-mask LM, while retaining negative gain on one recording and nonzero severe harm in both outer designs.
- H5 and H10 constrained-oracle improvement retention remains below the required 80%. The H10 oracle itself is a fixed width-64 beam-search approximation.
- Low pooled calibration error does not eliminate unsafe admissions. The Wilson upper estimates use correlated frame data and are not formal safety guarantees.
- First-action value labels assume baseline-mask LM for the remainder of the window. Better first-action prediction alone would not establish improvement of the actual rolling policy.
- Saved geometry timings omit the complete feature-computation and model-inference path, so they do not establish deployment latency.
- Independent numerical readback uses saved forecasts and does not independently refit the heads or probability calibration. Secondary risk-budget tuning scores and some value statistics remain outside that numerical reconstruction.

The current development decision remains No-go. See the [analysis](SLAM_ABC_v11_Analysis_KO.md), [reproduction guide](SLAM_ABC_v11_Reproduction_README.md), and [prerequisite decisions](results/v11_validity_risk_value/promotion/).
