# v9 Claim Ledger

## Supported

- The frozen v8 profiles were reproduced on the six development recordings to a maximum aggregate difference of 1.78e-15.
- Eleven independent-data candidates were actually attempted through official TUM and pinned mirror URLs.
- The execution environment could not resolve the required hosts, so no independent calibration or blind recording was obtained.
- The regret-weighted nested record-LORO Pre-gate retained approximately 99.8% of pair gain and approximately 99.2% of trajectory gain on development records, but reduced Full computation by only approximately 24.8% and missed too many important Full decisions.
- The v9 blind and native integration gates were not passed.
- Five frozen correction-model files and a raw-recording evaluation runner are included for use when independent archives become available.
- The existing internal baseline results are preserved unchanged; a preregistered tiered comparison against standard OpenCV PnP/RANSAC variants, Open3D RGB-D odometry, compute-matched sampling, and later ORB-SLAM2 is documented in `docs/BASELINE_COMPARISON_PLAN.md`.

## Not supported

- Balanced generalizes to new environments.
- Gain-oriented is superior on independent recordings.
- The v9 Pre-gate is deployment-ready.
- Local BA or ORB-SLAM3 performance improved.
- Natural feature localization bias was corrected.
- Any safety guarantee for selected corrections.
