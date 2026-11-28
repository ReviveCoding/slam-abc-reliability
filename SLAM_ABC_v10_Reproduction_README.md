# SLAM-ABC v10 Reproduction Guide

## Scope

This guide reproduces the v10 standard-baseline artifact. It does not include the original TUM RGB-D archives and does not upgrade the controlled injected-bias result into a natural-bias or full-SLAM claim.

## 1. Checkout

```bash
git clone git@github.com:ReviveCoding/slam-abc-reliability.git
cd slam-abc-reliability
git checkout v0.10.0-alpha.1
```

## 2. Exact environment

Windows PowerShell 7:

```powershell
pwsh -File .\scripts\bootstrap_v10_environment.ps1
```

The environment is created under `.venv-v10` with Python 3.11.9 and the exact `requirements-v10-lock.txt` versions. The public v10 runners refuse mismatched Python, OpenCV, Open3D, numerical packages, environment name, or BLAS-thread settings.

## 3. Full result asset

Download the private release asset:

```text
SLAM_ABC_v0.10.0-alpha.1_Full_Results.zip
```

Verify it with:

```text
SLAM_ABC_v0.10.0-alpha.1_SHA256.txt
```

Extract the archive at the repository root. It restores `results/v10_baselines/`, including the four large raw matrices that are intentionally excluded from Git history.

## 4. Artifact-only audit

The following audit does not require the original RGB-D archives:

```powershell
$env:OPENBLAS_NUM_THREADS = '1'
$env:OMP_NUM_THREADS = '1'
$env:MKL_NUM_THREADS = '1'
.\.venv-v10\Scripts\python.exe scripts\check_v10_environment.py
.\.venv-v10\Scripts\python.exe scripts\audit_v10_release.py
```

It validates:

1. exact package lock
2. sparse and direct calibration readback
3. frozen configuration hashes
4. sparse blind raw rows and aggregates
5. Open3D blind raw rows and aggregates
6. split and freeze binding
7. failure denominators and runtime completeness

It cannot re-open the original RGB-D bytes or reconstruct the physical-pair schedule without the sealed source archives.

## 5. Full source validation

On the authorized source machine with the sealed TUM archives and extracted recordings:

```powershell
pwsh -File .\scripts\validate_v10.ps1
```

This additionally checks source-frame hashes, selected physical pairs, structural and readiness contracts, diagnostics, figures, cross-family decisions, downstream No-go receipts, and the final environment binding.

Expected final result:

```text
199 passed
v10 audit: pass
pairwise_accuracy_passed: false
trajectory_accuracy_passed: false
runtime_contract_passed: true
local_ba_accuracy_go: false
```

## 6. Key evidence files

```text
SLAM_ABC_v10_Analysis_KO.md
CLAIM_LEDGER.md
KNOWN_LIMITATIONS.md
docs/V10_BASELINE_PROTOCOL.md
docs/V10_IMPLEMENTATION_STATUS.md
results/v10_baselines/compact/V10_COMPACT_SUMMARY.json
results/v10_baselines/sparse_blind/summary.csv
results/v10_baselines/sparse_blind/record_metrics.csv
results/v10_baselines/open3d_blind/summary.csv
results/v10_baselines/open3d_blind/record_metrics.csv
results/v10_baselines/sparse_diagnostics/diagnostic_summary.json
results/v10_baselines/cross_family/CROSS_FAMILY_DECISION.json
results/v10_baselines/readiness/DOWNSTREAM_READINESS.json
```

## 7. Evidence boundary

The v10 blind records are final evidence and must not be used for tuning. A future algorithm revision requires separate development records and a new independent test set. Local BA and ORB-SLAM integration remain blocked by the frozen No-go result.
