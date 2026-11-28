# Changelog

## v0.10.0-alpha.1 - 2026-11-28

Independent standard-baseline validation release.

Added:

- four sealed calibration and six sealed blind TUM RGB-D recordings
- standard OpenCV Iterative, EPnP, AP3P, P3P, and baseline-mask LM comparisons
- Open3D color and hybrid RGB-D odometry comparisons
- calibration-only configuration selection and immutable freeze receipts
- pairwise, trajectory, harm, failure, runtime, memory, and cross-family gates
- exact-lock `.venv-v10`, environment guards, bootstrap and validation scripts
- 199 passing tests and independent readback of all sparse and direct blind rows

Result:

- Balanced did not pass the frozen pairwise, trajectory, Tier-1 PnP, or cross-family gates
- local BA and ORB-SLAM2/3 remained protocol No-go
- all negative results and evidence boundaries are preserved

## v0.9.0-alpha.2 - 2026-11-28

Private CI and release-contract patch.

Fixed:

- added pandas and scikit-learn to the reproducible installation contract
- made the Windows repository publisher prefer PowerShell 7
- removed the initial-repository HEAD check incompatibility with Windows PowerShell 5.1
- removed the private manifest from the release-audit tree digest to avoid a cyclic hash dependency
- rebuilt the reproducibility asset and SHA-256 manifest

## v0.9.0-alpha.1 - 2026-11-28

Private research preview based on SLAM-ABC v9.

Added:

- frozen Conservative, Balanced, and Gain-oriented dual-mode profiles
- v7 and v8 regression preservation
- five frozen correction models
- raw-recording blind pairwise and trajectory runner
- regret-weighted nested record-LORO Pre-gate evaluation
- independent-data acquisition and offline archive import contracts
- local BA one-shot correction interface and no-double-correction tests
- 101 passing tests and 47 passing v9 audit checks
- explicit claim ledger, limitations, provenance, and private release workflow

Known blockers:

- no independent blind recordings were acquired in the execution environment
- Pre-gate efficiency criteria were not met
- local BA and native SLAM performance experiments remain No-go
