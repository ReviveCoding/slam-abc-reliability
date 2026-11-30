# SLAM-ABC v11 reproduction

## Reproduce the risk, value and selector evaluation

Start from the private release inputs and the committed canonical v11 candidate/context bundles. The runner checks the frozen environment, source receipts, action alignment, masks and pose arithmetic. The independent audit also requires the local v10 full-results release archive. The [head protocol](docs/V11_HEAD_PROTOCOL.md) was committed at `fa8710f` before fitting.

Run the following in PowerShell at the repository root. The commands use one numerical worker. Evaluation takes place on the ten development recordings. Exact reruns using the committed inputs compare the generated bundles byte-for-byte. A fresh destination under the v11 results directory can also be supplied with `--output` to the head runner and `--root` to the two readback scripts.

```powershell
$env:OPENBLAS_NUM_THREADS = '1'
$env:OMP_NUM_THREADS = '1'
$env:MKL_NUM_THREADS = '1'
$env:BLIS_NUM_THREADS = '1'
$env:VECLIB_MAXIMUM_THREADS = '1'
$env:NUMEXPR_NUM_THREADS = '1'
$env:GOTO_NUM_THREADS = '1'
$env:PYTHONDONTWRITEBYTECODE = '1'
$env:PYTHONUTF8 = '1'
$v11 = 'results/v11_validity_risk_value'
.\.venv-v10\Scripts\python.exe -m pytest -p no:cacheprovider -q tests/test_v11_heads.py tests/test_v11_phase2.py tests/test_v11_oracle_reuse.py tests/test_v10_environment.py *> "$v11/focused.log"
.\.venv-v10\Scripts\python.exe experiments/run_v11_heads.py *> "$v11/heads.log"
.\.venv-v10\Scripts\python.exe scripts/diagnose_v11_heads.py *> "$v11/diagnostics.log"
.\.venv-v10\Scripts\python.exe scripts/audit_v11_heads.py --save *> "$v11/audit.log"
.\.venv-v10\Scripts\python.exe -m pytest -p no:cacheprovider -q *> "$v11/full.log"
```

Check each process exit code before continuing. The risk predictions contain one row per outer design, physical step, action and model. Value predictions have one row per design, step, action, horizon and component with columns for the four model families. In both files, `held` identifies the outer test group. Blank labels indicate an unavailable objective. A scored combined failure always costs 1.0. The selector's mask uses bit positions in N, M, P25, P50, P75, P100, H, F order. M remains available at score zero as an explicit fallback. The historical Full-use comparator observes only earlier frozen modes. Its history is reset for each recording.

| Output under `results/v11_validity_risk_value` | How to inspect it |
| --- | --- |
| `risk/` | Probabilities, bin upper estimates, per-action thresholds, budget curves, calibration and false-safe counts |
| `value/` | First-action targets and forecasts, fitted sample counts, residual allowances, dispatched endpoints and comparisons against both simple baselines |
| `selector/` | Training/calibration/tuning/test IDs, fit medians/scales, measured costs, exact decisions, all overlapping windows, record and atlas summaries, schemas and checks |
| `promotion/` | Eligibility and execution status for development, six repeats, confirmation and each downstream prerequisite |
| `diagnostics/` | Admission and ranking components of regret, sensitivity to the lower estimate, cost and smoothing |
| `audit/FINAL_AUDIT.json` | Independent readback counts, release and raw-file hashes, signed bundle digests and development decision |

The development table includes all 239 scheduled steps per recording. The primary loss and severe-harm counts exclude the nine steps with a sealed missing reference. A window spanning one of those steps remains in scheduled counts and has an empty objective. A failed estimate within a fully referenced window incurs the penalty. For component targets, two valid composed endpoints are needed. Record-equal trajectory means are computed after averaging within each record. Risk and value prediction diagnostics also report pooled counts to make denominators inspectable.

## Reproduce the upstream canonical geometry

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
