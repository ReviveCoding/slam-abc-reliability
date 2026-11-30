# SLAM-ABC v11 reproduction

## Reproduce the risk, value and selector evaluation

Start from the private release inputs and the committed canonical v11 candidate/context bundles. The runner checks the frozen environment, source receipts, action alignment, masks and pose arithmetic. The independent audit also requires the local v10 full-results release archive. The [head protocol](docs/V11_HEAD_PROTOCOL.md) was committed at `fa8710f` before fitting.

Use a repository clone with full Git history and the original release tags. The [evidence restoration helper](scripts/restore_v11_evidence.py) recovers the required historical archives and verifies existing inputs before use. It requires GitHub CLI access to the private repository for missing release downloads. A source ZIP alone does not contain the historical Git objects required by the audits.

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
.\.venv-v10\Scripts\python.exe scripts/restore_v11_evidence.py
.\.venv-v10\Scripts\python.exe -m pytest -p no:cacheprovider -q tests/test_v11_heads.py tests/test_v11_independent_summary.py tests/test_v11_publication.py tests/test_v11_phase2.py tests/test_v11_oracle_reuse.py tests/test_v10_environment.py *> "$v11/focused.log"
.\.venv-v10\Scripts\python.exe experiments/run_v11_heads.py *> "$v11/heads.log"
.\.venv-v10\Scripts\python.exe scripts/diagnose_v11_heads.py *> "$v11/diagnostics.log"
.\.venv-v10\Scripts\python.exe scripts/audit_v11_heads.py *> "$v11/audit.log"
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
| [audit/FINAL_AUDIT.json](results/v11_validity_risk_value/audit/FINAL_AUDIT.json) | Final independent readback counts, release and raw-file hashes, SHA-256 bundle digests and development decision |
| [audit/INITIAL_AUDIT.json](results/v11_validity_risk_value/audit/INITIAL_AUDIT.json) | Preserved receipt from before summary, promotion metadata and diagnostic arithmetic checks were expanded |
| [audit/history/5246f9b/PROVENANCE.json](results/v11_validity_risk_value/audit/history/5246f9b/PROVENANCE.json) | First CI failure, its checkout-line-ending cause and hashes of four preserved pre-fix audit/test artifacts |
| [audit/history/acd8693/PROVENANCE.json](results/v11_validity_risk_value/audit/history/acd8693/PROVENANCE.json) | Verified checkpoint preserved before release preparation, including the prior successful CI link and original audit/test hashes |
| [audit/FULL_TEST_RECEIPT.json](results/v11_validity_risk_value/audit/FULL_TEST_RECEIPT.json) | Full-suite command, 339-test outcome, source hashes and final-audit binding |
| [audit/FULL_TESTS.xml](results/v11_validity_risk_value/audit/FULL_TESTS.xml) and [audit/FULL_TEST_OUTPUT.txt](results/v11_validity_risk_value/audit/FULL_TEST_OUTPUT.txt) | JUnit counts and preserved pytest output |

The development table includes all 239 scheduled steps per recording. The primary loss and severe-harm counts exclude the nine steps with a sealed missing reference. A window spanning one of those steps remains in scheduled counts and has an empty objective. A failed estimate within a fully referenced window incurs the penalty. For component targets, two valid composed endpoints are needed. Record-equal trajectory means are computed after averaging within each record. Risk and value prediction diagnostics also report pooled counts to make denominators inspectable.

## Independent verification and CI

The enhanced independent audit completed on 2026-11-30 with status `verified`; its receipt digest is `743ce01bbb3d5d9cb5ababfc25dea6b471ddd979e06e22e784a4f5e681e1dcc5`. It checked 15 folds, 114,720 risk rows, 344,160 value rows and 76,480 decision rows against the canonical 2,390 scheduled and 2,381 covered pairs. The development decision remains No-go.

The full regression suite completed on 2026-11-30 with 339 passed, zero failures, zero errors and zero skipped tests. Pytest reported 53.65 seconds; the receipt records approximately 56.16 seconds for the complete wrapper. The source hashes checked before and after the run were unchanged. The preserved stdout uses LF line endings for Git, and the receipt records both its hash and the original capture hash. See the full-test receipt, JUnit XML and preserved output linked above.

The [readback script](scripts/audit_v11_heads.py) reconstructs targets, chronological dispatch and trajectories and recomputes risk diagnostics, selected value diagnostics, record-equal selector summaries, promotion decisions and the gate/ranking decomposition. The [independent summary tests](tests/test_v11_independent_summary.py) use hand-calculated examples and deliberate changes to detect pooled-versus-record-equal weighting errors, changed denominators, stale promotion metadata and altered diagnostics. These checks use the saved forecasts; they do not independently refit the learned heads or probability calibration. Secondary risk-budget tuning scores and some value statistics are not independently rederived. A matching file digest alone is not a numerical check of every field.

The first CI run on `5246f9b` passed 300 tests and failed the frozen-worktree check because the audit rejected PowerShell CRLF line endings required by the frozen checkout attributes. Its four committed audit/test artifacts are preserved byte-identically under [audit/history/5246f9b/](results/v11_validity_risk_value/audit/history/5246f9b/), with the failed run, cause, commit and hashes in the provenance record linked above. The checkout-line-ending check was corrected before repeating the audit and full suite.

The [publication change manifest](release/v0.11.0-alpha.1/PUBLICATION_CHANGES.json) records the baseline, preparation-parent and approved publication SHA-256 values for seven reviewed administrative files. It identifies the release-version, documentation, privacy-check and CI-routing changes while the scientific evidence remains frozen. The [verified checkpoint before release preparation](results/v11_validity_risk_value/audit/history/acd8693/PROVENANCE.json) preserves its original audit and full-test artifacts with the successful CI reference.

Preserve the committed audit and test receipts. The main head-audit command intentionally omits `--save`: it verifies the committed bundle on another checkout without replacing the saved receipt. Legitimate Windows checkout line endings can change physical-file hashes in a newly computed receipt while preserving the frozen Git blob content. The audit still checks that content and correctly refuses to overwrite a different existing final receipt. Reserve `--save` for creating a new receipt under a separately identified reproduction destination supplied with `--root`, after preserving prior evidence. The Phase 2 `--save` invocation below records the historical run.

The [v11 CI workflow](.github/workflows/v11-ci.yml) runs on pushes to `main` and `exp/v11-validity-risk-value`, pull requests targeting either branch, and manual dispatch. A clean checkout uses full Git history, Python 3.11.9 and the frozen numerical lock. CI and local reproduction use [scripts/restore_v11_evidence.py](scripts/restore_v11_evidence.py) to restore historical inputs.

The alpha.1 reproducibility archive is recovered byte-for-byte from [historical commit `acd8693`](https://github.com/ReviveCoding/slam-abc-reliability/blob/acd8693c4925bb2584985db0ff2fb978f673a9b4/release/assets/SLAM_ABC_v0.9.0-alpha.1_Reproducibility_Bundle.zip); it is not part of the current tracked source tree. Its SHA-256 remains `bee618d423ce354aea5412ab246d27d810e7345678e37a1fa68fbeba0a7a271a`, as pinned in the [historical manifest](release/assets/SLAM_ABC_v0.9.0-alpha.1_SHA256.txt). Missing alpha.2 and v10 archives are downloaded from their original private releases. The helper verifies all three historical SHA-256 manifests, restores only missing `results/v10_baselines/` files, and checks the complete 55-file inventory and every restored or existing file's archive hash.

CI logs and JUnit output are collected under `.tmp/v11-ci/` and retained as `v11-verification-<run_id>` for 14 days, including failed runs. A configured workflow does not establish a successful remote run; inspect the actual run status and its retained logs.

The next study is specified in [V11_NEXT_EXPERIMENT_PROTOCOL.md](docs/V11_NEXT_EXPERIMENT_PROTOCOL.md). It has not been implemented or executed and does not change the current No-go or authorize repeats, confirmation or downstream integration.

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
