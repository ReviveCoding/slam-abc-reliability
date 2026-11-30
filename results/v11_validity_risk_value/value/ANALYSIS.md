# Value of one action followed by M

Metrics use eligible actions plus fallback M on covered windows. Component contrasts need two valid paths. Combined loss keeps the 1.0 failure penalty. Rank correlation pools action-window predictions. Top accuracy credits ties at the highest observed eligible value. Model selection for each window precedes label readback.

| Validation | H | Head | MAE | Rank ρ | Top accuracy | Dispatched loss | Gain over motion | Gain over Full-use |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| LORGO | 5 | ridge | 0.000212852 | 0.564 | 44.34% | 0.07345642 | -5.96e-05 | -5.09e-05 |
| LORGO | 5 | hgb | 0.00022564 | 0.538 | 44.81% | 0.07345064 | -5.38e-05 | -4.51e-05 |
| LORGO | 5 | motion_bin | 0.000210046 | 0.549 | 51.26% | 0.07339681 | 0 | 8.69e-06 |
| LORGO | 5 | full_rate | 0.000218021 | 0.532 | 51.35% | 0.07340551 | -8.69e-06 | 0 |
| LORGO | 10 | ridge | 0.000329711 | 0.588 | 46.79% | 0.1114668 | -7.62e-05 | -9.17e-05 |
| LORGO | 10 | hgb | 0.000369449 | 0.532 | 44.13% | 0.1114242 | -3.36e-05 | -4.91e-05 |
| LORGO | 10 | motion_bin | 0.000335475 | 0.566 | 50.15% | 0.1113906 | 0 | -1.55e-05 |
| LORGO | 10 | full_rate | 0.000353416 | 0.555 | 51.68% | 0.1113751 | 1.55e-05 | 0 |
| LORO | 5 | ridge | 0.00021488 | 0.554 | 44.47% | 0.07344421 | -5.25e-05 | -4.73e-05 |
| LORO | 5 | hgb | 0.000212889 | 0.566 | 48.40% | 0.07345348 | -6.18e-05 | -5.66e-05 |
| LORO | 5 | motion_bin | 0.000218585 | 0.549 | 50.62% | 0.0733917 | 0 | 5.19e-06 |
| LORO | 5 | full_rate | 0.000220858 | 0.534 | 50.66% | 0.07339689 | -5.19e-06 | 0 |
| LORO | 10 | ridge | 0.00032804 | 0.6 | 46.97% | 0.1114468 | -3.89e-05 | -7.09e-05 |
| LORO | 10 | hgb | 0.000355719 | 0.56 | 47.97% | 0.1114081 | -1.82e-07 | -3.22e-05 |
| LORO | 10 | motion_bin | 0.0003485 | 0.567 | 48.84% | 0.111408 | 0 | -3.2e-05 |
| LORO | 10 | full_rate | 0.000356071 | 0.56 | 49.76% | 0.111376 | 3.2e-05 | 0 |

Largest combined ridge MAE within each grouping

| Validation | H | Stratum | Group | MAE |
| --- | --- | --- | --- | --- |
| LORGO | 3 | motion | halfsphere | 0.0001978 |
| LORGO | 5 | motion | mixed | 0.00027083 |
| LORGO | 10 | motion | rpy | 0.00043077 |
| LORGO | 3 | sequence | rgbd_dataset_freiburg3_nostructure_texture_far | 0.00026834 |
| LORGO | 5 | sequence | rgbd_dataset_freiburg3_nostructure_texture_far | 0.00041832 |
| LORGO | 10 | sequence | rgbd_dataset_freiburg3_walking_rpy | 0.00060639 |
| LORO | 3 | motion | halfsphere | 0.00018858 |
| LORO | 5 | motion | mixed | 0.0002728 |
| LORO | 10 | motion | mixed | 0.00042127 |
| LORO | 3 | sequence | rgbd_dataset_freiburg3_nostructure_texture_far | 0.00027706 |
| LORO | 5 | sequence | rgbd_dataset_freiburg3_nostructure_texture_far | 0.0004257 |
| LORO | 10 | sequence | rgbd_dataset_freiburg3_walking_rpy | 0.00058156 |

Each prediction keeps its action, target, eligibility and endpoint. Baselines use current motion or the previous eight frozen Balanced decisions. The realized rolling policy is scored independently in the selector bundle.
