# Private release readiness audit

Release target: `v0.9.0-alpha.2`

Repository target: `ReviveCoding/slam-abc-reliability`

Visibility: Private

## Verified

- 101 tests pass.
- v7 audit passes 40 of 40 checks.
- v8 audit passes 43 of 43 checks.
- v9 audit passes 47 of 47 checks.
- Frozen Conservative, Balanced, and Gain-oriented policy hashes are preserved.
- The v8 aggregate regression is numerically preserved.
- Downloaded RGB-D archives are excluded from Git history.
- Python caches and test caches are excluded.
- No local absolute paths remain in the frozen model manifest.
- Release assets are excluded from Git history and uploaded through GitHub Releases.

## Known pre-blind issues

These items do not invalidate the stored development results. They must be resolved
before an independent blind-data claim or native deployment claim:

1. Canonical recording identity must be used to prevent a development sequence from
   entering a blind split through an alias.
2. A known archive hash mismatch must block admission or require an explicit approved
   override receipt.
3. Structural data checks must be followed by evaluation-readiness checks for feature
   correspondences and baseline pose validity.
4. Accuracy gates must include worst-record trajectory and end-to-end runtime checks.
5. Runtime instrumentation must include baseline, correction generation, Half, Full,
   disagreement logic, and mode-state overhead.
6. Fold-specific normalization must be fitted only on training records in nested
   Pre-gate evaluation.

## Release interpretation

This private release is a reproducible research preview and internal collaboration
checkpoint. It is not a production-ready SLAM release and is not evidence of
independent generalization or native ORB-SLAM3 improvement.
