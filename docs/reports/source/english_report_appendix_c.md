# Appendix C Detailed numerical summaries

## C.1 All sparse methods in the frozen blind evaluation

Tables C.1 and C.2 reproduce all 17 sparse methods from the original summary. Data comprise six blind recordings and six label/sampler combinations. Rates are recording-equal percentages; they are not raw-row proportions. Repeated losses are averaged within physical pairs before the recorded harm classifications. Stored method identifiers are retained here for reproducibility. [E19][E46][E48]

Table C.1. Full sparse-method pair results.

| Stored method | Mean loss | Gain, % | Worst gain, % | Harm, % | Severe, % | Failure, % |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| ap3p_default | 0.079562 | -112.865976 | -387.777760 | 48.426860 | 6.575015 | 2.378022 |
| ap3p_frozen | 0.080395 | -103.428487 | -386.595733 | 49.197168 | 7.135532 | 2.378022 |
| dual_balanced | 0.048147 | 1.138505 | -6.175049 | 28.340834 | 2.098203 | 4.335291 |
| dual_conservative | 0.048149 | 1.012726 | -6.177578 | 28.268462 | 2.238259 | 4.335291 |
| dual_gain | 0.048161 | 1.096083 | -6.150126 | 30.228367 | 2.028761 | 4.335291 |
| epnp_default | 0.059641 | -115.986594 | -772.439500 | 45.209967 | 5.736144 | 3.077716 |
| epnp_frozen | 0.071554 | -35.338820 | -98.778453 | 58.018354 | 6.995476 | 3.287800 |
| extra_ransac | 0.045805 | 0.280417 | -11.931280 | 39.680391 | 2.238845 | 4.090779 |
| full | 0.047196 | 1.622815 | -5.210601 | 30.718857 | 2.588692 | 4.230688 |
| half | 0.048147 | 0.369912 | -6.175304 | 26.240287 | 2.098203 | 4.335291 |
| iterative_default | 0.077409 | -122.266399 | -556.755265 | 44.930441 | 5.386297 | 3.077716 |
| iterative_frozen | 0.041747 | 10.045426 | -11.073510 | 50.949920 | 5.177092 | 3.217772 |
| mask_lm_default | 0.046588 | 0.000390 | -0.000000 | 0.769722 | 0.000000 | 4.195674 |
| mask_lm_frozen | 0.046588 | 0.000410 | -0.000000 | 0.769722 | 0.000000 | 4.195674 |
| no_correction | 0.046588 | 0.000000 | 0.000000 | 0.000000 | 0.000000 | 4.195674 |
| p3p_default | 0.078443 | -104.038337 | -388.050444 | 48.287097 | 6.365224 | 2.447757 |
| p3p_frozen | 0.083523 | -121.780911 | -492.679285 | 48.987377 | 7.135532 | 2.447757 |

The mask-LM primary comparator's tiny negative worst-gain value is a floating-point-scale difference, not evidence of a practically measurable loss. Table C.1 preserves its sign at display precision.

Table C.2. Full sparse-method segment and runtime results. These segment errors restart after failure or missing reference.

| Stored method | Translation RMSE, m | Rotation RMSE, deg | Translation reduction, % | Rotation reduction, % | Time, s/pair |
| --- | ---: | ---: | ---: | ---: | ---: |
| ap3p_default | 1.478307 | 36.890387 | -155.706383 | -38.013324 | 0.159568 |
| ap3p_frozen | 1.295694 | 40.250487 | -97.193149 | -58.235762 | 0.159630 |
| dual_balanced | 0.328492 | 10.401805 | 42.493119 | 53.835370 | 0.200646 |
| dual_conservative | 0.309222 | 10.943691 | 43.082454 | 51.585416 | 0.200700 |
| dual_gain | 0.283146 | 7.316619 | 48.011616 | 65.027484 | 0.200642 |
| epnp_default | 1.115270 | 37.052988 | -51.467740 | -42.155300 | 0.159661 |
| epnp_frozen | 1.275994 | 37.637980 | -130.722767 | -48.729421 | 0.162996 |
| extra_ransac | 0.821434 | 29.137619 | -1.826119 | -0.225770 | 0.208968 |
| full | 0.262335 | 5.903260 | 51.703324 | 71.349633 | 0.176423 |
| half | 0.519114 | 17.214611 | 29.067885 | 37.028679 | 0.180100 |
| iterative_default | 1.384639 | 42.566103 | -205.800779 | -68.018978 | 0.159774 |
| iterative_frozen | 0.937620 | 31.361470 | -41.046187 | -11.306006 | 0.160455 |
| mask_lm_default | 0.818401 | 29.086115 | -0.000589 | 0.001057 | 0.178097 |
| mask_lm_frozen | 0.818403 | 29.086102 | -0.001115 | 0.001121 | 0.178113 |
| no_correction | 0.818399 | 29.086308 | 0.000000 | 0.000000 | 0.176747 |
| p3p_default | 1.302138 | 35.726321 | -105.934746 | -30.860878 | 0.159561 |
| p3p_frozen | 1.298258 | 40.523161 | -98.005899 | -57.855569 | 0.159660 |

## C.2 Every recording in the current selector evaluation

The following table uses the canonical label/sampler combination only. Gain is relative to the same recording's M loss. Both validation designs use the same ten development recordings under different holdout assignments. [E27]

Table C.3. Recording-level current results.

| Recording suffix | M mean loss | LORO gain, % | LORGO gain, % | LORO severe | LORGO severe | Failures each |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| nostructure_texture_far | 0.01413806 | 1.405660 | 1.127338 | 5 | 7 | 2 |
| sitting_halfsphere | 0.04226889 | -0.010746 | -0.016947 | 0 | 0 | 10 |
| sitting_rpy | 0.10679467 | 0.039976 | 0.036982 | 0 | 0 | 24 |
| sitting_static | 0.00006024 | 5.499273 | 6.252739 | 0 | 0 | 0 |
| sitting_xyz | 0.01289130 | 0.251038 | 0.149402 | 0 | 0 | 3 |
| structure_texture_far | 0.00009725 | 15.584319 | 15.953927 | 0 | 0 | 0 |
| walking_halfsphere | 0.02053028 | 0.205858 | 0.076159 | 3 | 3 | 4 |
| walking_rpy | 0.09953119 | 0.029856 | 0.057487 | 6 | 6 | 21 |
| walking_static | 0.00030515 | 15.986563 | 19.116240 | 0 | 0 | 0 |
| walking_xyz | 0.07361246 | 0.067487 | 0.114925 | 1 | 1 | 17 |

The reporting package retains machine-readable extracts of the original summaries, together with figure-generation code. These are result readbacks, not newly fitted or independently rerun models. Full candidate, prediction, policy, and window records remain in E23–E28. The combined report does not treat their many rows as additional independent recordings.
