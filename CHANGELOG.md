# Changelog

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
