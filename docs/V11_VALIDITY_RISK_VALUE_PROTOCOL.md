# SLAM-ABC v11 Phase 1 protocol

All ten v10 recordings are v11 development evidence only and cannot serve as v11 confirmatory data. Phase 1 reuses the six recordings originally designated blind in v10. The four v10 calibration recordings also remain excluded from confirmation. The machine-readable protocol lists their canonical IDs and pins the released sparse matrix by size and SHA-256. Every oracle uses reference poses offline. Its outputs are development diagnostics and ineligible for deployment or promotion.

## Pair readback

For each of the six recordings verify physical pair indices 1–239 on the full Cartesian schedule of label seeds 11, 23, 37 and sampler seeds 101, 211. The canonical repeat is (11, 101). Match rows by recording, physical pair, label seed and sampler seed. Require one row per method, common input and reference for each physical pair, the scheduled RNG seed, and a common baseline loss within each repeat. Check each frozen profile against its recorded H/F endpoint or its explicit failure fallback.

| Action | Frozen v10 method |
| --- | --- |
| N | `no_correction` |
| M | `mask_lm_frozen` |
| H | `half` |
| F | `full` |

Recompute loss as squared translation error in metres plus 0.1 times squared principal rotation angle in radians. A failed estimate on a reference-covered pair has loss **1.0**, even if every candidate fails. Verify the recorded losses, validity flags and failure reasons. An explicitly absent v10 reference retains its schedule row and v10 sentinel on readback. It contributes to coverage counts only. A malformed transform or contradictory receipt aborts the run.

Choose the smallest recomputed loss per pair and repeat, with exact ties resolved in N, M, H, F order. Regret is frozen profile loss minus this minimum. Average repeats within each physical pair before measuring severe harm or computing recording-level gains. A physical pair is severe when mean action loss exceeds mean N loss + **0.001**. Report counts with denominators and give each recording equal weight in overall means. The per-repeat severe predicate used in constrained search applies the same strict inequality before averaging.

## Sequence readback

On the canonical repeat, evaluate every overlapping contiguous window of 3, 5 and 10 scheduled steps, restarting from identity at each window. Multiply the relative transforms in chronological order in the v10 current-to-reference convention. Minimize the same weighted pose loss at the composed endpoint. This measures whether optimizing the pair at the start agrees with optimizing the horizon endpoint. Windows overlap and do not define a single executed policy.

Enumerate all valid action paths at H=3 and H=5. At H=10 extend the retained prefixes by every admissible action, rank by composed endpoint loss against the reference prefix, and retain 64. This search is approximate. Break ties lexicographically in the declared action order, including during beam pruning. Run each search both unconstrained and with every selected step required to have loss ≤ N loss + 0.001. Each search requires valid selected poses. A fully referenced window with no feasible path remains in the loss denominator with a 1.0 penalty, an explicit status and no invented first action. A window crossing a missing reference has no objective. Compare first actions only on feasible, reference-covered windows and report the numerator and denominator. Score fixed N/M/H/F paths, pair-greedy paths and the frozen profiles on the same windows, penalizing a failed path once at 1.0.

## Development promotion rules frozen before aggregate readback

These gates apply to a future reference-free selector evaluated with fold-local training and held-out predictions. Require all gates separately for leave-one-record-out and leave-one-regime-out development evaluation. Phase 1 supplies no eligible selector.

1. Every held-out recording must have nonnegative primary gain against M, defined as (sum of M losses minus sum of selector losses) divided by the sum of M losses floored at 1e-30, on reference-covered physical pairs averaged across the six repeats.
2. On every recording, the selector's estimator failure rate and severe-pair rate must each be at most M's corresponding rate. Severe harm for both methods uses N as the common reference. The tolerance is zero percentage points.
3. The worst recording's primary gain must strictly exceed H's worst recording gain against M. No single recording may supply more than half the sum of positive record gains. An empty positive sum fails.
4. At both H=5 and H=10 the canonical, record-equal mean endpoint loss must strictly improve over M with the window denominators above. Where the severe-constrained oracle improves on M, the selector must retain at least 80% of that record-equal absolute loss reduction at each horizon. At H=10 the benchmark is the frozen beam search result.
5. A missing or failed gate yields No-go for confirmatory execution. Passing development gates permits a subsequent freeze and evaluation on previously unused recordings only. Preserve negative results in either case.
