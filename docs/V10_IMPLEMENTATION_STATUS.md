# V10 implementation status

Branch: `exp/v10-standard-baselines`

Version: `v0.10.0-alpha.1`

## Completed

1. Preserved all frozen v7-v9 code, results, policies, hashes, negative results, and the `v0.9.0-alpha.2` release.
2. Added canonical source identity, archive SHA admission, structural eligibility, evaluation readiness, split sealing, and readback contracts.
3. Acquired and sealed four independent calibration and six independent blind TUM RGB-D recordings.
4. Implemented standard OpenCV Iterative, EPnP, AP3P, P3P, and baseline-mask LM adapters.
5. Implemented Open3D color and hybrid RGB-D odometry adapters.
6. Implemented common pose, failure, runtime, memory, aggregation, calibration, freeze, blind gate, and independent audit contracts.
7. Ran the 82-configuration sparse calibration grid and the six-configuration Open3D calibration grid.
8. Froze the primary Tier-1 comparator and Open3D configurations before blind interpretation.
9. Completed sparse and Open3D blind matrices.
10. Completed record-level statistics, cross-family analysis, figures, downstream readiness, and exact-lock validation.

## Verification

| Check | Result |
| --- | ---: |
| Exact Python | 3.11.9 |
| OpenCV | 4.10.0 |
| Open3D | 0.19.0 |
| BLAS thread variables | all 1 |
| Tests | 199 passed |
| Synthetic attempts | 80 |
| Synthetic valid poses | 60 |
| Retained synthetic failures | 20 |
| Sparse blind rows | 146,268 |
| Sparse physical method-pairs | 24,293 |
| Sparse retained failures | 5,196 |
| Open3D blind rows | 34,416 |
| Open3D physical method-pairs | 5,716 |
| Open3D retained failures | 0 |
| Independent v10 audit | pass |
| Environment validation | pass |

## Independent result

Balanced achieved a record-equal mean pair gain of approximately 1.14%, translation drift reduction of approximately 42.49%, and rotation drift reduction of approximately 53.84%. However, four of six recording gains were negative, median gain was approximately -0.81%, worst-record gain was approximately -6.18%, and severe harm was nonzero.

The frozen decisions are:

```text
pairwise_accuracy_passed: false
trajectory_accuracy_passed: false
runtime_contract_passed: true
local_ba_accuracy_go: false
orb_slam2_odometry_go: false
orb_slam2_full_system_go: false
orb_slam3_go: false
cross_family_competitive: false
```

The calibration-selected primary Tier-1 comparator was `mask_lm_frozen`. Balanced did not meet the preregistered two-percentage-point advantage or reliability constraints. Open3D hybrid was much stronger on pairwise bounded loss and failure rate, while Balanced had lower segment trajectory RMSE, harm, severe harm, and runtime. The frozen cross-family gate still failed.

## Environment resolution

An early audit mixed Python 3.11/OpenCV 4.10 calibration artifacts with Python 3.12/OpenCV 4.13 code. The configuration hash mismatch was a correct fail-closed refusal.

The final fix is:

1. `.venv-v10` dedicated environment
2. `requirements-v10-lock.txt` exact package lock
3. environment guard on every public v10 runner
4. one-thread BLAS contract
5. registry-version and artifact-hash validation
6. `scripts/bootstrap_v10_environment.ps1`
7. `scripts/validate_v10.ps1`
8. `results/v10_baselines/data/V10_ENVIRONMENT_VALIDATION.json`
9. dedicated GitHub Actions v10 contract job

## Reproduction

```powershell
pwsh -File .\scripts\bootstrap_v10_environment.ps1
pwsh -File .\scripts\validate_v10.ps1
```

The first script creates the exact `.venv-v10` environment. The second verifies the environment, runs all tests, independently reaggregates the blind matrices, regenerates diagnostics and figures, updates downstream No-go receipts, and writes the final environment binding.

## Artifact policy

Compact receipts, hashes, configuration freezes, summaries, diagnostics, figures, and the final report are committed. Large raw matrices remain outside ordinary Git history and are packaged as a SHA-256-verified private release asset.

## Next research step

The v10 blind set is final and cannot be used for tuning. A future method must use separate development recordings to address motion-regime dependence, pairwise-versus-trajectory conflict, and severe branch transitions, then use a new independent test set. Local BA and ORB-SLAM integration remain blocked until that new method passes new pairwise and trajectory gates.
