# SLAM-ABC v0.9.0-alpha.2 Research Preview

Private patched pre-release for reliability-conditioned RGB-D pose-estimation research.

## Included

- frozen Conservative, Balanced, and Gain-oriented dual-mode profiles
- reproducible v7, v8, and v9 development audits
- controlled RGB-D pairwise and segment-relative trajectory evaluation
- five frozen correction-model artifacts
- blind-data acquisition and offline import contracts
- regret-weighted Pre-gate experiments
- local BA one-shot correction interface
- tests, manifests, claim boundaries, and failure records

## Verification

- 101 tests passed
- v7 audit: 40 passed
- v8 audit: 43 passed
- v9 audit: 47 passed
- v8 regression maximum absolute difference: 1.78e-15

## Evidence boundary

This pre-release does not establish:

- generalization to independent RGB-D recordings
- improvement over ORB-SLAM3 or another complete SLAM system
- natural feature-localization bias correction
- local BA performance improvement
- real-time deployment readiness
- a safety guarantee

The repository is private and intended for internal research and authorized review.


## Alpha.2 patch

- completes the clean-install dependency contract with pandas and scikit-learn
- verifies the release on GitHub-hosted Ubuntu CI
- updates the Windows private-publication helper to prefer PowerShell 7
- preserves all frozen research policies, metrics, and evidence boundaries from alpha.1
