# Held-out fallback and trust-region ablations

**No-go for confirmatory execution.** The held-out results below cover ten development recordings at label seed 11 and sampler seed 101. The fold-selected row evaluates the joint selection procedure. Its training-fold winners were max_safe_partial (10).

| Held-out rule | Severe | Failures | Worst record loss | H=5 | H=10 | Mean pair loss | Mean ms |
| --- | --- | --- | --- | --- | --- | --- | --- |
| N | 0 | 81 | 0.1067956 | 0.07367823 | 0.1118772 | 0.03702305 | 251.551 |
| M | 0 | 81 | 0.1067947 | 0.07367832 | 0.1118776 | 0.03702295 | 252.833 |
| P25 | 5 | 81 | 0.108621 | 0.07326729 | 0.1104175 | 0.03718797 | 254.227 |
| P50 | 12 | 81 | 0.1085936 | 0.07300982 | 0.1094821 | 0.03717343 | 254.228 |
| P75 | 20 | 81 | 0.1085715 | 0.0728856 | 0.109034 | 0.03716532 | 254.231 |
| P100 | 26 | 81 | 0.1085552 | 0.07289751 | 0.1090841 | 0.03716383 | 254.249 |
| H | 39 | 83 | 0.1085403 | 0.07361061 | 0.1099018 | 0.03801299 | 255.862 |
| F | 40 | 81 | 0.1084277 | 0.07255938 | 0.1083399 | 0.03730369 | 250.799 |
| applicable_else_N | 0 | 81 | 0.1067956 | 0.07368799 | 0.1118842 | 0.03702363 | 259.278 |
| applicable_else_M | 0 | 81 | 0.1067947 | 0.07368808 | 0.1118846 | 0.03702354 | 260.558 |
| max_safe_partial | 0 | 81 | 0.1067727 | 0.07315946 | 0.1099167 | 0.03699955 | 273.638 |
| guarded_F | 0 | 81 | 0.1067947 | 0.07368808 | 0.1118846 | 0.03702354 | 260.585 |
| fold_selected | 0 | 81 | 0.1067727 | 0.07315946 | 0.1099167 | 0.03699955 | 273.638 |

Each outer fold ranks threshold profiles and rule families on the other nine recordings. The six ascending criteria are severe count versus N, failure count, worst recording mean loss, the average of the H=5 and H=10 record-equal endpoint losses, record-equal mean pair loss, and record-equal mean runtime. Exact ties follow the declared rule and profile order. Each fixed-rule row uses its own training-selected profile. The fold-selected row applies the overall training winner to the held-out recording. The results table is descriptive across these held-out predictions.

Applicability rules probe P100 and otherwise return N or M. The maximum-safe-alpha rule tests P25 through P100 and uses the largest passing alpha, with M as fallback. Guarded F admits a full RANSAC run only after P100 passes and otherwise chooses M. The checks use finite support, threshold crossings, residual-mask stability, correction magnitude, baseline conditioning, baseline motion and fixed-candidate displacement. The three threshold vectors, training identities and selected profiles are in `folds.json`. Every training score and held-out pair decision is exported for readback.

Runtime sums measured frontend, schedule, correction, solver and required feature stages once per pair. A rejected probe still incurs its preparation, solve and context cost. Full and fallback solves are charged when reached. Offline vectorized rule comparisons and dispatch are excluded. These measurements depend on the host and the concurrent workload.

| Canonical promotion check | Passed |
| --- | --- |
| nonnegative_each | True |
| failures_each | True |
| severe_each | True |
| worst_gain_exceeds_H | True |
| gain_concentration | False |
| h5_strict_improvement | True |
| h5_retention | False |
| h10_strict_improvement | True |
| h10_retention | False |

| Horizon | M endpoint loss | Selected | Constrained oracle | Improvement retained |
| --- | --- | --- | --- | --- |
| 5 | 0.0736783181 | 0.0731594596 | 0.0715568966 | 24.4581% |
| 10 | 0.111877589 | 0.109916699 | 0.106277708 | 35.0166% |

Promotion also requires the full repeat schedule and leave-one-regime-out evidence. Phase 2 covers the canonical repeat and leave-one-record-out threshold selection. All ten recordings remain development-only.
