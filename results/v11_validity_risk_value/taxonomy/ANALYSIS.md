# Catastrophic-tail taxonomy

Loss exceeds N loss + 0.001 on 235 of 30,953 candidate rows (0.76%). Explicit proxies assign 218 of these rows (92.77%). Multiple actions may flag the same physical pair. An invalid action can fall outside the tail when N also fails.

| Category | Severe rows | Share | Representative row |
| --- | --- | --- | --- |
| estimator_invalidity | 2 | 0.85% | rgbd_dataset_freiburg3_sitting_xyz/98/11/101/H |
| low_support | 151 | 64.26% | rgbd_dataset_freiburg3_sitting_rpy/19/11/101/TF |
| branch_swap | 16 | 6.81% | rgbd_dataset_freiburg3_nostructure_texture_far/231/11/101/F |
| inlier_topology_collapse | 0 | 0.00% | — |
| excessive_correction | 29 | 12.34% | rgbd_dataset_freiburg3_nostructure_texture_far/197/11/101/F |
| degeneracy_proxy | 20 | 8.51% | rgbd_dataset_freiburg3_nostructure_texture_far/197/11/101/H |
| unclassified | 17 | 7.23% | rgbd_dataset_freiburg3_sitting_rpy/108/11/101/H |

The first matching predicate in the table order determines the category. Invalidity means an absent estimate. Low support means fewer than 40 correspondences or 16 inliers. Branch swap requires F or TF to change the scheduled winning hypothesis and move over 0.02 m or 0.015 rad from N. Topology collapse requires solver-mask or post-fit residual-consensus Jaccard with N below 0.5. Excessive correction requires the 95th percentile pixel shift above 4 and a 3-pixel crossing fraction above 0.25. The degeneracy proxy requires baseline Jacobian condition above 200, fewer than three occupied inlier quadrants or inlier bounding-box coverage below 8%. Remaining severe rows stay unclassified. Representatives maximize observed loss increase with row ID as a deterministic tiebreak. These geometry proxies describe co-occurrence and cannot establish a cause.

| Action | Severe rows | Eligible rows |
| --- | --- | --- |
| F | 40 | 2381 |
| H | 39 | 2381 |
| M | 0 | 2381 |
| N | 0 | 2381 |
| P100 | 26 | 2381 |
| P25 | 5 | 2381 |
| P50 | 12 | 2381 |
| P75 | 20 | 2381 |
| T100 | 21 | 2381 |
| T25 | 6 | 2381 |
| T50 | 10 | 2381 |
| T75 | 17 | 2381 |
| TF | 39 | 2381 |

| Recording | Severe rows | Eligible rows |
| --- | --- | --- |
| nostructure_texture_far | 75 | 3094 |
| sitting_halfsphere | 0 | 3094 |
| sitting_rpy | 46 | 3094 |
| sitting_static | 0 | 3094 |
| sitting_xyz | 1 | 3094 |
| structure_texture_far | 0 | 3094 |
| walking_halfsphere | 35 | 3094 |
| walking_rpy | 47 | 3107 |
| walking_static | 0 | 3081 |
| walking_xyz | 31 | 3107 |
