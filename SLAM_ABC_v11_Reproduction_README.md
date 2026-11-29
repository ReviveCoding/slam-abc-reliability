# SLAM-ABC v11 reproduction through Phase 2

The Phase 1 protocol and readback are preserved in [the oracle analysis](results/v11_validity_risk_value/oracle_reuse/ANALYSIS.md). Phase 2 adds the ten-recording canonical replay described below.

Phase 2 starts from Phase 1 commit `db595e215025eb73c1db75793b4cdc0be3d04515`. All ten v10 recordings count as development evidence. The split seal, raw matrix manifest and mask-LM freeze are pinned in the runner. The local v10 split receipt resolves the original read-only frame roots. Reproduction requires those recordings, their original archives and subset receipts, the frozen model files and the private v10 raw evidence.

## Reproduce

Run from the repository root. Use a fresh output directory to retain the committed measurements. The runner sets the numerical thread limits before importing the scientific stack and checks the v10 environment. The frozen frontend configures one OpenCV thread. The candidate stage uses at most two recording workers. The analysis runs in one process.

```powershell
.\.venv-v10\Scripts\python.exe experiments/run_v11_phase2.py all --workers 2 --output .tmp/v11-phase2-reproduction
```

The committed run used two stage invocations with the default output root.

```powershell
.\.venv-v10\Scripts\python.exe experiments/run_v11_phase2.py candidates --workers 2
.\.venv-v10\Scripts\python.exe experiments/run_v11_phase2.py analyze
.\.venv-v10\Scripts\python.exe scripts/audit_v11_phase2.py --save
```

The focused verification command is

```powershell
$env:OPENBLAS_NUM_THREADS = '1'
$env:OMP_NUM_THREADS = '1'
$env:MKL_NUM_THREADS = '1'
$env:BLIS_NUM_THREADS = '1'
$env:VECLIB_MAXIMUM_THREADS = '1'
$env:NUMEXPR_NUM_THREADS = '1'
$env:GOTO_NUM_THREADS = '1'
.\.venv-v10\Scripts\python.exe -m pytest -q tests/test_v11_phase2.py tests/test_v11_oracle_reuse.py tests/test_v10_environment.py
```

## Geometry and evaluation

The physical key is recording, pair, label seed 11 and sampler seed 101. All actions share the original ordered correspondences. Scheduled PnP uses the v10 48-subset schedule and original per-pair seed. N estimates on injected pixels. M refines the original baseline estimate and mask using the frozen 50-iteration LM configuration. P and T use the same initializer, mask and LM configuration as M. Their targets subtract the selected fraction of the frozen prediction or the known injected component. H runs the v10 half-correction hysteresis with 3/4-pixel cutoffs. F and TF rerun full scheduled PnP on their respective corrected pixels. T and TF are diagnostic controls.

Only covered pairs receive candidate rows. The pair table retains every scheduled reference and coverage flag. On covered pairs an absent estimate incurs 1.0. Valid losses sum squared translation error in metres and 0.1 times squared principal rotation error in radians. A severe row exceeds N loss plus 0.001. Missing references break trajectory windows. The N/M/H/F horizon comparator follows the exact Phase 1 H=3 and H=5 searches and the H=10 width-64 beam. The expanded oracle additionally measures the value of the predicted partial actions on the pair objective.

The model gap compares P with T at matched strengths. The full-strength branch gap compares TF with T100. Frozen Balanced and Gain measure policy regret relative to N/M/H/F. For the expanded menu, total pair regret relative to the best diagnostic candidate splits additively into the policy loss above the legal minimum and the legal minimum above the minimum including controlled truth. Tables by regime report pooled means within each named stratum. Overall comparisons in the analysis give each recording equal weight.

## Artifact map

| Directory | Contents |
| --- | --- |
| `candidates/` | Canonical long candidate table, scheduled pairs, source hashes, environment and raw readback receipt |
| `context/` | Online feature allowlist, online table, metadata atlas, pair and sequence oracle gaps, exact analysis and readback decision |
| `taxonomy/` | Severe candidate row IDs, observed proxies, priority categories, frequencies with denominators and representative cases |
| `trust_region/` | Physical threshold grid, nine-record training scores per fold, held-out actions, metrics, analysis and promotion decision |

CSV floating-point fields use 17 significant digits. Read with round-trip parsing. A blank loss on a trajectory window marks an uncovered reference. Empty residual and pose fields indicate unavailable measurements. Candidate and policy runtimes include host-dependent measured stages, so fresh runtime-bearing files acquire new hashes. Fold evaluation is deterministic for a fixed candidate bundle, including the runtime tie-break.
