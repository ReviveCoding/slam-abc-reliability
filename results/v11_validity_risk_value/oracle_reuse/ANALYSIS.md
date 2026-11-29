# V11 Phase 1: Frozen-candidate oracle decomposition

This is development-only offline oracle evidence. It is neither deployable nor confirmatory. All six v10 blind recordings are reused only as v11 development diagnostics and are ineligible for future v11 confirmation.

## Evidence integrity

- Frozen source: `results/v10_baselines/sparse_blind/pair_rows.csv`
- Source SHA-256: `d80ec5c100dd6a4f36c89a4b661c1742d9bfb66730d3e5d209ab32e0f0485ef5`
- Verified method rows: 51,624
- Scheduled pair repeats: 8,604
- Reference-covered pair repeats: 8,574
- Scored physical pairs: 1,429
- Missing-reference rows remain in coverage denominators and are not scored.
- Failed estimates retain loss 1.0.

## Pair oracle over N/M/H/F

The preregistered recording-level aggregation gives:

| Method | Record-equal gain vs N | Worst-record gain | Mean regret to pair oracle | Severe physical pairs | Failed estimates |
| --- | ---: | ---: | ---: | ---: | ---: |
| Balanced | 1.139% | -6.175% | 0.001794 | 30 | 372 |
| Gain | 1.096% | -6.150% | 0.001808 | 29 | 372 |
| H | 0.370% | -6.175% | 0.001794 | 30 | 372 |
| F | 1.623% | -5.211% | 0.000843 | 37 | 363 |
| M | 0.0004% | approximately 0% | 0.000235 | 0 | 360 |
| N | 0% | 0% | 0.000235 | 0 | 360 |
| Pair oracle | 5.949% | +0.116% | 0 | 0 | 360 |

The pair oracle is positive on every recording, but the margin is small on several recordings. It does not prove that an online selector can recover this ceiling.

Oracle action counts across the 8,574 reference-covered repeats:

| Action | Count | Rate |
| --- | ---: | ---: |
| N | 1,081 | 12.61% |
| M | 924 | 10.78% |
| H | 2,268 | 26.45% |
| F | 4,301 | 50.16% |

N or M abstention is optimal for 23.39% of covered repeats. Therefore Half cannot remain the universal fallback, and an H/F-only rule cannot attain the frozen-candidate ceiling.

A preliminary helper that averaged per-repeat normalized ratios produced 28.49%. That statistic overweights pairs with very small baseline loss and is not the preregistered recording-level gain. The table above is the controlling result.

## Sequence endpoint oracle

The endpoint objective composes current-to-reference relative poses over overlapping windows. H=3 and H=5 use exact enumeration; H=10 uses deterministic beam width 64. Missing-reference windows are retained as unscored coverage, and fully referenced windows without a valid path retain a 1.0 penalty.

Relative to M:

| Horizon | Balanced | F | Pair-greedy | Unconstrained oracle | No-severe-step oracle | Safe feasible coverage | Pair-vs-trajectory first-action disagreement |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 3 | -0.99% | +0.09% | +1.01% | +1.95% | +1.57% | 93.72% | 44.01% unconstrained, 43.47% safe |
| 5 | +0.20% | +1.32% | +1.51% | +3.28% | +2.49% | 91.81% | 47.28% unconstrained, 46.54% safe |
| 10 | +1.48% | +2.66% | +2.55% | +4.69% | +4.09% | 87.85% | 48.87% unconstrained, 48.90% safe |

The safe-oracle reduction is computed over all scored windows with no-feasible windows penalized; safe feasible coverage falls with horizon because every selected step must remain within the pairwise severe-harm bound.

## Phase-1 conclusions

1. The existing candidate set has meaningful selection headroom: pair oracle gain is 5.95%, compared with 1.14% for Balanced.
2. Candidate validity is state-dependent. N/M are optimal in 23.39% of covered repeats, H in 26.45%, and F in 50.16%.
3. Immediate pair choice and horizon-endpoint choice are different targets. First-action disagreement rises from about 44% at H=3 to about 49% at H=10.
4. Pair-greedy selection improves on frozen profiles but leaves roughly half of the H=10 oracle improvement unused.
5. A no-severe-step path exists for most, but not all, windows. Risk filtering is necessary and cannot be treated as a cosmetic post-processing step.
6. These results prioritize separate applicability/risk and horizon-value models, followed by an N/M/H/F constrained selector.
