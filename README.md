# SLAM-ABC Reliability

Private research repository for reliability-conditioned RGB-D relative pose estimation.

Version: `v0.9.0-alpha.2`

Visibility: Private

## Research objective

The project studies when a measurement correction should be applied, reduced, or
rejected rather than applying every predicted correction unconditionally. The current
frontend compares a branch-preserving Half correction with a Full corrected PnP
candidate and uses temporally persistent endpoint disagreement to select among frozen
risk profiles.

## Current evidence

The repository reproduces the SLAM-ABC v9 development state:

- frozen Conservative, Balanced, and Gain-oriented profiles
- exact preservation of the prior v8 development aggregates
- controlled injected pixel-bias experiments on six development recordings
- pairwise and segment-relative trajectory diagnostics
- regret-weighted Pre-gate experiments
- five frozen correction models
- explicit Accuracy and Deployment Go/No-go contracts
- 101 passing tests and 47 passing v9 audit checks

## Evidence boundary

The project has not established:

- generalization to unused independent RGB-D recordings
- natural feature-localization bias correction
- local bundle-adjustment improvement
- ORB-SLAM3 or full-SLAM superiority
- real-time deployment readiness
- a safety guarantee

See `CLAIM_LEDGER.md` and `KNOWN_LIMITATIONS.md` before using any result.

## Baseline expansion

The next evaluation preserves all frozen results and adds a tiered baseline study:
standard OpenCV PnP/RANSAC variants, Open3D RGB-D odometry, compute-matched sampling,
and ORB-SLAM2 after the pairwise and trajectory gates pass. See
`docs/BASELINE_COMPARISON_PLAN.md` for the preregistered fairness and interpretation
contract.

## Quick start

```bash
python -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -e ".[dev]"

export OPENBLAS_NUM_THREADS=1
export OMP_NUM_THREADS=1
python -m pytest -q
python scripts/audit_v7.py
python scripts/audit_v8.py
python scripts/audit_v9.py
```

Windows PowerShell:

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -e ".[dev]"
$env:OPENBLAS_NUM_THREADS = "1"
$env:OMP_NUM_THREADS = "1"
python -m pytest -q
python scripts/audit_v9.py
```

Expected core checks:

```text
101 passed
v7 audit: 40 passed, 0 failed
v8 audit: 43 passed, 0 failed
v9 audit: 47 passed, 0 failed
```

## Independent-data continuation

Original TUM RGB-D archives are not stored in Git. When authorized archives are
available:

```bash
python scripts/acquire_v9_data.py \
  --offline-archive-dir /path/to/archives \
  --receipt results/v9_data/acquisition.json
```

After structural quality checks and split sealing, use the sequence preparation and
blind runner described in `SLAM_ABC_v9_Reproduction_README.md`.

## Repository map

- `slam_reliability/`: reusable research components
- `experiments/`: versioned experiment runners
- `scripts/`: acquisition, validation, and independent audits
- `tests/`: contract and regression tests
- `results/`: frozen compact caches, summaries, and audit receipts
- `provenance/`: source manifests and environment metadata
- `release/`: private release notes and deployment helpers

## Private release

Run `release/publish_private_repo.ps1` on a machine authenticated with GitHub CLI.
The script creates or updates `ReviveCoding/slam-abc-reliability` as a private
repository, pushes the frozen tag, and creates a private GitHub pre-release.

## Ownership

Copyright 2026 Jinwoo Bae. All rights reserved.
