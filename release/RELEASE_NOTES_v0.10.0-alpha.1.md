# SLAM-ABC v0.10.0-alpha.1

Private prerelease for independent standard-baseline validation.

## Added

- four sealed calibration and six sealed blind TUM RGB-D recordings
- OpenCV Iterative, EPnP, AP3P, P3P, and baseline-mask LM comparisons
- Open3D color and hybrid RGB-D odometry comparisons
- calibration-only selection and immutable configuration freezes
- exact-lock Python 3.11.9, OpenCV 4.10.0, Open3D 0.19.0 validation
- pairwise, trajectory, harm, severe harm, failure, runtime, memory, and cross-family gates
- raw-result release bundle and artifact-only audit

## Result

The frozen Balanced method did not pass the preregistered independent gates.

- record-equal mean pair gain: approximately 1.14%
- negative pair gain: 4 of 6 blind recordings
- median pair gain: approximately -0.81%
- worst-record pair gain: approximately -6.18%
- translation drift reduction: approximately 42.49%
- rotation drift reduction: approximately 53.84%
- severe pair harm: nonzero

Balanced did not establish superiority over the calibration-selected Tier-1 PnP comparator or Open3D hybrid. Local BA, ORB-SLAM2, ORB-SLAM3, and deployment optimization remain No-go.

## Evidence boundary

This release evaluates controlled injected post-matching pixel bias. It does not establish natural feature-bias correction, full-SLAM improvement, real-time readiness, or a safety guarantee.

## Assets

- full v10 result matrices and compact receipts
- Korean technical analysis
- SHA-256 manifest

Original TUM RGB-D archives are not included.
