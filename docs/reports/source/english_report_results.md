# 8. Experimental Results

SLAM-ABC establishes that correcting an observation, improving an individual pose, and improving a sequence of poses are different objectives. Controlled experiments demonstrated useful corrections, but stronger comparisons and evaluation on new recordings exposed limitations in reliability and transfer. The current constrained selector reduces mean development loss while introducing severe degradations that its baseline avoids. Its advancement decision is therefore No-go. The evidence below follows this progression and separates measured effects from explanations that require further experiments. [E08–E19][E27][E29]

## 8.1 Controlled experiments and initial image-based evidence

The initial A experiments examined whether uncertain error estimates could justify corrective actions. In controlled conditions, robust full correction reduced loss by 17.776%, whereas an unpenalized learned correction achieved 62.583%. In an adverse condition, a naive correction increased loss by approximately 81.81%, while the robust rule abstained. On the initial desk recording, the robust rule abstained throughout. These results establish a tradeoff between potential improvement and conservatism; they do not establish useful conditional safety on real images. These A figures were checked against the historical report, rather than independently regenerated in this review. [E08]

The initial B experiments evaluated accuracy-qualified time. In the simulator, the direct policy gained 1.665 s over the native policy, with a reported 95% route-bootstrap interval of [1.306, 2.056] s. Its advantage over the stronger delay-aware heuristic was only 0.133 s, with interval [−0.182, 0.476] s. On the real desk sequence, the original summaries record 4.39999 s of qualified time for the direct policy, 4.19987 s for the risk heuristic, and 0.69996 s for the native policy, within a 19.80438 s recording. The direct policy inserted 40 additional keyframes, compared with 36 for the heuristic. This was one recorded route with immediate activation, not a measurement of an asynchronous production queue. The bootstrap conditioned on a fitted policy and does not include training variability. [E08][E09]

The initial C experiment directly illustrates the mismatch between correction accuracy and geometric accuracy. Each method contributed 990 rows, consisting of 198 reference-covered transitions and five label seeds on the desk recording. There were no pose-estimation failures in this comparison. Pixel mean squared error evaluates the injected bias component; translation and rotation RMSE evaluate estimated relative poses against the reference. The values in Table 8.1 were recalculated from the original CSV rows. [E09]

Table 8.1. Initial C results under injected bias. Lower values are better. [E08][E09]

| Method | Pixel MSE, px² | Translation RMSE, m | Rotation RMSE, deg |
| --- | ---: | ---: | ---: |
| No correction | 7.69437764 | 0.01660215 | 0.96500713 |
| Contrast GLS | 0.14682630 | 0.01641805 | 0.87137097 |
| Robust linear | 0.00991437 | 0.01651512 | 0.87417430 |
| Direct noisy-label correction | 2.27505877 | 0.02154446 | 1.07621490 |

Relative to Contrast GLS, Robust linear reduced pixel MSE by 0.13691192 px², or 93.24755%, while increasing translation RMSE by 0.00009707 m, approximately 0.09707 mm. Direct noisy-label correction reduced pixel MSE by 70.4322% relative to no correction, but increased translation RMSE by 29.7691%. Without injected bias, Robust linear also had higher translation RMSE: 0.01645687 m versus 0.01615619 m. These observations motivated explicit zero-intercept behavior and evaluation after geometric estimation. They do not identify the source of natural image errors. [E09]

Subsequent failures refined the research questions. An A evaluation improved mean loss by 4.0425% on teddy while harming seven of 27 selected actions; only two selected cases satisfied the reported set-coverage check. B's checkpoint improvement of 0.450 s later shrank to 0.033 s in whole-route evaluation, including −0.401 s on teddy. A sampler audit also found unchanged poses and inliers across 96,740 groups despite changing the requested global random seed, prompting explicit subset schedules. These historical results are supported by the contemporary reports; their entire underlying execution history was not independently reconstructed here. [E10][E11][E14]

## 8.2 Stability, accumulated error, and computation on development recordings

The subsequent comparison used six already observed recordings. The corrected trajectory evaluation contained 1,408 scheduled physical pairs, of which 1,356 had reference coverage. Six methods and six random-seed combinations produced 50,688 rows. Repeats were averaged within each physical pair before classifying harm and severe degradation. These rows therefore represent repeated observations of a small recording set, not independent environments. [E15][E45]

Table 8.2. Development comparison under the corrected trajectory evaluation, v7. Gain is the mean of recording-specific relative pair-loss reductions against N. Trajectory reductions are equal-weight averages of recording-specific relative RMSE reductions, computed after averaging RMSE over repeats within each recording. [E15][E45]

| Method | Mean relative pair gain, % | Harm, % | Severe, % | Translation RMSE reduction, % | Rotation RMSE reduction, % |
| --- | ---: | ---: | ---: | ---: | ---: |
| H, hysteresis half correction | 18.19206 | 18.64033 | 0 | 38.03910 | 45.00166 |
| F, full correction | 19.12861 | 26.81203 | 0.49703 | 73.39743 | 78.92343 |
| Balanced | 22.71999 | 20.96118 | 0 | 55.76124 | 63.37150 |
| Gain-oriented | 23.54316 | 23.36654 | 0 | 68.80713 | 75.47256 |

The temporal profiles improved the retrospective average, with Gain-oriented accepting more ordinary harm in exchange for larger gains and lower trajectory error. Zero severe events in this aggregation does not mean every individual repeat was harmless: a subsequent run-level comparison reported a mean severe rate of 0.013947%. The two summaries classify events at different aggregation stages. Segment drift RMSE also does not establish complete SLAM trajectory accuracy. [E15][E45][E07]

In a later retrospective leave-one-recording-out evaluation on six recordings, the hurdle intervention policy increased accuracy-qualified time by an average of 0.48316 s relative to the fixed risk heuristic. Four recordings improved and two were unchanged, with five additional interventions and no additional failure seconds. Each recording allowed at most one learned intervention; the two Freiburg2 recordings used their first 120 frames. Qualified time required valid reference-covered estimates within 0.05 m translation error and 5 degrees rotation error. Keyframes became active immediately, so this result measures recorded-route utility rather than asynchronous deployment latency. [E15][E34][E45]

Reducing computation proved difficult. The later computation gate preserved 99.82516% of pair gain and 99.17333% and 99.18277% of translation and rotation improvements, but reduced full-correction computations by only 24.79587%, below the 50% requirement. Important-action recall was 91.70752% and regret capture 91.48724%, both below their 95% requirements. Thus, preserving most measured accuracy did not satisfy the recorded efficiency criteria. These were further development results on the same recordings, not fresh confirmation. [E06][E45]

## 8.3 Frozen evaluation on previously unused recordings

The frozen baseline evaluation separated four calibration recordings from six blind recordings. Its sparse comparison included 17 methods, three label seeds, and two sampler seeds: 146,268 scheduled method-repeat rows from 1,434 physical pairs, of which 1,429 were reference-covered. Calibration selected the primary mask-LM comparator from 82 configurations using a prespecified reliability-first ordering. The subsequently best mean-gain method was not substituted as the primary comparator. [E19][E46][E48]

Table 8.3. Selected sparse methods in the frozen blind evaluation, v10. Percentages are recording-equal averages; gain is relative to N. Time is the recorded standalone end-to-end interval per pair. [E46][E48]

| Method | Mean relative gain, % | Worst recording gain, % | Severe, % | Failure, % | Time, s/pair |
| --- | ---: | ---: | ---: | ---: | ---: |
| N | 0 | 0 | 0 | 4.19567 | 0.176747 |
| H | 0.36991 | −6.17530 | 2.09820 | 4.33529 | 0.180100 |
| F | 1.62281 | −5.21060 | 2.58869 | 4.23069 | 0.176423 |
| Balanced | 1.13851 | −6.17505 | 2.09820 | 4.33529 | 0.200646 |
| Gain-oriented | 1.09608 | −6.15013 | 2.02876 | 4.33529 | 0.200642 |
| Additional RANSAC | 0.28042 | −11.93128 | 2.23885 | 4.09078 | 0.208968 |
| Frozen mask-LM, primary | 0.0004095 | Numerically zero | 0 | 4.19567 | 0.178113 |
| Frozen Iterative PnP | 10.04543 | −11.07351 | 5.17709 | 3.21777 | 0.160455 |

The developmental improvement did not transfer uniformly. Balanced improved two recordings and worsened four. Its median gain was −0.81235%; removing the best recording, structure_texture_far at +19.71688%, changed its mean relative gain to −2.57717%. Its recording-equal mean loss increased from N's 0.04658827 to 0.04814651, an absolute increase of 0.00155824 or 3.34470%. Positive mean relative gain and increased mean loss are compatible because averaging ratios differs from taking the ratio of averages. [E46]

Against the same frozen primary mask-LM comparator, Balanced reduced recording-equal mean segment translation RMSE from 0.818403 m to 0.328492 m, a 59.86180% reduction, and rotation RMSE from 29.086102 degrees to 10.401805 degrees, a 64.23789% reduction. These percentages are ratios of recording-equal mean RMSE values, distinct from the mean recording-specific relative reductions in Table C.2. Segment RMSE restarts after failure or missing reference and does not measure full SLAM trajectory accuracy. These improvements coexist with the pair-loss and reliability outcomes above and do not establish overall superiority. [E46][E48]

Balanced exceeded the primary comparator's mean relative gain by 1.13810 percentage points, below the required two percentage points. The stored 95% bootstrap interval was [−4.11453, +8.86712] percentage points, with exact permutation p=0.96875. Against H, the gain difference was +0.76859 percentage points, interval [−0.00083, +2.30275], p=0.375. Translation and rotation RMSE improvements over H were 0.190622 m and 6.812806 deg; their intervals were [0.005198, 0.386283] m and [1.101389, 14.180931] deg. Both unadjusted p-values were 0.03125, but both became 1.0 under the recorded secondary Holm correction. [E46]

These statistics use 50,000 recording-level bootstrap samples and all 64 sign flips across six paired recordings. They describe uncertainty under recording exchangeability and, for the sign-flip test, the corresponding null symmetry assumption. The secondary correction covered 34 comparisons, excluding the primary comparison. Small recording count and conditioning on the frozen fitted configurations limit inference; favorable unadjusted secondary results do not establish corrected statistical significance. [E19][E46]

Table 8.4. Comparison across input families in the same frozen evaluation. [E47][E48]

| Metric | Balanced | Frozen Open3D hybrid |
| --- | ---: | ---: |
| Recording-equal pair loss | 0.04814651 | 0.00616618 |
| Worst recording pair loss | 0.10867975 | 0.02171177 |
| Segment translation RMSE, m | 0.328492 | 0.808609 |
| Segment rotation RMSE, deg | 10.4018 | 19.7060 |
| Time, s/pair | 0.200646 | 1.384854 |
| Recording-equal failure rate, % | 4.33529 | 0 |

Open3D used the original RGB-D inputs; the sparse methods operated on correspondences with post-matching injected bias. This is a comparison across input families, not an ablation on identical observations. Open3D had lower pair loss and no failures, while Balanced had lower reported segment RMSE and shorter runtime. Segments restart after failure or missing reference, which further limits a direct interpretation of segment RMSE. The recorded competitiveness decision was negative; neither method dominates every reported metric. [E47][E48]

## 8.4 Risk, value, and constrained action selection

The latest evaluation reuses all ten recordings for development. It uses one canonical label/sampler combination, 11/101, rather than the six combinations in the frozen evaluation. There are 2,390 scheduled transitions, 2,381 with reference coverage. Leave-one-recording-out evaluation, LORO, and leave-one-motion-group-out evaluation, LORGO, are alternative partitions of these same data. They are not two independent external validations. [E16][E17][E23][E27]

For valid estimates, pair and endpoint loss combine squared translation error in metres with 0.1 times squared rotation error in radians. A covered estimation failure receives loss 1.0; a missing reference is unscored. Valid loss is not clipped at 1.0. Severe degradation means loss greater than N's loss plus 0.001. These composite losses are not translation RMSE, rotation RMSE, or complete SLAM trajectory error. [E36][E37]

Table 8.5. Current constrained selection against M, the fixed-mask refinement baseline without correction. Losses are recording-equal; severe and failure entries are transition counts. [E27][E29]

| Metric | M | LORO selector | LORGO selector |
| --- | ---: | ---: | ---: |
| Mean pair loss | 0.03702295 | 0.03697713 | 0.03697835 |
| Absolute mean-loss reduction | 0 | 0.0000458155 | 0.0000446041 |
| Relative reduction of mean loss, % | 0 | 0.12375 | 0.12048 |
| Mean recording-specific relative gain, % | 0 | 3.90593 | 4.28682 |
| Worst recording gain, % | 0 | −0.01075 | −0.01695 |
| Severe transitions | 0 | 15 | 17 |
| Estimation failures | 81 | 81 | 81 |
| H5 endpoint loss | 0.07367832 | 0.07302993 | 0.07301816 |
| H10 endpoint loss | 0.11187759 | 0.10991012 | 0.10977642 |
| H5 relative loss reduction, % | 0 | 0.88002 | 0.89599 |
| H10 relative loss reduction, % | 0 | 1.75859 | 1.87810 |
| Geometry subtotal, s/pair | 0.252833 | 0.259739 | 0.258351 |

The approximately 0.12% reduction in mean pair loss must remain distinct from the approximately 4% average of recording-specific relative gains. Both selectors worsened sitting_halfsphere and introduced severe degradation despite preserving the baseline's failure count. On the identical current inputs, Balanced had pair loss 0.03801115, 39 severe transitions, and 83 failures, but its H10 loss, 0.10976236, was lower than either learned selector's. A maximum-admissible partial-correction rule achieved pair loss 0.03699955 with zero severe transitions and 81 failures. Learning therefore improved some average losses while sacrificing a reliability property achieved by a simpler rule. [E27]

The eight-action reference-based pair oracle achieved loss 0.03678158 and mean relative gain 13.68426%, with zero severe transitions and 81 failures. It uses unavailable reference information and is not an executable online policy. It measures remaining opportunity within the candidate set, rather than a demonstrated attainable improvement. [E23][E24][E27]

Table 8.6. Risk evaluation. Each design and model has 19,048 scored action opportunities, including 142 severe positives. Unsafe means severe or invalid; its denominator is admitted action opportunities, not selected transitions. [E25]

| Design | Model | Severe Brier | Severe ECE | Severe rejection recall, % | Unsafe / admitted, % |
| --- | --- | ---: | ---: | ---: | ---: |
| LORO | Logistic, primary | 0.006411 | 0.002291 | 61.26761 | 55 / 17,747 = 0.30991 |
| LORO | Histogram boosting | 0.006854 | 0.002628 | 70.42254 | 42 / 17,598 = 0.23866 |
| LORO | Threshold score | 0.007897 | 0.004874 | 66.90141 | 47 / 17,560 = 0.26765 |
| LORGO | Logistic, primary | 0.006415 | 0.001774 | 61.97183 | 54 / 17,423 = 0.30994 |
| LORGO | Histogram boosting | 0.006913 | 0.003113 | 71.83099 | 40 / 17,486 = 0.22875 |
| LORGO | Threshold score | 0.007769 | 0.005241 | 74.64789 | 36 / 17,339 = 0.20762 |

Small probability errors coexist with incomplete rejection of rare severe events. Logistic calibration had lower overall Brier error but rejected fewer severe opportunities than the alternatives. Its 55 and 54 unsafe admissions are different quantities from the final selectors' 15 and 17 severe transitions. The primary model was prespecified; replacing it based on this table would require a new controlled comparison. [E17][E25]

The value target evaluates one candidate action followed by M, rather than a policy that chooses again at every subsequent step. Table 8.7 pools eligible windows, whereas Table 8.5 averages recording-specific rolling-policy losses. Their numerical values must not be treated as interchangeable estimates of the same objective. [E26][E37]

Table 8.7. Realized endpoint loss after choosing by each value estimator. Each row uses 2,341 H5 windows or 2,291 H10 windows; lower is better. [E26]

| Design and horizon | Ridge | Histogram boosting | Motion-bin comparator | Historical Full-use comparator |
| --- | ---: | ---: | ---: | ---: |
| LORO H5 | 0.07344421 | 0.07345348 | 0.07339170 | 0.07339689 |
| LORO H10 | 0.11144683 | 0.11140814 | 0.11140796 | 0.11137596 |
| LORGO H5 | 0.07345642 | 0.07345064 | 0.07339681 | 0.07340551 |
| LORGO H10 | 0.11146677 | 0.11142422 | 0.11139060 | 0.11137510 |

The regressors did not consistently outperform the simple comparators. At 2,160 informative LORO H5 starts, best-action accuracy was 39.81% for ridge, 44.07% for boosting, 46.48% for the motion bins, and 46.53% for historical Full-use bins. Informative starts require at least two eligible scored choices with differing realized values; ties for best count as correct. This evaluation is more discriminating than accuracy inflated by starts where every action has the same target. [E26][E28]

## 8.5 Traceable cases: admission failure and horizon-dependent benefit

In walking_halfsphere, pair 157, both selectors chose P100. The input had 23 correspondences, median depth 2.541 m, median flow 17.663739 px, and 20 baseline inliers. P100 preserved the baseline mask and hypothesis, yet increased loss from 0.13092685 to 0.13325268, exceeding the severe threshold by producing a 0.00232584 increase. Translation error rose from 0.35844911 to 0.36170597 m, while rotation error decreased slightly from 0.15623971 to 0.15561089 rad. This was a valid but worse pose, not an estimation failure. [E23][E27][E28]

The LORO calibration records were structure_texture_far and sitting_xyz, with 476 reference-covered transitions. Their severe labels were all zero for N, M, the partial corrections, and F; H had one event. For single-class calibration, the implemented smoothing rule produced the constant probability 0.5/477 = 0.001048218. The partial corrections' severe and invalid upper estimates, approximately 0.00565179 and 0.00568743, passed the 0.02 budget, although P50, P75, and P100 were severe at the held-out transition. This traces the low probability to an executed calibration mechanism; it does not prove that changing the mechanism would improve the complete policy. [E23][E25][E37]

P100's predicted mean lower value across H5/H10 was 0.002000887, but both realized first-action values were zero. Baseline action M failed at subsequent pair 160. That failure lay within both reference-covered windows, making both the all-M and candidate-first endpoint losses 1.0. The positive predicted benefit was therefore incorrect for these windows. [E23][E26][E28]

In nostructure_texture_far, pair 227, both selectors chose H from an input with 47 correspondences, median depth 2.744 m, and median flow 7.033173 px. H reduced immediate loss from 0.01854106 to 0.00876734, an absolute reduction of 0.00977372 or 52.71393%. Its LORO severe upper estimate, 0.07414644, passed the 0.1 budget; P100 and F were rejected. [E23][E25][E27]

The longer outcome depended on horizon. H followed by M improved the H5 endpoint from 0.04256265 to 0.02691602, giving value +0.01564663. At H10 it worsened the endpoint from 0.03418843 to 0.04921823, giving value −0.01502980. Positive predicted lower values at both horizons did not capture this reversal. This case demonstrates immediate improvement, not uniformly improved accumulated motion. Both cases are recoverable by recording, pair, design, action, and horizon from the candidate, prediction, and decision artifacts. [E23][E25–E28]

# 9. Interpretation, Validation Status, and Limitations

## 9.1 Advancement criteria and the current decision

Both validation designs failed four of the nine recorded development requirements. Table 9.1 reports the complete decision, including criteria that passed. All requirements are conjunctive; favorable average loss cannot compensate for a failed reliability condition. [E16–E18][E29]

Table 9.1. Recorded development advancement criteria. [E27][E29]

| Requirement | Threshold or comparison | LORO observation | LORGO observation | Decision |
| --- | --- | ---: | ---: | --- |
| Nonnegative gain in every recording | Each gain ≥ 0 | One negative | One negative | Fail both |
| No increase in severe events per recording | Each count ≤ M | 15 versus 0 in total | 17 versus 0 in total | Fail both |
| No increase in failures per recording | Each count ≤ M | All counts unchanged, total 81 | All counts unchanged, total 81 | Pass both |
| Worst gain exceeds H | Greater than −32.06982% | −0.01075% | −0.01695% | Pass both |
| Limited concentration of positive gains | Largest share ≤ 50% | 40.91771% | 44.57538% | Pass both |
| H5 endpoint improvement | Loss strictly below M | 0.07302993 < 0.07367832 | 0.07301816 < 0.07367832 | Pass both |
| H10 endpoint improvement | Loss strictly below M | 0.10991012 < 0.11187759 | 0.10977642 < 0.11187759 | Pass both |
| H5 oracle-improvement retention | At least 80% | 30.56381% | 31.11847% | Fail both |
| H10 oracle-improvement retention | At least 80% | 35.13414% | 37.52173% | Fail both |

Retention is the selected policy's improvement over M divided by the reference oracle's improvement over M. It is not the percentage reduction in trajectory loss. The advancement oracle uses four actions, N/M/H/F, with valid, non-severe steps. H5 search is exact; H10 uses beam width 64. Its losses are 0.07155690 and 0.10627771. These are not exact optima over every path of the selector's eight-action space. Gain concentration likewise measures shares of summed positive recording-relative gains, not shares of absolute loss reduction. [E24][E29][E37]

## 9.2 What the diagnostics establish

Two measurable losses of opportunity remain. Restricting the eight legal actions to the admitted set increases immediate pair loss by 0.000102418 under LORO and 0.000107323 under LORGO. Choosing within that set adds 0.000093134 and 0.000089440 relative to its reference-based minimum. These are recording-equal descriptive regrets. Because the deployed choice considers horizon value, cost, and temporal smoothing, the second quantity does not isolate a causal error in the value model. It supports separately investigating admission and selection, rather than attributing every missed pair improvement to regression. [E28][E37]

Sequential selection differences provide another diagnostic. With predictions fixed, residual adjustment changes the preferred action at 1,369 LORO and 1,580 LORGO transitions; the cost stage changes 808 and 765; smoothing changes 22 and nine. These counts compare adjacent stages. They are not final-policy ablations, retraining effects, or measured benefits from removing a component. [E28]

The earlier rule-based diagnosis found a selection gap approximately 25.6 times the gap between legal candidates and candidates corrected using the true injected bias. That observation redirected attention toward decisions downstream of correction. It remains specific to those candidate sets and that rule. It neither estimates the gain from a future selector nor establishes that correction quality is irrelevant. [E23][E24]

## 9.3 Validation status and claim boundaries

Table 9.2. What has been verified and what remains unestablished. [E16][E29–E31][E41][E42]

| Evidence layer | Established scope | Remaining boundary |
| --- | --- | --- |
| Implementation and stored-result audit | Code contracts, saved predictions, decisions, aggregates, hashes, and advancement decisions were checked | Consistency is not independent scientific replication |
| Frozen recording evaluation | Fixed comparison and recording-level statistics on the originally blind recordings | Those recordings subsequently became development data |
| Current algorithm evaluation | Canonical development run under recording and motion-group partitions | Full planned repetition and fresh confirmation not executed |
| Software tests and CI | Recorded tests and current CI completed successfully | Software checks do not establish estimation accuracy or field safety |
| Portable workspace | Restoration and data access checked on the current device | Execution on another physical computer unverified |
| Integrated SLAM | Standalone experimental components and evaluation pipeline available | Local bundle adjustment, native SLAM integration, and deployment validation unexecuted |

The full-repeat stage remains ineligible; the subsequent confirmation record reports zero archives searched, zero recordings sealed, and zero runs. Downstream integration also remains unexecuted. These states implement the recorded development decision, rather than indicating that confirmation or integration succeeded but was omitted from presentation. [E29]

## 9.4 Statistical, measurement, and generalization limits

The current head evaluation has one canonical seed combination, overlapping temporal windows, correlated actions from each transition, and only ten reused recordings. Its stored predictions are numerous, but neither prediction count nor window count is an independent sample size. There is no completed six-combination current repetition or fresh external interval supporting the latest mean gains. Earlier frozen-evaluation confidence intervals cannot be transferred to this development result. [E16][E17][E23][E25–E29]

Calibration also has limited independent support. Each fold uses two calibration recordings. Single-class outcomes may yield constant probabilities, as the traced failure demonstrates. Binned Wilson upper estimates use z=1.6448536269514722, but temporal dependence and few independent recordings prevent interpreting those estimates as a demonstrated conditional safety guarantee. The rare-event rejection results should accompany probability-error metrics. [E17][E25][E37]

Failure treatment affects interpretation. Valid loss is unbounded: a stored walking_rpy candidate at pair 46 has loss 1.69185644, exceeding the failure penalty of 1.0. This establishes a property of the objective, not proof that it caused a particular selection failure. Missing-reference transitions remain in the causal schedule but are excluded from scoring; the nine current coverage gaps must not be merged with the 81 estimation failures. [E23][E36][E37]

Finally, runtime evidence has limited scope. The latest geometry subtotals exclude a verified complete budget for feature construction, model inference, and input/output, so they do not establish operational frame rate. Earlier recorded process-memory snapshots are not complete worker-tree peaks or a current model-memory benchmark. Controlled post-matching bias, sparse front-end estimation, and segment-based evaluation also leave natural observation errors, long-duration operation, complete mapping, and recovery under real deployment conditions unvalidated. The supported achievement is an auditable experimental system with measured opportunities and explicit failure conditions. Algorithmic improvement and system integration remain separate tasks subject to the recorded advancement requirements. [E03][E22][E27][E29][E40][E48]
