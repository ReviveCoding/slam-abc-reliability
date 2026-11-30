# SLAM-ABC Reliability

Reliability-conditioned RGB-D relative pose estimation with bias correction, calibrated action selection, and reproducible trajectory evaluation.

Current release: [v0.11.0-alpha.1](https://github.com/ReviveCoding/slam-abc-reliability/releases/tag/v0.11.0-alpha.1)

Visibility: Private. Status: research prerelease. Development promotion: No-go.

## Research objective

The project studies when a predicted measurement correction should be applied, reduced, or rejected. The pipeline compares uncorrected, partial, Half, and Full correction candidates; estimates immediate risk and short-horizon value; and selects an action with an explicit baseline fallback.

The current study separates candidate quality, risk admission, action ranking, and trajectory composition. It evaluates controlled injected post-matching pixel bias and preserves failures, missing references, and unfavorable outcomes.

## Current v11 evidence

All ten recordings from the v10 study are reused as development data. The canonical evaluation uses label seed 11 and sampler seed 101, with 2,390 scheduled steps and 2,381 reference-covered pairs. Ten leave-one-recording-out folds and five leave-one-motion-group-out folds keep fitting, calibration, tuning, and outer evaluation records separate.

| Result | Leave one recording out | Leave one motion group out |
| --- | ---: | ---: |
| Mean pair loss, with equal recording weights | 0.03697713 | 0.03697835 |
| Reduction of mean pair loss relative to baseline-mask LM | 0.12375% | 0.12048% |
| Mean of recording-normalized relative pair gains | 3.90593% | 4.28682% |
| Recordings with negative pair gain | 1 | 1 |
| Severe harmful pairs | 15 | 17 |
| Estimator failures | 81 | 81 |

The baseline-mask LM comparator has mean pair loss 0.03702295, no severe harmful pairs, and 81 failures. The two gain rows use different denominators and must not be interchanged. Values and definitions are documented in the [analysis](SLAM_ABC_v11_Analysis_KO.md), [record-level results](results/v11_validity_risk_value/selector/records.csv), and [development decision](results/v11_validity_risk_value/promotion/DEVELOPMENT_GO_NO_GO.json).

Both evaluation designs fail four required conditions: nonnegative gain on every recording, severe harm no greater than the comparator on every recording, and at least 80% retention of the fixed constrained-oracle improvement at horizons 5 and 10. The development decision remains No-go.

The [next experiment protocol](docs/V11_NEXT_EXPERIMENT_PROTOCOL.md) specifies separate admission and ranking changes with matched controls. It is a design, with no new experimental results in this release. The six-repeat study, new confirmatory evaluation, efficiency promotion, local bundle adjustment, and native SLAM integration remain conditional on their original prerequisites.

## Start here

| Purpose | Reference |
| --- | --- |
| Comprehensive technical report, mathematical methods, and evidence | [English report](docs/reports/SLAM_ABC_Comprehensive_Technical_Report_EN.md), [PDF](docs/reports/SLAM_ABC_Comprehensive_Technical_Report_EN.pdf), and [Word](docs/reports/SLAM_ABC_Comprehensive_Technical_Report_EN.docx) |
| Verified contributions and resume bullet options | [English brief](docs/reports/SLAM_ABC_Resume_Brief_EN.txt), [PDF](docs/reports/SLAM_ABC_Resume_Brief_EN.pdf), and [Word](docs/reports/SLAM_ABC_Resume_Brief_EN.docx) |
| Portable report sources, figures, and historical evidence | [Report package guide](docs/reports/README.md) |
| Documentation release and checksummed downloads | [reports-v0.11.0-2026-11-30](https://github.com/ReviveCoding/slam-abc-reliability/releases/tag/reports-v0.11.0-2026-11-30) |
| Latest methods, results, and failure analysis | [V11 analysis](SLAM_ABC_v11_Analysis_KO.md) |
| Reproduction procedure and artifact definitions | [V11 reproduction guide](SLAM_ABC_v11_Reproduction_README.md) |
| Move the complete workspace and resume on another computer | [Portable workspace guide](docs/PORTABLE_WORKSPACE.md) |
| Preregistered evaluation and data partitions | [Head protocol](docs/V11_HEAD_PROTOCOL.md) |
| Supported claims and qualifications | [Claim ledger](CLAIM_LEDGER.md) and [known limitations](KNOWN_LIMITATIONS.md) |
| Independent physical and numerical readback | [Final audit](results/v11_validity_risk_value/audit/FINAL_AUDIT.json) |
| Published scientific-release regression receipt (339 tests) | [v0.11.0-alpha.1 test receipt](results/v11_validity_risk_value/audit/FULL_TEST_RECEIPT.json) |
| Published documentation-release verification (376 tests per run) | [Report release verification](https://github.com/ReviveCoding/slam-abc-reliability/releases/download/reports-v0.11.0-2026-11-30/SLAM_ABC_Reports_VERIFICATION.json) |
| CI for the current main and v11 branches | [v11 verification workflow](https://github.com/ReviveCoding/slam-abc-reliability/actions/workflows/v11-ci.yml) |
| Scientific-release contents and interpretation | [Release notes](release/v0.11.0-alpha.1/RELEASE_NOTES.md) |

## Verification and reproduction

The complete verification requires a repository clone with full Git history and the original release tags. A source ZIP does not contain that history. The [v11 CI workflow](.github/workflows/v11-ci.yml) creates the frozen Python 3.11.9 environment, verifies historical release checksums, restores missing v10 evidence, runs the full test suite, and independently reads back the upstream and latest v11 results.

For local Windows verification, use Git, CPython 3.11.9, and the Python launcher, or invoke the setup helper with the full path to that exact Python executable. GitHub CLI authentication is required only when a missing historical asset must be downloaded from this private repository. The prepared [portable workspace](docs/PORTABLE_WORKSPACE.md) supplies a Windows runtime, dependency wheels, Git history, and verified local assets for offline setup.

Run these commands from the repository root. The setup helper verifies the Python version, creates the numerical environment, restores historical inputs, and then validates the complete environment. Stop if any command returns a nonzero exit code.

```powershell
$python3119 = (& py -3.11 -c "import sys; assert sys.version_info[:3] == (3, 11, 9), sys.version; print(sys.executable)").Trim()
if ($LASTEXITCODE -ne 0) { throw 'CPython 3.11.9 is required.' }
& $python3119 scripts/setup_v11_workspace.py
if ($LASTEXITCODE -ne 0) { throw 'Workspace setup failed.' }

$slamThreadVariables = @(
    'OPENBLAS_NUM_THREADS', 'OMP_NUM_THREADS', 'MKL_NUM_THREADS',
    'BLIS_NUM_THREADS', 'VECLIB_MAXIMUM_THREADS',
    'NUMEXPR_NUM_THREADS', 'GOTO_NUM_THREADS'
)
foreach ($slamThreadVariable in $slamThreadVariables) {
    Set-Item -Path "Env:$slamThreadVariable" -Value '1'
}
$env:PYTHONDONTWRITEBYTECODE = '1'
$env:PYTHONUTF8 = '1'

.\.venv-v10\Scripts\python.exe scripts/check_v10_environment.py --environment-only
if ($LASTEXITCODE -ne 0) { throw 'Environment verification failed.' }
.\.venv-v10\Scripts\python.exe -m pytest -p no:cacheprovider -q
if ($LASTEXITCODE -ne 0) { throw 'Regression verification failed.' }
.\.venv-v10\Scripts\python.exe scripts/audit_v11_phase2.py
if ($LASTEXITCODE -ne 0) { throw 'Upstream evidence verification failed.' }
.\.venv-v10\Scripts\python.exe scripts/audit_v11_heads.py
if ($LASTEXITCODE -ne 0) { throw 'Latest evidence verification failed.' }
.\.venv-v10\Scripts\python.exe scripts/verify_report_artifacts.py
if ($LASTEXITCODE -ne 0) { throw 'Report artifact verification failed.' }
```

The restoration helper writes only missing historical inputs and verifies existing files before use. The audit commands above verify the committed evidence without replacing its receipts. See the [reproduction guide](SLAM_ABC_v11_Reproduction_README.md) for new evaluation destinations, canonical geometry reconstruction, and the exact numerical environment.

The independent readback reconstructs labels, chronological actions, composed trajectories, selected aggregates, and promotion arithmetic from saved artifacts. It does not independently refit the learned heads or probability calibration, and does not rederive every secondary tuning statistic. Successful verification establishes consistency within that scope; it does not change the performance decision.

## Earlier research checkpoints

The v7-v9 study developed frozen Conservative, Balanced, and Gain-oriented profiles. The v8 aggregate regression was reproduced to a maximum difference of 1.78e-15. The [v0.9.0-alpha.2 release](https://github.com/ReviveCoding/slam-abc-reliability/releases/tag/v0.9.0-alpha.2) preserves that evidence and its original verification instructions.

The [v0.10.0-alpha.1 release](https://github.com/ReviveCoding/slam-abc-reliability/releases/tag/v0.10.0-alpha.1) added four independent calibration recordings, six sealed blind recordings, calibration-selected OpenCV PnP/mask-LM baselines, and Open3D color/hybrid RGB-D odometry. Balanced achieved mean recording-normalized pair gain of approximately 1.14%, with four negative recordings and worst gain approximately -6.18%. Segment-relative translation and rotation drift decreased by approximately 42.49% and 53.84%, but the frozen independent gates failed. See the [v10 analysis](SLAM_ABC_v10_Analysis_KO.md) and [baseline protocol](docs/V10_BASELINE_PROTOCOL.md).

Those historical results retain their original data roles and claims. Reusing the recordings in v11 provides development evidence only.

## Evidence boundary

This project has not established general superiority over conventional sparse PnP or direct RGB-D odometry, natural feature-localization bias correction, improvement of local bundle adjustment or a complete SLAM system, real-time deployment readiness, or a safety guarantee.

Original TUM RGB-D archives are not included in Git. Historical raw matrices are distributed through private release assets with SHA-256 verification. Recomputing image-level geometry also requires the original recordings and their acquisition receipts.

## Repository map

- `slam_reliability/`: reusable research components
- `experiments/`: versioned experiment runners
- `scripts/`: evidence restoration, validation, and independent audits
- `tests/`: contract and regression tests
- `results/`: candidate caches, predictions, summaries, and audit receipts
- `provenance/`: source manifests and environment metadata
- `release/`: versioned release notes, metadata, and packaging records

## Ownership

Copyright 2026 Jinwoo Bae. All rights reserved.
