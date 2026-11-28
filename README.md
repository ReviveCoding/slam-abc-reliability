# SLAM-ABC Reliability

Private research repository for reliability-conditioned RGB-D relative pose estimation.

Development version: `v0.10.0-alpha.1`

Frozen private release: `v0.9.0-alpha.2`

Visibility: Private

## Research objective

The project studies when a measurement correction should be applied, reduced, or
rejected rather than applying every predicted correction unconditionally. The current
frontend compares a branch-preserving Half correction with a Full corrected PnP
candidate and uses temporally persistent endpoint disagreement to select among frozen
risk profiles.

## Current evidence

The branch preserves the complete v7-v9 development evidence and adds the v10
standard-baseline study:

- frozen Conservative, Balanced, and Gain-oriented profiles remain unchanged
- four independent calibration recordings and six sealed blind recordings
- calibration-selected OpenCV Iterative, EPnP, AP3P, P3P, and mask-LM baselines
- frozen Open3D color and hybrid RGB-D odometry baselines
- pairwise, short-horizon, segment-relative trajectory, harm, failure, memory, and runtime metrics
- exact-lock Python 3.11.9, OpenCV 4.10.0, and Open3D 0.19.0 validation
- 199 passing tests and successful independent readback of 146,268 sparse and 34,416 direct blind rows

The independent result is a No-go, not a superiority result. Balanced achieved a
record-equal mean pair gain of 1.14% and reduced segment translation and rotation
drift by 42.49% and 53.84%, but pair gain was negative on four of six blind
recordings, worst-record gain was -6.18%, and severe harm was nonzero. It did not
pass the frozen Tier-1 PnP, trajectory, or cross-family gates.

## Evidence boundary

The project has not established:

- general superiority over standard sparse PnP or direct RGB-D odometry
- robust generalization of the frozen dual-mode thresholds across unseen motion regimes
- natural feature-localization bias correction
- local bundle-adjustment improvement
- ORB-SLAM2, ORB-SLAM3, or full-SLAM superiority
- real-time deployment readiness
- a safety guarantee

See `CLAIM_LEDGER.md`, `KNOWN_LIMITATIONS.md`, and
`SLAM_ABC_v10_Analysis_KO.md` before using any result.

## Baseline expansion

The tiered comparison is now implemented and evaluated. It includes standard OpenCV
PnP/RANSAC variants, baseline-mask LM, compute-matched sampling, and Open3D color and
hybrid RGB-D odometry. The frozen Balanced method did not pass the preregistered
pairwise and trajectory gates, so ORB-SLAM2 and stronger system integration remain
No-go. See `docs/BASELINE_COMPARISON_PLAN.md`,
`docs/V10_BASELINE_PROTOCOL.md`, and `docs/V10_IMPLEMENTATION_STATUS.md`.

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

Expected frozen-release checks:

```text
101 passed
v7 audit: 40 passed, 0 failed
v8 audit: 43 passed, 0 failed
v9 audit: 47 passed, 0 failed
```

V10 exact-lock validation on the development branch:

```powershell
pwsh -File .\scripts\bootstrap_v10_environment.ps1
pwsh -File .\scripts\validate_v10.ps1
```

Expected V10 checks:

```text
199 passed
v10 audit: pass
pairwise_accuracy_passed: false
trajectory_accuracy_passed: false
runtime_contract_passed: true
```

## V10 data and large artifacts

Original TUM RGB-D archives are not stored in Git. The sealed split manifest, archive
hashes, readiness receipt, compact metrics, frozen configurations, and No-go decisions
are versioned. Large raw matrices are distributed only through the private v10 release
asset and are verified by SHA-256 before audit.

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
