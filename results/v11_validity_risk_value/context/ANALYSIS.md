# Canonical candidate and context readback

The ten sealed recordings supply 2,381 reference-covered pairs out of 2,390 scheduled pairs. Each covered pair has all 13 candidates. All 1,055 failed candidate rows retain loss 1.0. The recomputation matched 10,516 available v10 method rows using the original ordered input hash, reference, pose, inlier count, failure and seed. The blind matrix also permits H, F and frozen profile checks. Calibration supplies N and the selected mask-LM grid entry.

Online measurements are in `online.csv.gz`. The feature contract enumerates every accepted column. The pair identifier joins the analysis tables. A recording contributes all its earlier physical steps to lagged context, including those with missing evaluation references. The regime atlas derives motion and scene from the recording name and stratifies support using fixed correspondence counts.

## Correction, branch and policy gaps

| Recording | P100 − T100 | TF − T100 | Balanced − oracle4 | Selected − legal minimum | Legal − all-action minimum |
| --- | --- | --- | --- | --- | --- |
| nostructure_texture_far | 9.91773855e-06 | 0.00112170868 | 0.00092624669 | 0.00047087842 | 1.6880013e-05 |
| sitting_halfsphere | 8.67302707e-07 | -2.42677017e-06 | 3.71425672e-05 | 3.38474178e-05 | 1.09874028e-06 |
| sitting_rpy | -4.06833055e-06 | -5.00035098e-05 | 0.00193879065 | 0.000230644711 | 7.43251469e-06 |
| sitting_static | 8.26681519e-07 | 3.42631075e-07 | 1.00986207e-05 | 1.4741111e-05 | 2.53761933e-06 |
| sitting_xyz | 3.96891662e-06 | -3.73014947e-05 | 0.00424484655 | 9.65520111e-05 | 4.3724388e-06 |
| structure_texture_far | 2.09252378e-06 | 7.66576824e-09 | 1.09294126e-05 | 1.44919337e-05 | 1.79793145e-06 |
| walking_halfsphere | 2.39785086e-05 | -3.47246396e-05 | 0.000217084794 | 0.000260037881 | 2.49992724e-05 |
| walking_rpy | 1.8092284e-05 | 0.000142743033 | 0.0045829446 | 0.000265167769 | 9.63932397e-06 |
| walking_static | 1.22573308e-05 | -1.98421114e-05 | 4.51020419e-05 | 8.06402246e-05 | 4.70374391e-06 |
| walking_xyz | -1.5250297e-05 | 0.000317151377 | 0.000150955874 | 0.000712683339 | 1.16499085e-05 |

The model comparison holds the baseline initializer, inlier IDs, LM criteria and alpha fixed. Positive P−T values favor cancellation of the true injected component. Negative values favor the predicted correction under the pose objective. TF−T100 isolates scheduled reselection at full true correction. All signed contrasts include invalidity penalties.

| Fixed alpha | Mean predicted minus true loss, record equal |
| --- | --- |
| 0.25 | -7.15425189136e-07 |
| 0.50 | -9.63383176719e-08 |
| 0.75 | 1.8779655626e-06 |
| 1.00 | 5.26826590217e-06 |

The expanded online menu leaves 8.51115063384e-06 mean pair loss above the minimum obtained by adding the five truth-only candidates. The fold-selected rule leaves 0.000217968481768 above the expanded online minimum. The larger component is **selector regret** on this canonical development repeat. These nested minima telescope and include selector mistakes and failures. They bound headroom within the tested action menus.

## Pair and horizon objectives

| Horizon | Covered windows | Feasible first-step comparisons | First-action disagreements | Mean endpoint gap, record equal |
| --- | --- | --- | --- | --- |
| 3 | 2361 | 2241 | 907 | 0.000435525298 |
| 5 | 2341 | 2187 | 949 | 0.00107962115 |
| 10 | 2291 | 2069 | 938 | 0.00208761701 |

The pair-greedy and sequence oracles share the frozen N/M/H/F menu. The objective gap subtracts the sequence-oracle endpoint loss from the composed pair-greedy endpoint loss. H=3 and H=5 enumerate all feasible paths. H=10 uses a deterministic beam of width 64. Only contiguous fully referenced windows enter the denominator. A window with no feasible path costs 1.0. The detailed files retain both unconstrained and severe-constrained outcomes, every start ID, the expanded pair oracle, and every recording and regime contrast.
