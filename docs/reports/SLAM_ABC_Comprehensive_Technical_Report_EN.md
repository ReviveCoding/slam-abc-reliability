---
title: SLAM-ABC Reliability
subtitle: Comprehensive Technical Report
date: 30 November 2026
lang: en-US
---

## Document control

Evidence cutoff: 30 November 2026.

Scientific evidence snapshot: a0db363bc224c85f5f11264005bf0d9595554b61.

Report publication tag: reports-v0.11.0-2026-11-30.

Scientific release: v0.11.0-alpha.1, commit f1ceb0d38db01d1b342a8fe56ef578de1a9a5521.

Scope: mathematical models, research implementation, controlled experiments, RGB-D evaluation, result interpretation, reproducibility, and further development.

Current scientific status: the learned selector remains in development and does not satisfy the recorded conditions for advancing to full repeated or confirmatory evaluation.

The report distinguishes mathematical statements under stated assumptions, measured experimental outcomes, interpretations, and proposed extensions. Project evidence is cited as E01–E49; primary papers and official documentation are cited as R01–R15. The evidence register gives exact source locations and the relevant version. The current maintenance snapshot and the scientific release identify different checkpoints. The report does not imply a new execution of their experiments. [[E01]](#e01) [[E16]](#e16) [[E29]](#e29) [[E30]](#e30) [[E31]](#e31) [[E40]](#e40) [[E41]](#e41)

# Abstract

SLAM-ABC Reliability investigates how uncertain reference information, observation correction, and computational intervention affect the reliability of visual pose estimation. Its three research components address related but distinct decisions: A controls pose recovery under uncertain error information; B evaluates the effect of intervention under an explicit continuation policy; and C estimates observation corrections while separating reference nuisance from identifiable signal. The most extensively evaluated current implementation applies a frozen correction model to controlled pixel bias on real RGB-D correspondences, generates alternative pose estimates, and uses separate risk and finite-horizon value predictors to select an action. The implementation combines explicit sampling schedules, recording-level data partitions, failure-preserving evaluation, and traceable experiment records.

Experiments show that improvement in an intermediate objective does not necessarily transfer to the final estimation objective. In an initial RGB-D experiment, robust correction reduced injected-component pixel mean squared error by 93.24755% relative to contrast generalized least squares, while translation root mean squared error increased by approximately 0.09707 mm. On six previously unused recordings, Balanced reduced recording-equal mean segment translation and rotation RMSE by 59.86% and 64.24% relative to the preselected sparse pose baseline, while the combined reliability and statistical conditions for superiority were not met. In the current ten-recording development evaluation, the learned selector reduced recording-equal mean pair loss by 0.12375% and 0.12048% under leave-one-recording-out and leave-one-motion-group-out designs. It retained 81 estimation failures but introduced 15 and 17 severe degradation events, respectively, against zero for the refinement baseline. Both designs failed four of nine advancement conditions, including the requirement to recover at least 80% of available constrained-oracle improvement at five- and ten-transition horizons.

The demonstrated contributions are an implemented evaluation framework, explicit modeling and validity contracts, traceable correction and selection mechanisms, and experimental evidence of objective and validation mismatches. Generalization to natural feature bias, independent refitting, complete runtime performance, and integration into a full SLAM system remain to be established. [[E08]](#e08) [[E09]](#e09) [[E27]](#e27) [[E29]](#e29) [[E33]](#e33) [[E34]](#e34) [[E35]](#e35) [[E46]](#e46) [[E48]](#e48)

# Executive assessment

The project provides a working research system for asking when a correction should be applied, how its effect should be measured, and what evidence is sufficient to advance a method. It has progressed beyond a single correction model: the implementation retains alternative hypotheses, preserves failures and missing-reference cases, separates risk admission from action selection, and links decisions to their inputs and experiment contracts. This makes both improvements and failures inspectable. [[E01]](#e01) [[E02]](#e02) [[E23]](#e23) [[E27]](#e27) [[E30]](#e30) [[E37]](#e37)

The strongest current findings concern the relationship between objectives. Pixel correction quality, immediate relative-pose accuracy, accumulated endpoint error, usable tracking time, and computational cost can move in different directions. Candidate validity and inlier preservation do not establish nondegradation. A low average probability error does not imply adequate rejection of rare harmful actions. These are observations from the evaluated conditions, not a claim that every correction or learning approach must fail. [[E09]](#e09) [[E25]](#e25) [[E26]](#e26) [[E27]](#e27) [[E28]](#e28) [[E46]](#e46) [[E47]](#e47)

The current selector satisfies the failure-count, worst-record comparison, gain-concentration, and average five- and ten-transition improvement conditions. It fails all-record nondegradation, severe-event nonincrease, and both oracle-improvement retention conditions. Consequently, the next justified algorithmic work concerns admission and selection under the existing evaluation contract. Full repeated evaluation, new confirmatory recordings, local bundle adjustment, and native SLAM integration remain subsequent stages with unmet prerequisites. [[E29]](#e29) [[E43]](#e43)

Software and evidence validation have a different status. Stored-output audits and regression checks support implementation consistency. The current handoff records 376 passing tests, while the scientific release preserves its earlier 339-test receipt. The portable workspace was restored offline in another directory on the same physical computer. Those results do not constitute independent model refitting, a successful test on another physical computer, or deployment validation. [[E30]](#e30) [[E31]](#e31) [[E40]](#e40) [[E41]](#e41) [[E42]](#e42)

# Contents

[Abstract](#abstract)

[Executive assessment](#executive-assessment)

[Notation and terminology](#notation-and-terminology)

[1 Problem definition and development objectives](#problem)

[2 Related research and contributions](#related)

[3 Data and evidence lineage](#data)

[4 Mathematical foundations of A B and C](#foundations)

[5 Candidate generation and risk and value selection](#selection)

[6 Implementation and technical capabilities](#implementation)

[7 Experimental design and evaluation validity](#evaluation)

[8 Experimental results](#results)

[9 Interpretation validation status and limitations](#interpretation)

[10 Further development and extension](#future)

[11 Conclusions](#conclusions)

[References and project evidence](#references)

[Appendix A Exact configuration](#appendices)

[Appendix B Mathematical derivation checks](#appendix-b)

[Appendix C Detailed numerical summaries](#appendix-c)

[Appendix D Source identity and model lineage](#appendix-d)

[Appendix E Reproducibility procedure and verification status](#appendix-e)

[Appendix F Historical development and negative results](#appendix-f)

[Appendix G Representative-case evidence](#appendix-g)

[Appendix H Evidence availability and interpretation checks](#appendix-h)

# Notation and terminology

RGB-D denotes paired color and depth observations. VO denotes visual odometry; SLAM denotes simultaneous localization and mapping. PnP is the perspective-n-point pose problem, and LM denotes Levenberg–Marquardt refinement. RMSE is root mean squared error. LORO withholds one recording; LORGO withholds one motion group. In this report, a recording is an acquisition sequence, a pair is one scheduled transition between selected frames, and a window is a sequence of consecutive transitions.

| Symbol or name | Meaning |
| --- | --- |
| A, B, C | Project components for pose recovery, intervention evaluation, and observation correction |
| \(T_t\) | Relative transform mapping the current camera coordinate frame into the reference camera frame |
| \(L\) | Fixed weighted composite pose loss, distinct from translation or rotation RMSE |
| N | Uncorrected baseline pose |
| M | Uncorrected refinement using the baseline inlier mask |
| P25, P50, P75, P100 | Correction strengths 0.25, 0.50, 0.75, 1.00 with a fixed baseline mask |
| H | Half correction using different inlier entry and retention thresholds |
| F | Full correction followed by hypothesis re-estimation |
| \(h\), H3, H5, H10 | Horizon in transitions; H5 means five transitions, not action H |
| \(V_h(t,a)\) | Endpoint-loss reduction from action \(a\) followed by M continuation |
| \(g_r\) | Relative reduction in recording \(r\)'s mean pair loss |
| \(\bar g\) | Equal-weight average of recording-specific relative gains |
| \(g_{\mathrm{mean}}\) | Relative reduction in recording-equal mean loss |
| Severe event | Action loss exceeding N loss by more than 0.001 |
| Oracle | A reference-dependent offline comparison; not an executable online policy |
| No-go | Failure to meet recorded advancement criteria |

The symbol H also appears as a design matrix in the C derivation; that local mathematical definition is distinct from the action identifier H. Likewise, A's absolute gain bounds and the value target are not the relative recording gain \(g_r\). Units are stated with each metric. The composite loss combines squared translation in meters and squared rotation in radians using a fixed weight; it is not an error measured in meters or degrees alone.

# 1 Problem definition and development objectives {#problem}

## 1.1 Why reliability requires more than a local correction

Visual pose estimation converts noisy image measurements into geometric state estimates. A correction applied to image coordinates, excluded residuals, or tracking decisions may improve the quantity used to construct it while degrading the state estimate that matters to an application. Several mechanisms can cause this mismatch. A reference label may share a systematic error across observations. Geometry may amplify a small pixel change in a weakly constrained direction. A robust estimator may switch between discrete hypotheses. Successive relative-pose errors may cancel or accumulate. An additional tracking operation may consume time without improving the common evaluation interval.

SLAM-ABC Reliability studies these interactions through explicit models and executable experiments. The motivating question is how to retain useful corrective action while exposing its assumptions, costs, and failure conditions. The project is relevant to visual motion estimation used in robotics and related perception systems, but no particular product, customer, or operational safety requirement is established by the present evidence. Its evaluated domain is a research RGB-D backend with controlled perturbations and selected recordings. [[E01]](#e01) [[E03]](#e03) [[E08]](#e08) [[E33]](#e33) [[E34]](#e34) [[E35]](#e35)

An initial correction experiment illustrates the need for this separation. Robust linear correction removed much more of a deliberately injected pixel component than contrast generalized least squares, yet it produced slightly worse translation RMSE. The change in the measurement objective was real; its implication for the pose objective was limited. Subsequent work therefore examined inlier membership, hypothesis preservation, correction strength, and temporal composition rather than treating a lower pixel residual as sufficient evidence of improvement. Section 8 presents the original conditions and quantitative comparison. [[E08]](#e08) [[E09]](#e09) [[E10]](#e10) [[E11]](#e11) [[E12]](#e12) [[E13]](#e13)

## 1.2 Three research contracts and the current execution path

A investigates how much residual information should be restored into a pose estimate when the relation between that information and the current error is uncertain. It first uses raw conditional moments to retain bias and correlation, then examines a geometric error-set formulation. The implementation allows abstention when its stated robust objective does not support action. The difficulty is obtaining an uncertainty description that is both valid for the selected action and informative enough to permit useful correction. [[E08]](#e08) [[E11]](#e11) [[E33]](#e33)

B investigates whether an intervention improves future tracking utility. It compares two branches from the same complete checkpoint, changes the first intervention, specifies the subsequent policy, and measures both branches to a common endpoint. This design makes the meaning of an intervention effect explicit. It also prevents improvements caused only by different continuation policies, different budgets, or different stopping times from being attributed to the first action. A latency-aware simulator and a small RGB-D backend provide different levels of evidence for this contract. [[E08]](#e08) [[E34]](#e34)

C investigates what component of an observation bias can be estimated when reference labels contain nuisance effects. It distinguishes an unbounded nuisance term, bounded leakage, and stochastic noise; checks which target function is identifiable; and constructs a constrained linear estimator. Its RGB-D implementation uses known injected bias to evaluate pixel correction and downstream pose estimation separately. A zero-intercept version of the original robust coefficients is frozen in the current candidate generator. [[E09]](#e09) [[E11]](#e11) [[E32]](#e32) [[E35]](#e35) [[E49]](#e49)

The latest learned selector is attached to the C-based candidate path. It uses predecision features to predict risk and finite-horizon value, admits candidate actions under descriptive risk bounds, and chooses among them with a cost term and causal smoothing. This is the most developed current evaluation path. A and B remain substantive research components, but their individual experiments and the current selector do not form a demonstrated end-to-end combination of all three components. Figure 1 shows that boundary. [[E23]](#e23) [[E25]](#e25) [[E26]](#e26) [[E27]](#e27) [[E37]](#e37)

![](figures/figure_01_scope.png){width=6.8in}

Figure 1. Scope of SLAM-ABC. A and B have separate recovery and intervention evaluations. The current evaluated connection is the frozen C correction model, candidate generation, risk/value prediction, and constrained selection. The diagram does not assert an integrated A/B/C or native SLAM system. [[E01]](#e01) [[E03]](#e03) [[E08]](#e08) [[E33]](#e33) [[E34]](#e34) [[E35]](#e35) [[E37]](#e37)

## 1.3 Objectives and recorded requirements

The initial objective was to turn the three reliability questions into explicit mathematical contracts and executable tests, including counterexamples. Later development added mean performance, worst-record behavior, severe degradation, failures, accumulated error, and computational cost. These objectives are related but cannot be reduced to a single favorable average. [[E08]](#e08) [[E10]](#e10) [[E11]](#e11) [[E12]](#e12) [[E13]](#e13) [[E14]](#e14) [[E15]](#e15)

For the current development selector, advancement requires all nine recorded conditions in each of the two outer validation designs. Every recording must have nonnegative gain relative to M. Every recording must have no additional severe events or failures relative to M. The worst recording gain must exceed the fixed H comparator's worst gain. No recording may account for more than 50% of the sum of positive recording-relative gains. Mean endpoint loss must improve over M at both five and ten transitions, and the selector must recover at least 80% of the corresponding positive constrained-oracle improvement. Section 9 connects every condition to its observed result. [[E16]](#e16) [[E17]](#e17) [[E18]](#e18) [[E29]](#e29)

These requirements differ from the historical independent baseline protocol. That protocol used a separate calibration/blind split, repeated label and sampler seeds, comparisons against H and a calibration-selected primary sparse baseline, trajectory-retention conditions, and a recorded runtime contract. Its results remain valid evidence for that frozen evaluation. Reusing its recordings for later development changes their subsequent role; it does not retrospectively change the historical protocol. [[E19]](#e19) [[E20]](#e20) [[E46]](#e46) [[E48]](#e48)

This report also identifies useful additional analyses, including failure-penalty sensitivity, horizons defined in elapsed time, and complete runtime measurement. They are proposals arising from the evidence review. They are not added retroactively to the original success criteria.

## 1.4 Intended value and current applicability

The implemented system can generate and compare pose candidates, replay causal decisions, evaluate first-action and rolling-policy objectives, retain failed and unevaluable transitions, and audit the relationship between input identity and final advancement decisions. It is useful as a research platform for distinguishing geometry, admission, selection, and evaluation problems. [[E23]](#e23) [[E24]](#e24) [[E27]](#e27) [[E28]](#e28) [[E30]](#e30) [[E37]](#e37)

Its current evidence does not establish a naturally occurring feature-bias model, performance on an unused confirmatory dataset, complete online cost, or operation inside a native mapping system with bundle adjustment, relocalization, and loop closure. Those are distinct evaluation targets. The report therefore assesses both what the implementation can currently do and which performance claims it can support.

# 2 Related research and contributions {#related}

## 2.1 Learning observation quality and visual odometry correction

IV-SLAM models visual reprojection error as dependent on image context and uses the learned noise model in feature extraction and estimation. It provides an established precedent for learning context-dependent observation quality. SLAM-ABC's use of context is consequently not a novelty claim by itself. The present project instead concentrates on reference nuisance, candidate-specific degradation, and the separation between an admissible action and a beneficial selected action. IV-SLAM has not been rerun under the present controlled-bias protocol, so its published results are not a performance baseline in the project's numerical tables. [[R04]](#r04) [[E02]](#e02)

De Maio and Lacroix jointly study learned corrections and error models for geometric visual odometry. Their work places learned bias compensation and heteroscedastic residual covariance within an existing research direction. C's role here is more specific: it exposes a structured nuisance model and an identifiability requirement, uses a deliberately limited linear estimator, and tests whether correction of the injected component transfers to pose accuracy. The claim supported by the current evidence is this implemented formulation and its evaluated behavior, rather than a general superiority of linear correction over learned VO correction. [[R05]](#r05) [[E09]](#e09) [[E35]](#e35)

The RANSAC model-quality literature also cautions against equating consensus support with estimation quality. MQ-Net learns to identify good models within RANSAC. The relevance to this project is the distinction between convenient geometric proxies and the final pose objective. It does not make a stable inlier count or a preserved hypothesis sufficient for nondegradation, nor does it supply an unperformed comparison against the present selector. [[R09]](#r09) [[E23]](#e23) [[E28]](#e28)

## 2.2 Sequential intervention and decision objectives

Reinforcement Learning Meets Visual Odometry treats choices such as keyframe and grid-size selection as sequential decisions. This is a direct conceptual precedent for adapting the computational behavior of a VO pipeline. B's contribution lies in specifying the paired intervention experiment, continuation policy, common horizon, and reference-dependent utility bounds. The current learned selector's target is different again: it evaluates one initial candidate action followed by a fixed M continuation. It is not an optimal action-value function or the return of the continuously deployed selector. [[R06]](#r06) [[E34]](#e34) [[E37]](#e37)

That distinction matters experimentally. A policy can exploit states that appeared beneficial in a collection of selected checkpoints yet have little effect on the states encountered during a complete rollout. Similarly, an action that improves one relative pose can worsen a later endpoint. The project tests these relationships rather than treating a local supervised target as equivalent to complete-policy performance. [[E14]](#e14) [[E15]](#e15) [[E26]](#e26) [[E28]](#e28)

## 2.3 Statistical and optimization foundations

Several mathematical ingredients are established techniques. Generalized least squares, whitening, nuisance projection, and their equivalence under appropriate linear assumptions are standard foundations; Hu and Leus provide a unified treatment of linear nuisance parameters. Robust least squares under uncertain data has an extensive optimization literature, including El Ghaoui and Lebret. Convex projection and proximal formulations provide the background for the geometric A model. The report uses these references to locate the mathematics and state its conditions. It does not attribute these general techniques to this project. [[R07]](#r07) [[R08]](#r08) [[R10]](#r10)

Risk control also requires explicit sampling and calibration assumptions. Empirical Bernstein bounds and Learn then Test provide relevant examples of methods whose guarantees depend on specified statistical conditions. The present action-admission implementation uses calibrated probabilities, weighted bins, and Wilson upper estimates on correlated recording data. It does not thereby inherit the distributional or testing guarantees of those methods. Implementation of an uncertainty calculation, numerical convergence, and validity for selected real observations remain separate claims. [[R11]](#r11) [[R14]](#r14) [[E17]](#e17) [[E25]](#e25) [[E33]](#e33) [[E35]](#e35)

## 2.4 Evaluated baselines and full-system context

OpenCV supplies the actual PnP and refinement routines used by the sparse evaluation. Open3D supplies the directly evaluated RGB-D odometry family. These are implemented comparators with preserved conditions and outputs. However, the sparse methods receive post-matching controlled bias, whereas the direct Open3D methods process raw RGB-D observations. Their comparison informs system-level tradeoffs across different input families; it is not a matched ablation of the same corrupted correspondences. [[R03]](#r03) [[R15]](#r15) [[E19]](#e19) [[E47]](#e47) [[E48]](#e48)

ORB-SLAM2 and ORB-SLAM3 establish the relevant full-system context, including tracking, mapping, bundle adjustment, relocalization, and loop-related behavior. The current research backend does not reproduce that complete scope. Their publications define future integration and evaluation requirements, not measured competitors in the current result tables. [[R12]](#r12) [[R13]](#r13) [[E03]](#e03) [[E29]](#e29)

## 2.5 Contribution statement

Table 2.1 separates inherited components from project-specific design and the evidence available for each contribution. The review establishes a supported contribution boundary; it is not an exhaustive priority search establishing that every combination is unprecedented.

Table 2.1. Contributions and supporting evidence.

| Contribution | Project-specific work | Evidence and boundary |
| --- | --- | --- |
| Reliability problem formulation | Explicit links among reference error, observation correction, pose error, intervention, and utility | Mathematical contracts and counterexamples; actual assumptions still require validation [[E08]](#e08) [[E33]](#e33) [[E34]](#e34) [[E35]](#e35) |
| Pose and intervention mechanisms | Matrix or error-set recovery, paired state cloning, common continuation and utility accounting | Controlled and RGB-D experiments, including abstention and failures [[E08]](#e08) [[E10]](#e10) [[E11]](#e11) [[E34]](#e34) |
| Identifiable correction and candidate system | Nuisance separation, target estimability, frozen zero-intercept correction, branch-sensitive candidates | Implementation, coefficient provenance, and controlled-bias pose evaluation [[E09]](#e09) [[E23]](#e23) [[E32]](#e32) [[E35]](#e35) [[E49]](#e49) |
| Risk and value selection | Recording-level fitting, calibrated admission, first-action value, costs, fallback, causal smoothing | Implemented and evaluated on development data; current advancement criteria fail [[E17]](#e17) [[E25]](#e25) [[E26]](#e26) [[E27]](#e27) [[E28]](#e28) [[E29]](#e29) [[E37]](#e37) |
| Experimental findings | Demonstrated mismatches among pixel, pair, endpoint, utility, and risk metrics | Source-linked positive and negative results, with evaluation conditions preserved [[E09]](#e09) [[E28]](#e28) [[E46]](#e46) [[E47]](#e47) [[E48]](#e48) |
| Reproducibility engineering | Input identity, frozen configuration, output readback, regression checks, portable restoration | Audits and same-device restoration; external refitting and deployment remain unverified [[E30]](#e30) [[E31]](#e31) [[E40]](#e40) [[E41]](#e41) [[E42]](#e42) |

The technical contribution is therefore a combination of modeling, implementation, controlled data generation, evaluation design, and empirical diagnosis. Its positive implementation and reproducibility results are retained alongside the unsuccessful performance decisions.

# 3 Data and evidence lineage {#data}

## 3.1 Real observations, controlled perturbations, and derived targets

SLAM-ABC uses three distinct evidence layers: controlled simulations of estimation and intervention problems; real TUM RGB-D images, depth maps, and reference poses; and synthetic perturbations applied to correspondences extracted from those recordings. Candidate poses, risk labels, and horizon values are derived from these inputs. Real imagery supplies realistic matching and geometry, while the injected component has known construction. This distinction limits what the experiments establish about naturally occurring feature bias. [[E08]](#e08) [[E09]](#e09) [[E23]](#e23) [[E35]](#e35) [[E38]](#e38)

The initial A experiments generated shared and local reference errors under beneficial, harmful, mixed-axis, and weak-signal conditions. Their training, calibration, and test partitions contained 960, 720, and 960 original routes, respectively, across three seeds and four regimes. B simulated texture, motion, load, and processing delay on 12-second routes with 0.1-second inputs; its partitions contained 96 training, 36 calibration, 72 primary test, and 36 shifted-condition routes. The 4,498 paired checkpoints were repeated opportunities within routes. Initial synthetic C experiments combined known signal, shared offsets, bounded leakage, and random measurement noise, with 80 training routes, 200 calibration routes, 80 test routes, and 40 anchor identifiers. Its 51,200 evaluation rows included repeated noise draws within five fitted-design seed clusters. None of these row counts represents an equal number of independent physical environments. [[E08]](#e08) [[E09]](#e09) [[E33]](#e33) [[E34]](#e34) [[E35]](#e35)

The initial real-image C experiment trained on `rgbd_dataset_freiburg1_xyz`, calibrated on `rgbd_dataset_freiburg1_rpy`, and opened `rgbd_dataset_freiburg1_desk` for evaluation after freezing the models. The selected frame counts were 240, 240, and 199, giving 198 adjacent test transitions on desk. The manifest's 240-frame limit was a cap. Selection used every third RGB frame and a maximum RGB-depth timestamp difference of 20 ms. These recordings subsequently became development evidence. [[E08]](#e08) [[E09]](#e09) [[E38]](#e38)

For the injected-bias study, source-image coordinates and depth define

\[
\phi=\left[1,k,k\frac{u-c_x}{f_x},k\frac{v-c_y}{f_y},k\frac{z}{4}\right],
\qquad
\Theta_{\mathrm{inj}}=
\begin{bmatrix}
0&0\\3&-2.2\\1&0.5\\-0.6&0.8\\0.5&-0.3
\end{bmatrix}.
\]

The target pixel receives the displacement \(\phi\Theta_{\mathrm{inj}}\). The strength \(k\) is known by construction. Sixty-four source groups at strengths 0, 0.5, and 1 yield 192 weak vector labels, supplemented by 20 vector anchors. Weak-label noise, anchor noise, and shared group offsets have standard deviations of 0.10, 0.50, and 4.0 pixels. Leakage coefficients are (0.75, −0.60), with an assumed radius of 1.0 per output; covariance inflation is 1.5 and anchor ridge regularization is 0.001. Label seeds are 11, 23, 37, 53, and 71. [[E09]](#e09) [[E35]](#e35)

These labels and repeated calibration-noise differences are simulated measurements. The original detected target pixel identifies the added component but remains subject to natural detection and matching error. Source selection precedes label generation and does not filter on PnP success or pose ground truth. External poses are used for offline evaluation after model freezing. The construction supports controlled identifiability and robustness tests, while natural bias estimation requires additional evidence. [[E09]](#e09) [[E35]](#e35)

## 3.2 Recording inventory and changes in evaluation role

Version 10 introduced ten Freiburg3 recordings, with four assigned to calibration and six to blind evaluation of frozen methods. Each recording contributes 240 uniformly selected RGB-D frames and 239 scheduled transitions. Version 11 reused all ten for development. Their historical blind designation remains relevant to the v10 comparison, but none is eligible for v11 confirmation. Further seeds or corruptions of these recordings do not restore independence. [[E16]](#e16) [[E19]](#e19) [[E20]](#e20) [[E21]](#e21)

Table 3.1. Current recording inventory. Every identifier has the prefix `rgbd_dataset_freiburg3_`. Failures refer to the current canonical N baseline, not the acquisition-readiness solver. [[E23]](#e23) [[E27]](#e27)

| Identifier suffix | v10 role | Motion group | Reference-covered transitions | Missing-reference pair | N failures |
| --- | --- | --- | ---: | --- | ---: |
| sitting_static | Calibration | static | 238 | 1 | 0 |
| sitting_xyz | Calibration | xyz | 238 | 1 | 3 |
| walking_static | Calibration | static | 237 | 1, 239 | 0 |
| walking_xyz | Calibration | xyz | 239 | None | 17 |
| sitting_rpy | Blind | rpy | 238 | 1 | 24 |
| sitting_halfsphere | Blind | halfsphere | 238 | 1 | 10 |
| walking_rpy | Blind | rpy | 239 | None | 21 |
| walking_halfsphere | Blind | halfsphere | 238 | 1 | 4 |
| nostructure_texture_far | Blind | mixed | 238 | 1 | 2 |
| structure_texture_far | Blind | mixed | 238 | 239 | 0 |
| Total | 4 calibration, 6 blind | Five groups | 2,381 | 9 transitions | 81 |

The eight sitting/walking archives were acquired from the `lumpin/monst3r_data` Hugging Face mirror of TUM data. The two texture-far archives came from TUM's official webshare endpoint. Archive, subset metadata, selected images, and split receipts are bound by SHA-256. These hashes identify the received content; they are not presented as independent authentication against officially published checksums. [[E20]](#e20) [[E21]](#e21) [[E38]](#e38) [[E44]](#e44)

Two acquisition amendments are preserved. The first replaced planned `fr3_long_office` and `fr2_pioneer_slam` downloads because their large archives were slow to acquire, before extraction or evaluation. The second replaced `rgbd_dataset_freiburg3_nostructure_notexture_far` after it failed preregistered readiness checks, before correction or baseline loss comparison. Its mean correspondence count was 9.2353 against a minimum of 40, and its baseline validity fraction was 0.684874 against a minimum of 0.8. The rejected archive and inspection record remain available. Consequently, the evaluated population is conditional on readiness, with limited evidence for extremely texture-poor scenes. [[E21]](#e21)

## 3.3 Preparation, quality checks, and reference coverage

Candidate RGB-depth associations require timestamp differences no greater than 20 ms and a reference timestamp within 30 ms. The current subsets uniformly select 240 candidates; the earlier stride-three rule is not reapplied. Structural checks require strictly increasing timestamps, RGB-depth association and reference coverage of at least 90%, at least 101 associated frames, no missing indexed images, and no duplicate indexed RGB file bytes. Timestamp normalization retains the first duplicate entry; one duplicate ground-truth timestamp was removed from walking_static. These checks do not establish error-free depth, feature matches, or physical reference poses. [[E19]](#e19) [[E21]](#e21) [[E38]](#e38)

Readiness additionally requires at least 100 reference-covered transitions with eight or more correspondences, mean correspondence count at least 40, baseline pose validity at least 80%, and verified intrinsics, depth scale, and runtime logging. All ten retained recordings passed. The receipt field `valid_physical_pairs` includes the eight-correspondence condition, whereas `timed_pairs` counts reference-covered transitions. Neither should be confused with current canonical estimator failures. [[E19]](#e19) [[E20]](#e20) [[E21]](#e21) [[E38]](#e38)

Depth values are converted from unsigned 16-bit PNG values to meters by division by 5,000. The project uses the registered-depth ROS intrinsics \(f_x=f_y=525\), \(c_x=319.5\), and \(c_y=239.5\). Correspondence depths must lie strictly between 0.2 and 6 m. Extraction uses ORB with 1,800 requested features and FAST threshold 15, Hamming two-neighbor matching, a 0.75 ratio test, and target-descriptor deduplication. Source depth supplies 3D points; corresponding target pixels supply 2D observations. [[E36]](#e36) [[E38]](#e38) [[R02]](#r02) [[R03]](#r03)

Reference translation is linearly interpolated and rotation uses SLERP. No pose is extrapolated beyond the reference time range. All nine reference gaps in Table 3.1 arise at selected boundary timestamps that satisfy the 30 ms nearest-reference rule but lie outside the interpolation interval. They are retained in the causal dispatch schedule, with reference-based objectives unavailable. They are not estimator failures. [[E23]](#e23) [[E38]](#e38)

The 2,390 scheduled transitions therefore yield 2,381 reference-covered transitions and, separately, 81 canonical baseline failures. Horizons of 3, 5, and 10 count selected transitions. Their scheduled window counts are 2,370, 2,350, and 2,300; reference-covered counts are 2,361, 2,341, and 2,291. Median transition spacing varies approximately from 0.068 to 0.168 seconds across recordings, so equal step horizons span different physical durations. Overlapping windows share observations. [[E23]](#e23) [[E27]](#e27) [[E38]](#e38)

![](figures/figure_02_dataflow.png){width=6.8in}

Figure 2. The canonical 11/101 development schedule contains 2,390 transitions. Reference coverage is available for 2,381; the other nine are boundary timestamps outside the reference interpolation range. Among covered transitions, N has 81 estimation failures and 2,300 valid estimates. M also retains 81 failures. Missing references remain in causal dispatch and are not counted as estimator failures. [[E20]](#e20) [[E21]](#e21) [[E23]](#e23) [[E27]](#e27) [[E38]](#e38)

## 3.4 Access and evidence boundaries

TUM's current notice provides the dataset under CC BY 4.0 unless otherwise stated, with accompanying source code under BSD-2-Clause. The project's private research license is separate. Attribution, derivative-data obligations, and project-code permissions must be considered individually when distributing material. Raw RGB/depth archives are external to the Git source history. [[E44]](#e44) [[R01]](#r01)

The evidence reviewed includes initial reports and packages, subsequent analysis documents, current source and result bundles, and the E-drive transfer records. The complete contents of the two earlier conversation links were unavailable. Earlier v2-v6 conclusions are identified where supported by reports without a complete reconstruction of every historical raw run. Current scientific claims take precedence from identifiable code, settings, and result files rather than recollected conversation summaries. [[E08]](#e08) [[E09]](#e09) [[E10]](#e10) [[E11]](#e11) [[E12]](#e12) [[E13]](#e13) [[E14]](#e14) [[E41]](#e41)

# 4 Mathematical foundations of A B and C {#foundations}

The three components of SLAM-ABC Reliability address distinct decisions. A determines how a proposed observation update should change a pose estimate under uncertainty. B determines whether an intervention is useful under a specified continuation policy and resource budget. C estimates an observation correction when its training labels contain nuisance effects. Their mathematical contracts explain the development of the project, but they do not constitute a single validated SLAM system. The current candidate selector uses a frozen C correction model; the A and B prototypes and the separate A+C experiment provide additional investigations. [[E08]](#e08) [[E33]](#e33) [[E34]](#e34) [[E35]](#e35) [[E36]](#e36) [[E37]](#e37)

## 4.1 Coordinates, loss, and the meaning of improvement

A stored relative transformation maps the current camera coordinates into the reference camera coordinates. The implementation therefore inverts the object/reference-to-camera transformation returned by OpenCV PnP. Relative transformations are composed in chronological order. For a valid estimated transformation and its reference, the current evaluation loss is

\[
L(T,T_{\mathrm{ref}})
=\|\Delta t\|_2^2+0.1\,\theta(\Delta R)^2,
\]

where translation is measured in meters and the principal rotation angle in radians. This is a weighted composite pose loss, not a translational RMSE. The current implementation does not truncate valid losses at one. It assigns a loss of 1.0 when a reference is available but the estimate fails; consequently, a valid but inaccurate estimate can have a larger loss than this failure penalty. A missing reference makes the corresponding evaluation objective unavailable while leaving the transition in the chronological execution stream. [[E23]](#e23) [[E36]](#e36) [[E37]](#e37) [[R03]](#r03)

An absolute gain is a difference between two losses. The gains in A and the first-action values introduced in Section 5 are absolute quantities. A recording-relative gain instead divides a loss reduction by that recording's baseline loss. These quantities have different scales and cannot be interchanged. The current severe-loss-increase event is \(L(T^a)>L(T^N)+0.001\), with N denoting the baseline estimate. Although promotion compares severe-event counts against M, the event threshold itself remains relative to N. [[E17]](#e17) [[E27]](#e27) [[E37]](#e37)

## 4.2 A: observation recovery from conditional moments

The original A formulation writes the updated local error as \(e_Q=e_0+GQz\), where \(e_0\) is the baseline error, \(z\) an observation innovation, and \(G\) a fixed mapping into pose-error coordinates. A symmetric matrix \(Q\) controls the recovered update. With a positive semidefinite task metric \(W\), expanding the difference in expected quadratic losses gives

\[
\begin{aligned}
\Delta(Q)&=2\operatorname{tr}(AQ)-\operatorname{tr}(S_GQM_zQ),\\
A&=-\operatorname{sym}(CWG),\qquad S_G=G^\top WG.
\end{aligned}
\]

where \(C=\mathbb E[ze_0^\top]\) and \(M_z=\mathbb E[zz^\top]\). These are raw moments. Replacing them with centered covariances would remove bias terms that can determine whether an update helps. [[E08]](#e08) [[E33]](#e33)

Under supplied conditional uncertainty bounds for these moments, the implemented objective is

\[
\max_{0\preceq Q\preceq I,\;\operatorname{tr}(Q)\le b}
2\operatorname{tr}[(\widehat A-\epsilon_A I)Q]
-\operatorname{tr}[S_GQ(\widehat M_z+\epsilon_M I)Q].
\]

Sufficient moment conditions are \(\|A-\widehat A\|_{\mathrm{op}}\le\epsilon_A\) and \(M_z\preceq\widehat M_z+\epsilon_M I\), conditional on the state information defining the model. The trace bound limits correction strength. It is not a feature count or a measured computation budget. Full and diagonal matrices use a monotone, restarted accelerated projected-gradient solver; scalar recovery has a closed-form solution. A rank-one alternative searches selected positive eigenvector directions and is a feasible heuristic, not a globally optimal rank-one solver. The implementation returns the zero update when its computed robust objective is negative. This fallback responds to the supplied model, rather than detecting true damage without a reference. [[E33]](#e33)

Reference-label uncertainty contributes a separate radius only under an explicit assumption such as \(\mathbb E[\delta_{\mathrm{ref}}^\top W\delta_{\mathrm{ref}}\mid\mathcal I]\le\eta^2\), where \(\mathcal I\) denotes the state information on which the moment model is conditioned. Empirical route-bootstrap radii do not establish that the required conditional moment bounds hold. Similarly, the Frank-Wolfe gap measures numerical optimization error within the declared feasible set, not statistical coverage. An additional minimum-trace representation preserves the effective operator \(GQ\) after optimization; it is algebraic postprocessing, not evidence of a faster reduced solver, and need not preserve observation sparsity. [[E08]](#e08) [[E33]](#e33)

## 4.3 A: an error-set contract for the final pose

The subsequent formulation makes the admissible error set explicit. Define weighted error and action coordinates

\[
q=\sqrt W e,\qquad v=\sqrt W d,\qquad
W=\operatorname{diag}(1,1,1,0.1,0.1,0.1).
\]

The set is \(\mathcal E=\mu+S_E\mathbb B_2+\operatorname{range}(U)+\eta\mathbb B_2\), where \(S_E\) represents bounded shape uncertainty and \(U\) represents directions without a finite bound. Such directions cannot be replaced by small variances. If \(U^\top v=0\), the worst-case quadratic gain is

\[
\Gamma(v)=-2\mu^\top v-2\|S_E^\top v\|_2
-2\eta\|v\|_2-\|v\|_2^2.
\]

Otherwise, its lower bound is negative infinity. Inconsistent information defining an empty set also causes abstention. [[E11]](#e11) [[E33]](#e33)

For a nonempty closed convex set, let \(q_0\) be the projection of the origin onto \(\mathcal E\). The unconstrained minimax action is \(-q_0\), with gain \(\|q_0\|_2^2\). The projection condition gives \(q_0^\top q\ge\|q_0\|_2^2\) for every admissible error, establishing this lower bound; choosing the admissible error \(q_0\) establishes the matching upper bound. This applies standard convex projection geometry. If the set contains the origin, the optimal action is zero: uncertainty without useful directional information cannot justify a nonzero worst-case improvement. [[E11]](#e11) [[E33]](#e33) [[R10]](#r10)

The implemented physical update is \(p_1=p_0+d_p\), \(R_1=R_0\operatorname{Exp}(d_r)\). Its error coordinates are \(e=[p_0-p_{\mathrm{true}},-\operatorname{Log}(R_0^\top R_{\mathrm{true}})]\). The action is recomputed from the actual endpoints as \([p_1-p_0,\operatorname{Log}(R_0^\top R_1)]\), rather than copied from an internal optimizer twist. A common scaling factor limits translation to 0.03 m and rotation to 0.05 rad, after which the endpoint is evaluated again. Connecting the quadratic bound to physical pose loss requires the set to contain this true principal product-coordinate error, the specified product update, and isotropic rotational weighting. This connection uses the rotation exponential's path-length inequality; it does not assume that finite rotation logarithms add exactly. The claim does not extend automatically to anisotropic rotation metrics, translation-rotation cross terms, or subsequent bundle adjustment. The capped action is not asserted to solve the corresponding block-constrained minimax problem globally. [[E11]](#e11) [[E33]](#e33)

The real-image error sets use learned centers and empirical residual shapes and radii. Their actual coverage has no established probability guarantee. The separate A+C selector evaluates candidate endpoints against one common baseline, chooses a positive computed lower bound under the supplied set, and charges candidate-generation work including rejected candidates. It does not add independently accepted A and C increments or equate C coefficient uncertainty with pose-error uncertainty. [[E11]](#e11) [[E33]](#e33)

## 4.4 B: intervention effects depend on subsequent policy

B defines an intervention effect by copying the complete checkpoint state, changing only the initial intervention, and continuing both branches under the same policy \(\pi\), exogenous inputs, and terminal time:

\[
D^\pi=Y^{1\rightarrow\pi}-Y^{0\rightarrow\pi}.
\]

Changing the continuation policy changes the target. The initial simulator explicitly represents queued work, processing, reflection into state, cooldown, refusal, and cancellation. Its utility is time during which the output is valid, timely, and sufficiently accurate. This is a controlled scheduling surrogate, not a validated timing model of ORB-SLAM3. [[E08]](#e08) [[E34]](#e34)

When the reference error has a justified pointwise bound \(\eta\), an observed reference discrepancy \(e_{\mathrm{ref}}\) guarantees acceptance at threshold \(\tau\) if \(e_{\mathrm{ref}}+\eta\le\tau\), and permits acceptance if \(\max(e_{\mathrm{ref}}-\eta,0)\le\tau\). Integrating these conditions gives utility bounds \(U^-\le U\le U^+\) and the effect interval

\[
[U_a^- - U_0^+,\;U_a^+ - U_0^-].
\]

Missing references contribute zero to the lower utility and the full valid, timely duration to the upper utility. They are not tracking failures. An RMS reference bound cannot replace the required pointwise bound, and regression predictions of these interval endpoints do not inherit their deterministic coverage. [[E34]](#e34)

Later RGB-D experiments allowed at most one learned keyframe intervention above a fixed risk heuristic. Baseline and learned extra insertions shared a budget of \(\lfloor0.2\times\text{evaluation frames}\rfloor\). The copied state included pose, keyframes, history, remaining budget, and failure streak; the unchanged branch had to reproduce its suffix. Real-image utility counted valid, reference-covered time within 0.05 m and 5 degrees, but keyframes became active immediately, so asynchronous deployment-latency improvement was not measured. [[E34]](#e34) [[E45]](#e45)

Now-versus-wait experiments compared direct effect regression with separate outcome regression. With identical ridge fitting operators, subtracting two fitted outcomes equals fitting their difference; this is an equivalence control. An earlier intervention-value regressor implemented a custom Huber objective and analytic gradient, using SciPy L-BFGS-B for numerical optimization. The project supplied the regression objective and gradient; SciPy supplied the optimizer. A later hurdle model separated nontrivial-effect probability, positive-effect probability, and magnitude. The wait and gain policies ultimately chose the same checkpoints on the six development recordings examined, leaving the wait model's additional behavioral contribution unestablished. The work therefore supports an intervention-evaluation framework rather than a promoted learned scheduler. [[E07]](#e07) [[E15]](#e15) [[E34]](#e34) [[E45]](#e45)

## 4.5 C: identifiable correction under nuisance and bounded leakage

C uses the fixed-design model

\[
y=H\beta+N_\nu\nu+Bu+\epsilon,\qquad \|u\|_2\le\rho.
\]

The nuisance loading \(N_\nu\) is known exactly, while \(\nu\) is unbounded. Leakage \(Bu\) is bounded; random error is conditionally mean zero with covariance bounded by the supplied positive definite matrix \(\overline\Sigma\). These assumptions apply conditional on the design and selection mechanism. Selection depending on labels cannot simply be ignored. [[E35]](#e35)

In the C derivation, \(L\) is a linear target map, distinct from the pose-loss function \(L(T,T_{\mathrm{ref}})\). To estimate a required functional \(L\beta\), a signal-preserving linear estimator \(Ky\) must satisfy \(KH=L\) and \(KN_\nu=0\). Let the rows of \(C_N\) form a basis for the full left null space of \(N_\nu\), so \(C_NN_\nu=0\). The target is estimable only if \(L\) annihilates the null space of \(C_NH\); a partial functional may be estimable even when the full coefficient vector is not. Whitening, column scaling, and numerical SVD implement this check. A small nuisance loading cannot be discarded merely because its numerical magnitude is small, since its coefficient is unbounded. A free physical intercept and a free common anchor offset are confounded unless additional structure identifies them. The structural zero used by the later correction model is therefore an explicit assumption, not information recovered from indistinguishable labels. [[E35]](#e35) [[R07]](#r07)

For a positive semidefinite output-loss metric \(W_C\), the minimax objective within this specified linear estimator class is

\[
\min_{K:\,KH=L,\,KN_\nu=0}
\operatorname{tr}(W_CK\overline\Sigma K^\top)
+\rho^2\|W_C^{1/2}KB\|_{\mathrm{op}}^2.
\]

The trace term represents the random-error contribution; the operator norm represents worst-case bounded leakage. The solver uses a positive semidefinite dual variable with trace at most \(\rho^2\), repeatedly solving constrained best linear unbiased estimation problems with risk matrix \(\overline\Sigma+B U_d B^\top\). A primal-dual gap is checked together with residuals in the original signal and nuisance constraints. Neither convergence nor a small gap verifies the supplied covariance or loading assumptions. Optimality is confined to the declared signal-preserving linear class, not all nonlinear estimators. [[E35]](#e35) [[R07]](#r07) [[R08]](#r08)

For uncertain scalar loading \(b_0+Dv\), \(\|v\|\le r\), a conservative extension uses

\[
\overline\Sigma+\rho^2\big[(1+\zeta)b_0b_0^\top
+(1+1/\zeta)r^2DD^\top\big],\qquad\zeta>0.
\]

The implementation handles \(r=0\) separately, returning \(\overline\Sigma+\rho^2 b_0b_0^\top\), and returns \(\overline\Sigma\) when \(\rho=0\). These branches avoid applying the inflated expression at the zero-uncertainty boundary. This is a risk matrix, not a claim about physical measurement-noise covariance. Likewise, a fixed-branch local pose sensitivity can connect correction uncertainty to a local pose functional, but does not differentiate through hard consensus changes or guarantee final-pose improvement. [[E35]](#e35)

# 5 Candidate generation and risk and value selection {#selection}

## 5.1 Frozen observation correction

The current observation model predicts a two-dimensional pixel displacement from

\[
\phi(u,v,z,k)=
[1,k,k(u-c_x)/f_x,k(v-c_y)/f_y,kz/4].
\]

Its intercept is structurally zero, ensuring zero predicted correction at \(k=0\). Here \(k\) is the known strength of the injected corruption. It is not an inferred natural-image bias indicator. The clean detected target pixel identifies the injected component only, rather than providing perfect truth for natural feature localization. [[E09]](#e09) [[E35]](#e35)

The deployed experimental coefficients preserve the original robust slopes and replace only the intercept with zero. Array-level comparisons confirmed this relationship for all five archived seed models. The current canonical candidate run uses seed 11; it does not retrain the functional correction estimator. The newly fitted models estimate action risk and first-action value. This distinction separates inherited observation estimation from the latest decision-learning experiments. [[E32]](#e32) [[E35]](#e35) [[E49]](#e49)

## 5.2 Candidate geometry and what each comparison isolates

Candidate construction starts from the same source 3D points and injected target pixels. The scheduled baseline evaluates 48 explicitly generated six-correspondence subsets, with physical correspondence identifiers determining stable ordering. Each EPnP hypothesis is scored using a 3-pixel threshold. Selection prioritizes inlier count, then clipped squared residual, then schedule order; at least eight inliers are required. All hypotheses are attempted, followed by a 20-iteration LM refinement. The selected pre-refinement mask and post-refinement residuals are recorded separately. [[E36]](#e36)

Table 5.1. Candidate actions and the geometric operation controlled by each comparison.

| Candidate | Pixel modification | Geometry operation and interpretation |
| --- | --- | --- |
| N, baseline | None | Scheduled PnP and baseline LM refinement. |
| M, refinement control | None | Further LM from N's final pose, with N's mask fixed and a calibration-frozen 50-iteration configuration. |
| P25, P50, P75, P100 | Subtract 25%, 50%, 75%, or 100% of the frozen prediction | Each independently starts from N's final pose, fixes N's mask, and uses M's refinement configuration. |
| H, hysteresis refinement | Subtract 50% of the prediction | Start from N's pose; retain baseline inliers up to 4 pixels and admit other points up to 3 pixels, then apply 20-iteration LM refinement. |
| F, full re-estimation | Subtract 100% of the prediction | Re-evaluate the same scheduled subsets on corrected pixels, permitting a different winning hypothesis and consensus. |
| True-injection diagnostics | Subtract known injected displacement | Four fixed-mask strengths and one full re-estimation diagnostic; excluded from deployable actions. |

The eight legal actions are N, M, four P variants, H, and F. M isolates additional optimization from pixel correction. P100 and F use the same correction strength but different consensus procedures; P50 and H differ in mask updating. The four partial corrections are independent refinements, not a sequence of increasingly corrected poses. H's hysteresis concerns membership relative to the current pair's baseline mask, not an inlier history carried across frames. [[E23]](#e23) [[E37]](#e37)

M, P, and H inherit N's hypothesis identifier. Matching identifiers therefore do not prove independently selected hypotheses or unchanged geometry. These actions also depend on a valid baseline, whereas F can attempt its own solve. Within scheduled comparisons, N and F share the actual physical subset schedule. Standard OpenCV baselines share immutable inputs and declared per-pair seeds, but can use different sample sizes, iteration counts, and internal schedules. A common seed alone does not make all solvers' samples identical. [[E19]](#e19) [[E23]](#e23) [[E36]](#e36) [[E37]](#e37)

Earlier alternatives explored scale-adaptive thresholds, soft inlier weights, robust weighted Gauss-Newton, and temporal disagreement rules. Soft weighting used sigmoid inlier membership with different entry and retention thresholds, combined with a Huber residual penalty; scale estimates used median absolute deviations and clipping. This changed the optimization objective as well as the correspondence treatment. Frozen temporal profiles instead compared the translation and principal-rotation disagreement between H and F, required repeated entry or exit evidence, and tracked an exponentially smoothed direction. Their six-dimensional direction cosine mixed translation and rotation units and was a diagnostic feature, not a covariance-calibrated distance. [[E13]](#e13) [[E14]](#e14) [[E15]](#e15) [[E36]](#e36)

These alternatives did not establish consistent superiority over simpler fixed correction. A separate computation pre-gate tried to avoid unnecessary F solves; it addressed computation allocation, whereas the current risk gate controls action admission. Neither the historical soft-weighted solver nor the pre-gate is the current primary selection algorithm. [[E06]](#e06) [[E07]](#e07) [[E12]](#e12) [[E13]](#e13) [[E14]](#e14) [[E15]](#e15) [[E45]](#e45)

## 5.3 Information boundaries and fitting roles

The primary models use nine quantities available before the current action: correspondence count; median, 10th-percentile, and 90th-percentile depth; median optical flow; baseline projection-Jacobian condition; baseline translation and rotation magnitudes; and the preceding baseline translation magnitude. They exclude recording identity, pair index, candidate success or loss, reference pose, and future-window availability. A separate comparator uses only the preceding eight Balanced-policy modes to estimate historical F usage. [[E17]](#e17) [[E37]](#e37)

Leave-one-recording-out evaluation has ten outer folds, each with five fitting, two calibration, two tuning, and one evaluation recording. Leave-one-motion-group-out evaluation has five outer folds, each holding out two recordings and allocating the remainder as four fitting, two calibration, and two tuning recordings. Deterministic hashed identifier ordering assigns the inner roles. Overlapping windows remain within their recording's role. [[E17]](#e17) [[E27]](#e27) [[E37]](#e37)

Record-balanced weights give every fitting recording equal total weight. Fitting data alone determine weighted-median imputation, nine missingness indicators, and weighted centering and scaling; the resulting 18 dimensions are clipped to [-8,8]. Infinite inputs are rejected rather than silently treated as ordinary missing observations. These controls prevent specific computational leakage paths, but all ten recordings had already entered project development. Outer folds do not turn them into new confirmatory data. [[E16]](#e16) [[E17]](#e17) [[E37]](#e37)

![](figures/figure_03_architecture.png){width=6.8in}

Figure 3. Whole-recording roles are separate within each outer fold. LORO uses five fitting, two calibration, two tuning, and one held-out recording; LORGO uses four, two, two, and two. Reference poses create targets and support offline scoring only. Frozen risk/value predictors consume nine pre-decision features during scheduled execution; they do not receive current or future reference poses. [[E17]](#e17) [[E27]](#e27) [[E37]](#e37)

## 5.4 Action risk and empirical admission

Each action has models for severe increase, invalidity, and a tail event. The tail threshold is the larger of zero and the fitting recordings' weighted 90th percentile of \(L_a-L_N\). The primary model is L2-regularized logistic regression with \(C=1\), 300 maximum iterations, and seed 110101. Comparators use a small histogram gradient-boosting model or a threshold score derived from correspondence support and motion. The boosting configuration has 16 iterations, at most seven leaves, minimum leaf size 20, learning rate 0.1, and no early stopping. The threshold comparator adds indicators for fewer than 40 correspondences, translation above 0.05 m, and missing translation, with respective weights 1, 1, and 2, then adds 0.5 and divides by five. [[E17]](#e17) [[E25]](#e25) [[E37]](#e37)

Separate calibration recordings fit a sigmoid mapping to raw logits. Single-class labels or constant raw probabilities instead produce the smoothed constant \((\sum wy+0.5)/(\sum w+1)\). Calibrated probabilities are binned at 0.01, 0.05, 0.10, 0.25, and 0.50. The weighted event rate and effective count

\[
n_{\mathrm{eff}}=(\sum w)^2/\sum w^2
\]

enter a one-sided 95% Wilson calculation. An empty bin has upper estimate one. The implemented event upper estimate is the maximum of the calibrated probability and its bin's Wilson upper estimate. [[E25]](#e25) [[E37]](#e37)

An action passes admission only when the larger severe and invalidity upper estimate is within the chosen risk budget, correspondence count is at least 20, baseline Jacobian condition is at most 500, and baseline motion is finite. Tail predictions are diagnostic and do not directly enter this gate. Budgets 0.02, 0.05, 0.10, and 0.20 are compared on tuning recordings by accepted unsafe mass, missed-severe fraction, greater coverage, and smaller budget, in that order. Unsafe admission means a severe or invalid action was allowed. Its rate divides by admitted action opportunities and is unavailable, rather than zero, when none were admitted. [[E17]](#e17) [[E37]](#e37)

These are empirical admission rules. Weighted effective counts do not remove temporal dependence, and Wilson estimates do not provide pointwise or distribution-free safety for selected actions on correlated frames. Risk-control results requiring separate sampling and testing assumptions cannot be transferred merely because the system uses calibration. [[E17]](#e17) [[E25]](#e25) [[R11]](#r11) [[R14]](#r14)

## 5.5 First-action value and its conservative adjustment

For horizons \(h\in\{3,5,10\}\), the target changes only the first action and uses M for the remaining \(h-1\) transitions:

\[
\begin{aligned}
V_h(t,a)&=L\!\left(\prod_{j=0}^{h-1}T^M_{t+j},\prod_{j=0}^{h-1}T^{\mathrm{ref}}_{t+j}\right)\\
&\quad-L\!\left(T^a_t\prod_{j=1}^{h-1}T^M_{t+j},\prod_{j=0}^{h-1}T^{\mathrm{ref}}_{t+j}\right).
\end{aligned}
\]

Both products contain exactly h chronological transitions. A positive value means an absolute composite-loss reduction relative to all-M continuation. It is neither an optimal action-value function nor the return of the policy that repeatedly selects new actions. Separate heads predict squared translation, squared rotation, and composite-loss differences. Missing-reference windows have unavailable targets. Failed paths receive composite loss 1.0; component differences require both endpoints to be valid. Two failed paths can therefore yield zero composite value without equivalent valid geometry. [[E26]](#e26) [[E37]](#e37)

Primary ridge regression uses regularization 10 and fits only valid-target rows that pass that action's risk gate; M remains eligible with exactly zero relative value. Comparators include the small boosting model, translation-magnitude bins split at 0.01 and 0.05 m, and historical F-use bins split at 0.25 and 0.75. An unsupported bin backs off to its fitting-population mean; an action with no fitting observations remains unavailable. The value-only comparison fits available targets without the risk-admission restriction. [[E26]](#e26) [[E37]](#e37)

On eligible calibration rows, define the signed residual \(r=\widehat V_h-V_h\). The lower estimate is

\[
\underline V_h=\widehat V_h-
\max\{0,Q^{\mathrm{record}}_{0.8}(r)\}.
\]

The quantile uses all signed residuals before taking its positive part. It is not the quantile after discarding negative residuals. This empirical subtraction is not a guaranteed confidence interval. Actions lacking fitting or calibration support cannot supply an admissible lower estimate and are excluded from constrained dispatch. [[E26]](#e26) [[E37]](#e37)

![](figures/figure_04_horizons.png){width=6.8in}

Figure 4. The first-action value target compares an all-M path with one initial action followed by M for the rest of the horizon. The rolling policy chooses again at every scheduled step and therefore follows a different continuation. Five transitions are illustrated; the experiments use h=3,5,10. Reference endpoint losses are computed offline and are not supplied as future online inputs. [[E17]](#e17) [[E26]](#e26) [[E37]](#e37)

## 5.6 Cost, fallback, and the limits of diagnostic regret

For admitted actions, dispatch uses

\[
s_t(a)=\tfrac12\{\underline V_5(t,a)+\underline V_{10}(t,a)\}
-\lambda\{\bar c_{\mathrm{fit}}(a)-\bar c_{\mathrm{fit}}(M)\}.
\]

Costs are record-balanced fitting averages of incremental geometry work. The tuning candidates \(\lambda=0.0001\) and 0.001 have units of composite loss per second and are ranked by severe count, failure count, mean pair loss, and then lambda. M is always available with score zero; missing or nonpositive alternatives lead to M. This fallback does not guarantee successful pose estimation. Positive exact ties follow declared action order. Temporal smoothing retains the previous action only if it remains admitted, positive, and within \(10^{-6}\) of the winner, so smoothing cannot restore a currently rejected action. [[E27]](#e27) [[E37]](#e37)

The diagnostic decomposition uses immediate pair loss:

\[
\begin{aligned}
R_{\mathrm{gate}}&=\min_{a\in\mathcal A_{\mathrm{allowed}}}L_a-\min_{a\in\mathcal A_{\mathrm{legal}}}L_a,\\
R_{\mathrm{selection}}&=L_{a_{\mathrm{chosen}}}-\min_{a\in\mathcal A_{\mathrm{allowed}}}L_a.
\end{aligned}
\]

These are not horizon-value regrets. The second difference includes the effects of horizon objectives, cost, and smoothing as well as prediction ranking. Consequently, it cannot by itself establish a causal value-model error. Likewise, counts of winner changes after a margin, cost, or smoothing stage describe sequential decision sensitivity, not a complete policy ablation. [[E28]](#e28) [[E37]](#e37)

# 6 Implementation and technical capabilities {#implementation}

## 6.1 Component ownership and interfaces

The implementation separates observation construction, candidate geometry, offline targets, learned decisions, and audit artifacts. This separation permits a candidate transformation to be traced to physical correspondences and a selected action to its permitted inputs, predictions, calibration, and configuration. Reference poses belong to target construction and evaluation; they are excluded from decision-model features. The current experiment evaluates selection over stored candidates and therefore does not establish an integrated live-system execution benchmark. [[E23]](#e23) [[E27]](#e27) [[E30]](#e30) [[E37]](#e37)

Table 6.1. Implementation responsibilities and external numerical functionality.

| Layer | Project-specific implementation | External numerical functionality |
| --- | --- | --- |
| A/B/C contracts | Moment and error-set objectives, nuisance constraints, state copying, utility accounting, functional estimability checks | NumPy/SciPy linear algebra and optimization primitives. |
| RGB-D geometry | Data association and caches, physical-ID sampling schedules, candidate masks, correction branches, failure and cost records | OpenCV ORB, Hamming matching, EPnP, PnP variants, and LM refinement. |
| Risk and value decisions | Feature allowlist, recording folds, preprocessing roles, targets, calibration, admission, costs, fallback, and chronological state | scikit-learn regression, classification, and boosting estimators. |
| Evaluation and portability | Transformation conventions, retained failures and reference gaps, hashes, independent aggregation, release and restore receipts | Standard serialization, test and CI tools; Open3D for separate direct-odometry comparisons. |

This attribution places the contribution in the problem contracts, experimental controls, selection architecture, and auditable implementation. It does not claim a new ORB detector, EPnP solver, generic regression algorithm, or complete mapping system. ORB-SLAM2 and ORB-SLAM3 provide useful reference points for the mapping and integration capabilities outside the present backend's demonstrated scope. [[E33]](#e33) [[E34]](#e34) [[E35]](#e35) [[E36]](#e36) [[E37]](#e37) [[E38]](#e38) [[E39]](#e39) [[E40]](#e40) [[R03]](#r03) [[R12]](#r12) [[R13]](#r13) [[R15]](#r15)

## 6.2 Observation handling and numerical safeguards

The RGB-D backend uses ORB with up to 1,800 features and FAST threshold 15, Hamming two-neighbor matching, a ratio below 0.75, and unique target correspondences. Depth is converted using the scale 5,000 and retained between 0.2 and 6 m. The experimental intrinsics are \(f_x=f_y=525\), \(c_x=319.5\), and \(c_y=239.5\). These configured values describe the evaluated pipeline; they are not a universal calibration for arbitrary cameras. [[E35]](#e35) [[E36]](#e36) [[R02]](#r02)

Explicit scheduling addresses a concrete reproducibility problem: setting a library's global random seed did not sufficiently establish the sampled hypotheses. Stable physical identifiers, declared subset generation, complete hypothesis evaluation, and deterministic tie handling make the scheduled comparisons inspectable. This does not equalize native OpenCV or direct-odometry computation budgets. The initial backend's 120-iteration OpenCV RANSAC, the scheduled baseline, and M's additional 50-iteration refinement are separate configurations. [[E19]](#e19) [[E36]](#e36)

Finite-value, positive-depth, support, rotation, and transformation checks reject invalid geometry. Nuisance estimation checks original constraint residuals after scaling; error-set selection uses declared numerical tolerances for rank and orthogonality. Such checks establish implementation contracts within floating-point arithmetic. They are not interval-arithmetic proofs or evidence that the data-generating assumptions are true. Missing references remain distinct from solver failure, and chronological state is retained across unevaluated transitions. [[E33]](#e33) [[E35]](#e35) [[E36]](#e36) [[E37]](#e37) [[E38]](#e38)

## 6.3 Runtime scope, verification, and portable execution

The locked current environment records CPython 3.11.9, NumPy 2.2.6, SciPy 1.16.3, pandas 2.3.2, scikit-learn 1.9.1, OpenCV 4.10.0, Open3D 0.19.0, and pytest 9.2.0. Earlier experiments recorded Python 3.12.14 on Linux with OpenCV 4.13.0. Environment readback verifies the current dependency combination and compatibility records; it does not retrospectively identify the executable of every original benchmark process. [[E22]](#e22) [[E39]](#e39)

Geometry timing includes the instrumented candidate-generation stages and supports the declared cost term. It omits a complete measurement of context construction, feature preparation, model inference, and integrated execution. The available values therefore cannot establish end-to-end latency, throughput, or production memory requirements. Candidate reuse in offline analysis must also be distinguished from the cost of generating candidates in a deployed system. [[E27]](#e27) [[E37]](#e37)

Recorded tests and independent audits check feature restrictions, fold isolation, deterministic behavior, failure and target handling, saved predictions, action choices, aggregation, and input correspondence. Successful tests and CI establish software consistency for their covered contracts; they do not demonstrate improved SLAM performance or validate uncertainty assumptions. The current development decision remains No-go, and further repeats, new confirmation, local bundle adjustment, and native SLAM integration have not been promoted. [[E29]](#e29) [[E30]](#e30) [[E31]](#e31) [[E42]](#e42)

The portable workspace preserves code history, data, frozen models, results, a Windows x64 runtime, and restore instructions. Same-device restoration and data verification are recorded, while continuation on a different computer remains unverified. Legacy geometry runners do not automatically adopt the relocated data adapter, so a full raw-image rerun must explicitly use the verified paths. Private assets, the numerical dependency lock, and separately preserved imagery remain necessary external conditions for reproduction. [[E31]](#e31) [[E39]](#e39) [[E40]](#e40) [[E41]](#e41)

# 7 Experimental design and evaluation validity {#evaluation}

## 7.1 Questions, comparators, and experimental units

The experiments test different questions. Initial A/B/C studies examine assumptions and mechanisms; later development compares correction strength, hypothesis stability, temporal decisions, and computation. The v10 evaluation tests frozen methods on previously unused recordings. Version 11 diagnoses and models risks and action values using those same recordings as development data. Results across these stages therefore do not form a single controlled version-improvement curve. [[E08]](#e08) [[E15]](#e15) [[E19]](#e19) [[E23]](#e23) [[E29]](#e29)

The v10 sparse methods share immutable 3D points, injected 2D observations, camera intrinsics, and label/sampler seed combinations. N and F share an explicit 48-subset schedule based on physical correspondence IDs; H refines from N's pose and mask. Standard OpenCV methods receive common pair seeds but retain solver-specific sampling and iteration counts. Equal seeds do not imply identical internal hypothesis sets. A calibration search of 82 configurations selected baseline-mask LM as the primary standard comparator, using severe harm, failures, worst-record loss, mean loss, and runtime in that order. Higher blind mean gain from another solver does not change this prespecified comparator. [[E19]](#e19) [[E36]](#e36) [[E48]](#e48)

Open3D color and hybrid odometry use the original registered RGB-D images. The sparse injected bias changes matched target coordinates, not image pixels. Direct odometry is consequently a comparison across method families with different corruption exposure, rather than an ablation on identical corrupted inputs. Its metrics retain that distinction. [[E19]](#e19) [[E47]](#e47) [[E48]](#e48) [[R15]](#r15)

## 7.2 Whole-recording validation and leakage controls

Leave-one-recording-out validation, LORO, has ten outer folds. Each holds out one recording and allocates the remaining nine to five fitting, two calibration, and two tuning recordings. Leave-one-motion-group-out validation, LORGO, has five folds, each holding out two recordings from one motion group and allocating the remaining eight as four fitting, two calibration, and two tuning recordings. Available identifiers are ordered by the SHA-256 bytes of `110101/<ID>`; the first two calibrate, the next two tune, and the remainder fit. Saved fold manifests preserve every assignment. [[E17]](#e17) [[E27]](#e27) [[E37]](#e37)

No window crosses recording boundaries. Overlapping windows remain within the same partition. Preprocessing learns recording-balanced medians, missingness indicators, centers, and scales from fitting data alone. Nine features and nine indicators produce 18 transformed dimensions, clipped to [−8,8]. Infinite values are rejected rather than silently converted into missing observations. Recording-balanced weights assign equal total mass to each participating recording. [[E17]](#e17) [[E37]](#e37)

Allowed predictors describe correspondence support, depth, flow, baseline conditioning, current baseline motion, and previous baseline motion. Recording IDs, physical pair numbers, candidate outcomes, reference poses, future objective availability, and future actions are excluded. A separate historical-use comparator may inspect the preceding eight Balanced actions. Dispatch advances through all 239 scheduled transitions, including reference gaps. These controls address direct computational leakage, while repeated research use still makes the ten recordings development evidence. [[E16]](#e16) [[E17]](#e17) [[E37]](#e37)

## 7.3 Repeats, losses, and aggregation

Version 10 uses label seeds 11, 23, and 37 crossed with sampler seeds 101 and 211. Repeated losses are averaged within each physical pair before harm/severe classification and recording aggregation. The current risk and value study executes only the canonical 11/101 combination. Its two outer validation designs are not independent noise repeats. [[E16]](#e16) [[E19]](#e19) [[E29]](#e29)

Pair and endpoint evaluation use the composite loss defined in Section 4.1, with squared translation in meters and squared principal rotation angle in radians. A failed estimate receives 1.0; unavailable references remain unavailable. Valid losses are not clipped at 1.0, so the failure penalty is not an upper bound. Historical physical-pair summaries classify ordinary harm after averaging repeats, using gain below \(-10^{-12}\). The current selector counts any strictly positive loss increase over N; ordinary-harm rates are therefore not directly interchangeable across these summaries. Severe harm uses \(L(a)>L(N)+0.001\). Current progression compares each method's severe incidence with M, while the event itself remains defined relative to N. [[E19]](#e19) [[E23]](#e23) [[E36]](#e36) [[E37]](#e37)

If \(B_r\) and \(A_r\) are M and selected-policy mean losses for recording \(r\), the report distinguishes

\[
\bar L_A=R^{-1}\sum_r A_r,\qquad
\bar g=R^{-1}\sum_r(B_r-A_r)/B_r,\qquad
g_{\mathrm{mean}}=(\bar L_M-\bar L_A)/\bar L_M.
\]

The mean recording-relative gain \(\bar g\) differs from reduction in the recording-balanced mean loss \(g_{\mathrm{mean}}\). Small recording-specific baseline losses can produce large relative gains. Absolute loss, worst-record performance, negative-record count, failures, and severe events are therefore reported alongside relative gains. [[E27]](#e27) [[E46]](#e46)

Table 7.1. Evaluation quantities and denominators.

| Quantity | Definition or population | Aggregation and limitation |
| --- | --- | --- |
| Pair loss | 2,381 reference-covered transitions per current design | Average within recording, then equally across recordings |
| Failure | Invalid estimate with an available reference | Retained with penalty; separate from nine reference gaps |
| Unsafe admission | Admitted actions that are severe or invalid / all admitted actions | Action opportunities, not selected physical pairs |
| Risk evaluation | 19,048 covered action opportunities per design and model | Eight actions on 2,381 transitions; Brier/ECE summaries pool opportunities |
| Executed-policy endpoint loss | Composed chronological transforms over a reference-covered window | Recording-balanced; failed paths retained |
| Oracle retention | (M loss − selected loss) / (M loss − constrained oracle loss) | Same horizon and aggregation; positive denominator required |
| Value ranking | First action followed by M, among eligible starts | Pooled eligible windows; H5 n=2,341 and H10 n=2,291; distinct from later executed-policy choices |

The 114,720 risk rows, 344,160 value rows, and 76,480 decision rows expand scheduled pairs across designs, models, actions, objectives, or policies. They are not independent environmental samples. [[E30]](#e30)

## 7.4 Horizon objectives and progression criteria

Value targets compare all-M continuation with one initial action followed by M. Actual selected-policy trajectories instead compose the actions dispatched chronologically. The target is therefore not an optimal action-value function or the return of the future learned policy. Translation and rotation contrasts require valid component paths; combined objectives preserve failed paths with loss 1.0. [[E17]](#e17) [[E26]](#e26) [[E37]](#e37)

The progression oracle searches N/M/H/F paths, although current online candidates contain eight actions. It allows valid poses without stepwise severe harm relative to N. H3 and H5 use exact search; H10 uses beam width 64. Reference-covered windows without a feasible path remain in the endpoint objective with penalty 1.0. First-action disagreement statistics instead use feasible-path windows, with denominators 2,241, 2,187, and 2,069. These are smaller than the reference-covered window counts. [[E24]](#e24) [[E37]](#e37)

The nine progression checks require nonnegative gain, no additional failures, and no additional severe events in every recording; worst-record gain strictly above H; no recording contributing more than 50% of summed positive recording-relative gains; strict H5 and H10 improvement over M; and retention of at least 80% of positive constrained-oracle improvement at each horizon. Both outer designs must pass. Current failure of four conditions leaves the full six-repeat study, new confirmatory evaluation, efficiency assessment, local BA, and native SLAM integration ineligible or unexecuted. [[E16]](#e16) [[E29]](#e29)

## 7.5 Statistical interpretation

The v10 analysis uses six recording-level paired differences, 50,000 recording-bootstrap resamples with seed 20261128, percentile limits at 2.5% and 97.5%, an exact \(2^6\) sign-flip permutation test, a two-sided sign test, and Holm adjustment across 34 secondary comparisons. These procedures quantify variation across a small observed recording set. They do not repeat model development, and their interpretation depends on recording independence and the relevant symmetry or exchangeability assumptions. [[E46]](#e46)

Current risk calibration uses a one-sided 95% Wilson estimate with weighted effective count \((\sum w)^2/\sum w^2\). Empty bins receive upper estimate 1. Temporal correlation is not removed by this effective-count calculation. The protocol treats these as descriptive marginal estimates, not guaranteed conditional safety. Similarly, the value margin uses the positive part of the recording-balanced 0.8 quantile of signed overprediction residuals; it is not a guaranteed confidence interval. Current single-repeat development does not supply independent confirmatory uncertainty estimates. [[E17]](#e17) [[E25]](#e25) [[E26]](#e26) [[E37]](#e37)

## 7.6 Timing, memory, and reproducibility scope

The v10 standalone pair time includes input preparation and consumed processing stages, with shared work charged once per method. Model loading, offline scoring, and artifact serialization lie outside that measurement. Sparse and Open3D matrix runs used three and four recording workers, respectively, with numerical-library threads limited to one. Their reported process peak RSS values, 527,699,968 and 208,076,800 bytes, describe the matrix process, not an isolated model or the complete simultaneous worker tree. [[E19]](#e19) [[E48]](#e48)

Current v11 policy cost is a geometry subtotal. It does not measure the complete feature, learned-inference, and I/O path, so it does not establish deployed latency or throughput. Historical CPU model, RAM, and power-state details are absent from the reviewed receipts. The v10 trajectory metric also resets composition after estimation failures or reference gaps, whereas v11 endpoint objectives retain failed reference-covered paths. Their trajectory summaries are different estimands. [[E22]](#e22) [[E27]](#e27) [[E39]](#e39) [[E48]](#e48)

Independent readback reconstructs targets, dispatch, trajectories, selected diagnostics, summaries, and progression decisions from saved forecasts. It does not independently refit the heads or probability calibration. Secondary risk-budget tuning scores and some value statistics remain outside independent numerical rederivation; matching hashes do not validate every numerical field. [[E30]](#e30) [[E31]](#e31)

# 8 Experimental results {#results}

SLAM-ABC establishes that correcting an observation, improving an individual pose, and improving a sequence of poses are different objectives. Controlled experiments demonstrated useful corrections, but stronger comparisons and evaluation on new recordings exposed limitations in reliability and transfer. The current constrained selector reduces mean development loss while introducing severe degradations that its baseline avoids. Its advancement decision is therefore No-go. The evidence below follows this progression and separates measured effects from explanations that require further experiments. [[E08]](#e08) [[E09]](#e09) [[E10]](#e10) [[E11]](#e11) [[E12]](#e12) [[E13]](#e13) [[E14]](#e14) [[E15]](#e15) [[E16]](#e16) [[E17]](#e17) [[E18]](#e18) [[E19]](#e19) [[E27]](#e27) [[E29]](#e29)

## 8.1 Controlled experiments and initial image-based evidence

The initial A experiments examined whether uncertain error estimates could justify corrective actions. In controlled conditions, robust full correction reduced loss by 17.776%, whereas an unpenalized learned correction achieved 62.583%. In an adverse condition, a naive correction increased loss by approximately 81.81%, while the robust rule abstained. On the initial desk recording, the robust rule abstained throughout. These results establish a tradeoff between potential improvement and conservatism; they do not establish useful conditional safety on real images. These A figures were checked against the historical report, rather than independently regenerated in this review. [[E08]](#e08)

The initial B experiments evaluated accuracy-qualified time. In the simulator, the direct policy gained 1.665 s over the native policy, with a reported 95% route-bootstrap interval of [1.306, 2.056] s. Its advantage over the stronger delay-aware heuristic was only 0.133 s, with interval [−0.182, 0.476] s. On the real desk sequence, the original summaries record 4.39999 s of qualified time for the direct policy, 4.19987 s for the risk heuristic, and 0.69996 s for the native policy, within a 19.80438 s recording. The direct policy inserted 40 additional keyframes, compared with 36 for the heuristic. This was one recorded route with immediate activation, not a measurement of an asynchronous production queue. The bootstrap conditioned on a fitted policy and does not include training variability. [[E08]](#e08) [[E09]](#e09)

The initial C experiment directly illustrates the mismatch between correction accuracy and geometric accuracy. Each method contributed 990 rows, consisting of 198 reference-covered transitions and five label seeds on the desk recording. There were no pose-estimation failures in this comparison. Pixel mean squared error evaluates the injected bias component; translation and rotation RMSE evaluate estimated relative poses against the reference. The values in Table 8.1 were recalculated from the original CSV rows. [[E09]](#e09)

Table 8.1. Initial C results under injected bias. Lower values are better. [[E08]](#e08) [[E09]](#e09)

| Method | Pixel MSE, px² | Translation RMSE, m | Rotation RMSE, deg |
| --- | ---: | ---: | ---: |
| No correction | 7.69437764 | 0.01660215 | 0.96500713 |
| Contrast GLS | 0.14682630 | 0.01641805 | 0.87137097 |
| Robust linear | 0.00991437 | 0.01651512 | 0.87417430 |
| Direct noisy-label correction | 2.27505877 | 0.02154446 | 1.07621490 |

Relative to Contrast GLS, Robust linear reduced pixel MSE by 0.13691192 px², or 93.24755%, while increasing translation RMSE by 0.00009707 m, approximately 0.09707 mm. Direct noisy-label correction reduced pixel MSE by 70.4322% relative to no correction, but increased translation RMSE by 29.7691%. Without injected bias, Robust linear also had higher translation RMSE: 0.01645687 m versus 0.01615619 m. These observations motivated explicit zero-intercept behavior and evaluation after geometric estimation. They do not identify the source of natural image errors. [[E09]](#e09)

Subsequent failures refined the research questions. An A evaluation improved mean loss by 4.0425% on teddy while harming seven of 27 selected actions; only two selected cases satisfied the reported set-coverage check. B's checkpoint improvement of 0.450 s later shrank to 0.033 s in whole-route evaluation, including −0.401 s on teddy. A sampler audit also found unchanged poses and inliers across 96,740 groups despite changing the requested global random seed, prompting explicit subset schedules. These historical results are supported by the contemporary reports; their entire underlying execution history was not independently reconstructed here. [[E10]](#e10) [[E11]](#e11) [[E14]](#e14)

## 8.2 Stability, accumulated error, and computation on development recordings

The subsequent comparison used six already observed recordings. The corrected trajectory evaluation contained 1,408 scheduled physical pairs, of which 1,356 had reference coverage. Six methods and six random-seed combinations produced 50,688 rows. Repeats were averaged within each physical pair before classifying harm and severe degradation. These rows therefore represent repeated observations of a small recording set, not independent environments. [[E15]](#e15) [[E45]](#e45)

Table 8.2. Development comparison under the corrected trajectory evaluation, v7. Gain is the mean of recording-specific relative pair-loss reductions against N. Trajectory reductions are equal-weight averages of recording-specific relative RMSE reductions, computed after averaging RMSE over repeats within each recording. [[E15]](#e15) [[E45]](#e45)

| Method | Mean relative pair gain, % | Harm, % | Severe, % | Translation RMSE reduction, % | Rotation RMSE reduction, % |
| --- | ---: | ---: | ---: | ---: | ---: |
| H, hysteresis half correction | 18.19206 | 18.64033 | 0 | 38.03910 | 45.00166 |
| F, full correction | 19.12861 | 26.81203 | 0.49703 | 73.39743 | 78.92343 |
| Balanced | 22.71999 | 20.96118 | 0 | 55.76124 | 63.37150 |
| Gain-oriented | 23.54316 | 23.36654 | 0 | 68.80713 | 75.47256 |

The temporal profiles improved the retrospective average, with Gain-oriented accepting more ordinary harm in exchange for larger gains and lower trajectory error. Zero severe events in this aggregation does not mean every individual repeat was harmless: a subsequent run-level comparison reported a mean severe rate of 0.013947%. The two summaries classify events at different aggregation stages. Segment drift RMSE also does not establish complete SLAM trajectory accuracy. [[E15]](#e15) [[E45]](#e45) [[E07]](#e07)

In a later retrospective leave-one-recording-out evaluation on six recordings, the hurdle intervention policy increased accuracy-qualified time by an average of 0.48316 s relative to the fixed risk heuristic. Four recordings improved and two were unchanged, with five additional interventions and no additional failure seconds. Each recording allowed at most one learned intervention; the two Freiburg2 recordings used their first 120 frames. Qualified time required valid reference-covered estimates within 0.05 m translation error and 5 degrees rotation error. Keyframes became active immediately, so this result measures recorded-route utility rather than asynchronous deployment latency. [[E15]](#e15) [[E34]](#e34) [[E45]](#e45)

Reducing computation proved difficult. The later computation gate preserved 99.82516% of pair gain and 99.17333% and 99.18277% of translation and rotation improvements, but reduced full-correction computations by only 24.79587%, below the 50% requirement. Important-action recall was 91.70752% and regret capture 91.48724%, both below their 95% requirements. Thus, preserving most measured accuracy did not satisfy the recorded efficiency criteria. These were further development results on the same recordings, not fresh confirmation. [[E06]](#e06) [[E45]](#e45)

## 8.3 Frozen evaluation on previously unused recordings

The frozen baseline evaluation separated four calibration recordings from six blind recordings. Its sparse comparison included 17 methods, three label seeds, and two sampler seeds: 146,268 scheduled method-repeat rows from 1,434 physical pairs, of which 1,429 were reference-covered. Calibration selected the primary mask-LM comparator from 82 configurations using a prespecified reliability-first ordering. The subsequently best mean-gain method was not substituted as the primary comparator. [[E19]](#e19) [[E46]](#e46) [[E48]](#e48)

Table 8.3. Selected sparse methods in the frozen blind evaluation, v10. Percentages are recording-equal averages; gain is relative to N. Time is the recorded standalone end-to-end interval per pair. [[E46]](#e46) [[E48]](#e48)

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

The developmental improvement did not transfer uniformly. Balanced improved two recordings and worsened four. Its median gain was −0.81235%; removing the best recording, structure_texture_far at +19.71688%, changed its mean relative gain to −2.57717%. Its recording-equal mean loss increased from N's 0.04658827 to 0.04814651, an absolute increase of 0.00155824 or 3.34470%. Positive mean relative gain and increased mean loss are compatible because averaging ratios differs from taking the ratio of averages. [[E46]](#e46)

Against the same frozen primary mask-LM comparator, Balanced reduced recording-equal mean segment translation RMSE from 0.818403 m to 0.328492 m, a 59.86180% reduction, and rotation RMSE from 29.086102 degrees to 10.401805 degrees, a 64.23789% reduction. These percentages are ratios of recording-equal mean RMSE values, distinct from the mean recording-specific relative reductions in Table C.2. Segment RMSE restarts after failure or missing reference and does not measure full SLAM trajectory accuracy. These improvements coexist with the pair-loss and reliability outcomes above and do not establish overall superiority. [[E46]](#e46) [[E48]](#e48)

Balanced exceeded the primary comparator's mean relative gain by 1.13810 percentage points, below the required two percentage points. The stored 95% bootstrap interval was [−4.11453, +8.86712] percentage points, with exact permutation p=0.96875. Against H, the gain difference was +0.76859 percentage points, interval [−0.00083, +2.30275], p=0.375. Translation and rotation RMSE improvements over H were 0.190622 m and 6.812806 deg; their intervals were [0.005198, 0.386283] m and [1.101389, 14.180931] deg. Both unadjusted p-values were 0.03125, but both became 1.0 under the recorded secondary Holm correction. [[E46]](#e46)

These statistics use 50,000 recording-level bootstrap samples and all 64 sign flips across six paired recordings. They describe uncertainty under recording exchangeability and, for the sign-flip test, the corresponding null symmetry assumption. The secondary correction covered 34 comparisons, excluding the primary comparison. Small recording count and conditioning on the frozen fitted configurations limit inference; favorable unadjusted secondary results do not establish corrected statistical significance. [[E19]](#e19) [[E46]](#e46)

Table 8.4. Comparison across input families in the same frozen evaluation. [[E47]](#e47) [[E48]](#e48)

| Metric | Balanced | Frozen Open3D hybrid |
| --- | ---: | ---: |
| Recording-equal pair loss | 0.04814651 | 0.00616618 |
| Worst recording pair loss | 0.10867975 | 0.02171177 |
| Segment translation RMSE, m | 0.328492 | 0.808609 |
| Segment rotation RMSE, deg | 10.4018 | 19.7060 |
| Time, s/pair | 0.200646 | 1.384854 |
| Recording-equal failure rate, % | 4.33529 | 0 |

Open3D used the original RGB-D inputs; the sparse methods operated on correspondences with post-matching injected bias. This is a comparison across input families, not an ablation on identical observations. Open3D had lower pair loss and no failures, while Balanced had lower reported segment RMSE and shorter runtime. Segments restart after failure or missing reference, which further limits a direct interpretation of segment RMSE. The recorded competitiveness decision was negative; neither method dominates every reported metric. [[E47]](#e47) [[E48]](#e48)

## 8.4 Risk, value, and constrained action selection

The latest evaluation reuses all ten recordings for development. It uses one canonical label/sampler combination, 11/101, rather than the six combinations in the frozen evaluation. There are 2,390 scheduled transitions, 2,381 with reference coverage. Leave-one-recording-out evaluation, LORO, and leave-one-motion-group-out evaluation, LORGO, are alternative partitions of these same data. They are not two independent external validations. [[E16]](#e16) [[E17]](#e17) [[E23]](#e23) [[E27]](#e27)

For valid estimates, pair and endpoint loss combine squared translation error in meters with 0.1 times squared rotation error in radians. A covered estimation failure receives loss 1.0; a missing reference is unscored. Valid loss is not clipped at 1.0. Severe degradation means loss greater than N's loss plus 0.001. These composite losses are not translation RMSE, rotation RMSE, or complete SLAM trajectory error. [[E36]](#e36) [[E37]](#e37)

Table 8.5. Current constrained selection against M, the fixed-mask refinement baseline without correction. Losses are recording-equal; severe and failure entries are transition counts. [[E27]](#e27) [[E29]](#e29)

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

The approximately 0.12% reduction in mean pair loss must remain distinct from the approximately 4% average of recording-specific relative gains. Both selectors worsened sitting_halfsphere and introduced severe degradation despite preserving the baseline's failure count. On the identical current inputs, Balanced had pair loss 0.03801115, 39 severe transitions, and 83 failures, but its H10 loss, 0.10976236, was lower than either learned selector's. A maximum-admissible partial-correction rule achieved pair loss 0.03699955 with zero severe transitions and 81 failures. Learning therefore improved some average losses while sacrificing a reliability property achieved by a simpler rule. [[E27]](#e27)

![](figures/figure_05_records.png){width=6.8in}

Figure 5. Canonical 11/101 development predictions by recording. The left panel shows each recording's relative pair-loss reduction versus M; the right panel counts severe transitions, defined against N. Both designs worsen sitting_halfsphere slightly. M has zero severe transitions, while the selectors have 15 under LORO and 17 under LORGO. The ten recording-specific gains are not the percentage reduction of pooled or recording-balanced mean loss. [[E27]](#e27) [[E29]](#e29)

The eight-action reference-based pair oracle achieved loss 0.03678158 and mean relative gain 13.68426%, with zero severe transitions and 81 failures. It uses unavailable reference information and is not an executable online policy. It measures remaining opportunity within the candidate set, rather than a demonstrated attainable improvement. [[E23]](#e23) [[E24]](#e24) [[E27]](#e27)

![](figures/figure_06_endpoints.png){width=6.8in}

Figure 6. The upper panel compares recording-balanced endpoint loss for M, the two learned selectors, and the constrained four-action oracle. The lower panel divides each selector's improvement over M by the oracle's positive improvement over M. Retention is 30.56/31.12% at H5 and 35.13/37.52% at H10 for LORO/LORGO, below the required 80%. The H10 oracle is a width-64 beam approximation; H5 is exact. [[E24]](#e24) [[E27]](#e27) [[E29]](#e29) [[E37]](#e37)

Table 8.6. Risk evaluation. Each design and model has 19,048 scored action opportunities, including 142 severe positives. Unsafe means severe or invalid; its denominator is admitted action opportunities, not selected transitions. [[E25]](#e25)

| Design | Model | Severe Brier | Severe ECE | Severe rejection recall, % | Unsafe / admitted, % |
| --- | --- | ---: | ---: | ---: | ---: |
| LORO | Logistic, primary | 0.006411 | 0.002291 | 61.26761 | 55 / 17,747 = 0.30991 |
| LORO | Histogram boosting | 0.006854 | 0.002628 | 70.42254 | 42 / 17,598 = 0.23866 |
| LORO | Threshold score | 0.007897 | 0.004874 | 66.90141 | 47 / 17,560 = 0.26765 |
| LORGO | Logistic, primary | 0.006415 | 0.001774 | 61.97183 | 54 / 17,423 = 0.30994 |
| LORGO | Histogram boosting | 0.006913 | 0.003113 | 71.83099 | 40 / 17,486 = 0.22875 |
| LORGO | Threshold score | 0.007769 | 0.005241 | 74.64789 | 36 / 17,339 = 0.20762 |

Small probability errors coexist with incomplete rejection of rare severe events. Logistic calibration had lower overall Brier error but rejected fewer severe opportunities than the alternatives. Its 55 and 54 unsafe admissions are different quantities from the final selectors' 15 and 17 severe transitions. The primary model was prespecified; replacing it based on this table would require a new controlled comparison. [[E17]](#e17) [[E25]](#e25)

The value target evaluates one candidate action followed by M, rather than a policy that chooses again at every subsequent step. Table 8.7 pools eligible windows, whereas Table 8.5 averages recording-specific rolling-policy losses. Their numerical values must not be treated as interchangeable estimates of the same objective. [[E26]](#e26) [[E37]](#e37)

Table 8.7. Realized endpoint loss after choosing by each value estimator. Each row uses 2,341 H5 windows or 2,291 H10 windows; lower is better. [[E26]](#e26)

| Design and horizon | Ridge | Histogram boosting | Motion-bin comparator | Historical Full-use comparator |
| --- | ---: | ---: | ---: | ---: |
| LORO H5 | 0.07344421 | 0.07345348 | 0.07339170 | 0.07339689 |
| LORO H10 | 0.11144683 | 0.11140814 | 0.11140796 | 0.11137596 |
| LORGO H5 | 0.07345642 | 0.07345064 | 0.07339681 | 0.07340551 |
| LORGO H10 | 0.11146677 | 0.11142422 | 0.11139060 | 0.11137510 |

The regressors did not consistently outperform the simple comparators. At 2,160 informative LORO H5 starts, best-action accuracy was 39.81% for ridge, 44.07% for boosting, 46.48% for the motion bins, and 46.53% for historical Full-use bins. Informative starts require at least two eligible scored choices with differing realized values; ties for best count as correct. This evaluation is more discriminating than accuracy inflated by starts where every action has the same target. [[E26]](#e26) [[E28]](#e28)

![](figures/figure_07_diagnostics.png){width=6.8in}

Figure 7. Risk probability error and severe rejection measure different properties. Logistic has the smallest severe Brier score while rejecting fewer severe opportunities than the comparison models. The lower panel decomposes immediate pair-loss opportunity into admission and selection gaps for the final constrained policy. These recording-balanced regrets are descriptive: the policy also optimizes horizon value, cost, and temporal retention, so selection regret is not a causal estimate of value-model error. [[E25]](#e25) [[E28]](#e28) [[E37]](#e37)

## 8.5 Traceable cases: admission failure and horizon-dependent benefit

In walking_halfsphere, pair 157, both selectors chose P100. The input had 23 correspondences, median depth 2.541 m, median flow 17.663739 px, and 20 baseline inliers. P100 kept N's inlier mask and inherited its hypothesis identifier, yet increased loss from 0.13092685 to 0.13325268, exceeding the severe threshold by producing a 0.00232584 increase. Translation error rose from 0.35844911 to 0.36170597 m, while rotation error decreased slightly from 0.15623971 to 0.15561089 rad. This was a valid but worse pose, not an estimation failure. [[E23]](#e23) [[E27]](#e27) [[E28]](#e28)

The LORO calibration records were structure_texture_far and sitting_xyz, with 476 reference-covered transitions. Their severe labels were all zero for N, M, the partial corrections, and F; H had one event. For single-class calibration, the implemented smoothing rule produced the constant probability 0.5/477 = 0.001048218. The partial corrections' severe and invalid upper estimates, approximately 0.00565179 and 0.00568743, passed the 0.02 budget, although P50, P75, and P100 were severe at the held-out transition. This traces the low probability to an executed calibration mechanism; it does not prove that changing the mechanism would improve the complete policy. [[E23]](#e23) [[E25]](#e25) [[E37]](#e37)

P100's predicted mean lower value across H5/H10 was 0.002000887, but both realized first-action values were zero. Baseline action M failed at subsequent pair 160. That failure lay within both reference-covered windows, making both the all-M and candidate-first endpoint losses 1.0. The positive predicted benefit was therefore incorrect for these windows. [[E23]](#e23) [[E26]](#e26) [[E28]](#e28)

In nostructure_texture_far, pair 227, both selectors chose H from an input with 47 correspondences, median depth 2.744 m, and median flow 7.033173 px. H reduced immediate loss from 0.01854106 to 0.00876734, an absolute reduction of 0.00977372 or 52.71393%. Its LORO severe upper estimate, 0.07414644, passed the 0.1 budget; P100 and F were rejected. [[E23]](#e23) [[E25]](#e25) [[E27]](#e27)

The longer outcome depended on horizon. H followed by M improved the H5 endpoint from 0.04256265 to 0.02691602, giving value +0.01564663. At H10 it worsened the endpoint from 0.03418843 to 0.04921823, giving value −0.01502980. Positive predicted lower values at both horizons did not capture this reversal. This case demonstrates immediate improvement, not uniformly improved accumulated motion. Both cases are recoverable by recording, pair, design, action, and horizon from the candidate, prediction, and decision artifacts. [[E23]](#e23) [[E25]](#e25) [[E26]](#e26) [[E27]](#e27) [[E28]](#e28)

![](figures/figure_08_cases.png){width=6.8in}

Figure 8. Two traceable canonical development cases. In walking_halfsphere pair 157, P100 retains a valid pose and the original inlier mask, with an inherited hypothesis identifier, but has greater immediate loss than M and is labelled severe relative to N. In nostructure_texture_far pair 227, H improves immediate pair loss and the H5 first-action endpoint, but worsens H10. The horizon comparisons use one H action followed by M, not the subsequent rolling selector. No source image is reproduced. [[E23]](#e23) [[E25]](#e25) [[E26]](#e26) [[E27]](#e27) [[E28]](#e28)

# 9 Interpretation validation status and limitations {#interpretation}

## 9.1 Advancement criteria and the current decision

Both validation designs failed four of the nine recorded development requirements. Table 9.1 reports the complete decision, including criteria that passed. All requirements are conjunctive; favorable average loss cannot compensate for a failed reliability condition. [[E16]](#e16) [[E17]](#e17) [[E18]](#e18) [[E29]](#e29)

Table 9.1. Recorded development advancement criteria. [[E27]](#e27) [[E29]](#e29)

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

Retention is the selected policy's improvement over M divided by the reference oracle's improvement over M. It is not the percentage reduction in trajectory loss. The advancement oracle uses four actions, N/M/H/F, with valid, non-severe steps. H5 search is exact; H10 uses beam width 64. Its losses are 0.07155690 and 0.10627771. These are not exact optima over every path of the selector's eight-action space. Gain concentration likewise measures shares of summed positive recording-relative gains, not shares of absolute loss reduction. [[E24]](#e24) [[E29]](#e29) [[E37]](#e37)

## 9.2 What the diagnostics establish

Two measurable losses of opportunity remain. Restricting the eight legal actions to the admitted set increases immediate pair loss by 0.000102418 under LORO and 0.000107323 under LORGO. Choosing within that set adds 0.000093134 and 0.000089440 relative to its reference-based minimum. These are recording-equal descriptive regrets. Because the deployed choice considers horizon value, cost, and temporal smoothing, the second quantity does not isolate a causal error in the value model. It supports separately investigating admission and selection, rather than attributing every missed pair improvement to regression. [[E28]](#e28) [[E37]](#e37)

Sequential selection differences provide another diagnostic. With predictions fixed, residual adjustment changes the preferred action at 1,369 LORO and 1,580 LORGO transitions; the cost stage changes 808 and 765; smoothing changes 22 and nine. These counts compare adjacent stages. They are not final-policy ablations, retraining effects, or measured benefits from removing a component. [[E28]](#e28)

The earlier rule-based diagnosis found a selection gap approximately 25.6 times the gap between legal candidates and candidates corrected using the true injected bias. That observation redirected attention toward decisions downstream of correction. It remains specific to those candidate sets and that rule. It neither estimates the gain from a future selector nor establishes that correction quality is irrelevant. [[E23]](#e23) [[E24]](#e24)

## 9.3 Validation status and claim boundaries

Table 9.2. What has been verified and what remains unestablished. [[E16]](#e16) [[E29]](#e29) [[E30]](#e30) [[E31]](#e31) [[E41]](#e41) [[E42]](#e42)

| Evidence layer | Established scope | Remaining boundary |
| --- | --- | --- |
| Implementation and stored-result audit | Code contracts, saved predictions, decisions, aggregates, hashes, and advancement decisions were checked | Consistency is not independent scientific replication |
| Frozen recording evaluation | Fixed comparison and recording-level statistics on the originally blind recordings | Those recordings subsequently became development data |
| Current algorithm evaluation | Canonical development run under recording and motion-group partitions | Full planned repetition and fresh confirmation not executed |
| Software tests and CI | Recorded tests and current CI completed successfully | Software checks do not establish estimation accuracy or field safety |
| Portable workspace | Restoration and data access checked on the current device | Execution on another physical computer unverified |
| Integrated SLAM | Standalone experimental components and evaluation pipeline available | Local bundle adjustment, native SLAM integration, and deployment validation unexecuted |

The full-repeat stage remains ineligible; the subsequent confirmation record reports zero archives searched, zero recordings sealed, and zero runs. Downstream integration also remains unexecuted. These states implement the recorded development decision, rather than indicating that confirmation or integration succeeded but was omitted from presentation. [[E29]](#e29)

## 9.4 Statistical, measurement, and generalization limits

The current learned-model evaluation has one canonical seed combination, overlapping temporal windows, correlated actions from each transition, and only ten reused recordings. Its stored predictions are numerous, but neither prediction count nor window count is an independent sample size. There is no completed six-combination current repetition or fresh external interval supporting the latest mean gains. Earlier frozen-evaluation confidence intervals cannot be transferred to this development result. [[E16]](#e16) [[E17]](#e17) [[E23]](#e23) [[E25]](#e25) [[E26]](#e26) [[E27]](#e27) [[E28]](#e28) [[E29]](#e29)

Calibration also has limited independent support. Each fold uses two calibration recordings. Single-class outcomes may yield constant probabilities, as the traced failure demonstrates. Binned Wilson upper estimates use z=1.6448536269514722, but temporal dependence and few independent recordings prevent interpreting those estimates as a demonstrated conditional safety guarantee. The rare-event rejection results should accompany probability-error metrics. [[E17]](#e17) [[E25]](#e25) [[E37]](#e37)

Failure treatment affects interpretation. Valid loss is unbounded: a stored walking_rpy candidate at pair 46 has loss 1.69185644, exceeding the failure penalty of 1.0. This establishes a property of the objective, not proof that it caused a particular selection failure. Missing-reference transitions remain in the causal schedule but are excluded from scoring; the nine current coverage gaps must not be merged with the 81 estimation failures. [[E23]](#e23) [[E36]](#e36) [[E37]](#e37)

Finally, runtime evidence has limited scope. The latest geometry subtotals exclude a verified complete budget for feature construction, model inference, and input/output, so they do not establish operational frame rate. Earlier recorded process-memory snapshots are not complete worker-tree peaks or a current model-memory benchmark. Controlled post-matching bias, sparse front-end estimation, and segment-based evaluation also leave natural observation errors, long-duration operation, complete mapping, and recovery under real deployment conditions unvalidated. The supported achievement is an auditable experimental system with measured opportunities and explicit failure conditions. Algorithmic improvement and system integration remain separate tasks subject to the recorded advancement requirements. [[E03]](#e03) [[E22]](#e22) [[E27]](#e27) [[E29]](#e29) [[E40]](#e40) [[E48]](#e48)

# 10 Further development and extension {#future}

## 10.1 Improve admission and selection through separate controlled comparisons

The immediate research priority follows from two observations: harmful actions still pass admission, and the selected action often differs from the best immediate-pair action among admitted candidates. These observations identify two places to investigate; they do not establish that either has a single cause. In particular, the second diagnostic includes deliberate tradeoffs for future endpoint value, cost, and smoothing. Treating all of it as regression error would optimize the wrong target. [[E25]](#e25) [[E26]](#e26) [[E28]](#e28)

The preserved next-experiment protocol therefore separates changes to admission from changes to action ranking. Grouped risk modeling and prediction of upper loss increases are proposed for admission. A preference objective with a numerical-value anchor is proposed for ranking. The ranking comparison includes a point-value control using the same model and training population so that a change in objective can be separated from a change in available training rows. The existing candidate pool, recording folds, input restrictions, failure convention, and baseline comparisons remain fixed for the development comparison. [[E43]](#e43)

Table 10.1. Planned controlled comparisons. These are recorded or explicitly identified proposals, not completed improvements.

| Comparison | Changed element | Purpose and required evidence |
| --- | --- | --- |
| Admission only | Risk grouping or upper-loss estimate | Reduce admitted degradation while retaining useful actions; evaluate every existing requirement |
| Ranking only | Preference objective plus value anchor | Improve ordering under the existing gate; compare with a matched point-value control |
| Combined method | Admission and ranking | Measure interaction without attributing the full change to one component |
| Matched population control | Same model and data, point-value objective | Separate the training-population effect from the ranking-objective effect |
| Cost and smoothing analysis | Cost, residual margin, temporal persistence | Distinguish fixed-prediction sensitivity from complete policy reevaluation |

The protocol limits the planned study to at most 210 new fits, four hours of wall time, 4 GiB of memory, and one numerical worker. These are planned resource constraints, not observed runtime or memory results. The criterion for success remains the existing set of nine conditions in both outer designs, rather than an isolated improvement in Brier score, mean pair gain, or one horizon. [[E29]](#e29) [[E43]](#e43)

## 10.2 Revisit uncertainty and objective alignment

The current gate accepts actions whose descriptive risk upper estimates fall below positive budgets. The empirical progression criterion, however, permits no increase over M's zero severe events. A small predicted event probability does not logically imply zero realized events. This difference does not by itself diagnose the current failures, but it explains why probability calibration and progression must be evaluated separately. The recorded single-class calibration example further motivates analysis at the recording and action level rather than reliance on an overall probability score. [[E17]](#e17) [[E25]](#e25) [[E28]](#e28) [[E29]](#e29)

Two additional sensitivity analyses arise from the metric definitions. First, the valid-pose loss is unbounded while a failed estimate receives a fixed penalty of 1.0. Stored valid estimates above 1.0 show that the failure penalty is not the largest possible outcome. A separate analysis should determine whether and where alternative penalties or clipping rules change candidate ranking, oracle comparisons, and policy decisions. It should preserve the original reported results and label any changed objective as a new evaluation contract. No improvement from such a change is currently established. [[E23]](#e23) [[E36]](#e36) [[E37]](#e37)

Second, a fixed number of selected transitions corresponds to different elapsed times across recordings. Evaluating fixed-time horizons, or stratifying by actual elapsed time, could clarify whether performance differences reflect control behavior or temporal sampling. Window membership, reference availability, and the treatment of failures would have to be specified before comparing results. This is a proposed analysis, not an unreported completed experiment. [[E23]](#e23) [[E38]](#e38)

## 10.3 Reproduction and complete computational measurement

A separate refitting exercise should reproduce preprocessing, risk models, probability calibration, budgets, value models, residual adjustments, and final tuning from the frozen source and inputs. It should write new outputs and compare predictions, decisions, summaries, and advancement results under declared numerical tolerances. Recomputing summaries from saved predictions provides a useful integrity check but cannot substitute for this task. [[E30]](#e30) [[E31]](#e31)

Computational measurement should include the complete feature-extraction, candidate-generation, learned-inference, selection, and I/O path. Hardware, worker count, numerical threads, warmup, batch configuration, and input scale should be recorded. Latency distributions, throughput, and the memory of the complete worker tree should be distinguished from geometry subtotals and parent-process RSS. The current results support neither a complete real-time claim nor a measured scaling law. [[E22]](#e22) [[E27]](#e27) [[E39]](#e39) [[E48]](#e48)

The portable workspace can support this work after an offline environment rebuild. A second physical computer remains a useful validation target. Matching archive, model, and source hashes establishes that the intended material was restored; execution and numerical comparison establish a different property. The report keeps those checks separate. [[E40]](#e40) [[E41]](#e41)

## 10.4 Confirmation and full SLAM integration

The current ten recordings have all contributed to development. Further algorithm selection on them cannot create a new independent confirmation set. Under the recorded progression plan, both canonical validation designs must pass before running the original six label/sampler combinations. The method, fitted model, and evaluation contract must then be frozen before acquiring and sealing previously unused confirmatory recordings. The available evidence does not support inventing a required sample count or a promised effect size; these depend on the actual recording inventory and variability. [[E16]](#e16) [[E29]](#e29) [[E43]](#e43)

Expansion to natural feature bias requires more than varying the injected strength. It requires a defensible observation or anchor model that can identify the desired correction without assuming the true bias is known. New cameras, scenes, dynamic content, and low-texture conditions would test additional distribution shifts. Acquisition readiness filters and exclusions must be reported because they define which operating conditions were evaluated. [[E09]](#e09) [[E21]](#e21) [[E35]](#e35) [[E38]](#e38)

Local bundle adjustment and native SLAM integration are later stages. Integration should evaluate tracking continuity, local optimization, map consistency, relocalization, loop handling, complete trajectories, and runtime under the target system's own contracts. Those outcomes cannot be inferred from pairwise geometry or segment-reset RMSE. The existing downstream plan treats local bundle adjustment and native SLAM as tasks with unmet prerequisites, not as completed features. [[E03]](#e03) [[E29]](#e29) [[R12]](#r12) [[R13]](#r13)

## 10.5 Priority and completion evidence

Table 10.2. Evidence-driven work priorities.

| Priority | Work item | Evidence of completion |
| --- | --- | --- |
| First | Admission and ranking comparison | Frozen development comparison with all nine conditions reported in both designs |
| First | Independent refitting | New prediction and selection outputs reconciled with declared tolerances |
| Next | Metric and elapsed-time sensitivity | Separate analyses retaining the original evaluation contract and results |
| Next | Complete runtime and memory | Hardware-identified measurements with consistent comparator accounting |
| Conditional | Full six-repeat evaluation | Canonical prerequisites passed, all prescribed combinations executed |
| Conditional | New confirmatory recordings | Unused data sealed after method freeze and evaluated once under the contract |
| Later | Natural bias and broader environments | Identifiable labeling or anchor design, documented coverage and exclusions |
| Later | Bundle adjustment and native SLAM | Prerequisite evaluation passed and system-level measurements completed |
| Reproducibility | Another physical computer | Offline restore, input verification, execution, and comparison on identified hardware |

The proposed direction is expected to clarify or address observed bottlenecks. Its success remains an empirical question. A negative result would still be informative if it identifies whether available candidates, observable features, the target definition, or the admission and selection rule limits performance.

# 11 Conclusions {#conclusions}

SLAM-ABC Reliability implements a connected set of models and experiments for examining reliability in visual pose correction and intervention. A makes the interpretation of pose recovery depend on explicit moment or error-set assumptions. B defines intervention effects through paired state evolution, a common continuation policy, and a common evaluation endpoint. C separates reference nuisance from identifiable correction and evaluates the downstream consequence of applying that correction. The current candidate and learned-selection system extends this work by separating risk admission, first-action value, cost, fallback, and chronological execution. [[E08]](#e08) [[E33]](#e33) [[E34]](#e34) [[E35]](#e35) [[E37]](#e37)

The project has achieved substantial implementation and evaluation infrastructure. It preserves alternative candidate estimates, explicit sampling identities, missing-reference cases, failed estimates, model coefficients, input hashes, prediction records, selected actions, summaries, and advancement decisions. It also records important negative results instead of allowing a favorable intermediate objective to stand in for the final objective. The trace from original correction coefficients to the current frozen models is verified for all five preserved seeds. [[E09]](#e09) [[E23]](#e23) [[E27]](#e27) [[E30]](#e30) [[E32]](#e32) [[E49]](#e49)

Performance evidence is more limited. Development profiles produced useful gains on already observed recordings, but the frozen comparison on new recordings did not establish the required advantage over the primary sparse baseline. The current selector improves recording-equal mean pair and endpoint loss slightly, while introducing severe degradations and failing to recover the required fraction of constrained-oracle improvement. Both current designs fail four of nine progression conditions. These results answer the original reliability objective directly: the present implementation can measure and diagnose the tradeoffs, but it has not yet achieved the required nondegradation and risk behavior. [[E27]](#e27) [[E29]](#e29) [[E45]](#e45) [[E46]](#e46) [[E48]](#e48)

The supported scientific findings are the demonstrated separation among observation accuracy, relative-pose accuracy, accumulated endpoint error, intervention utility, and empirical risk. The evidence does not establish universal superiority, distribution-free conditional safety, natural-bias correction, or complete SLAM deployment performance. Regression tests, output audits, and portable restoration support software and evidence integrity; they do not replace independent refitting or new-environment evaluation. [[E02]](#e02) [[E03]](#e03) [[E30]](#e30) [[E31]](#e31) [[E40]](#e40) [[E41]](#e41)

Further development is most directly justified by the remaining admission and selection problems, followed by independent refitting, full computational measurement, prescribed repeated evaluation, and unused confirmatory recordings. System integration becomes a subsequent validation problem with its own metrics. The current checkpoint is therefore a reproducible research foundation with explicit remaining conditions, rather than a completed demonstration of reliable end-to-end SLAM improvement.

# References and project evidence {#references}

## Primary research and official documentation

External references establish scientific context, dataset conventions, or API definitions. Their reported performance is not presented as a reproduced project result. Access and evidence cutoff: 30 November 2026.

### R01 {#r01}

[TUM RGB-D benchmark official dataset documentation](https://cvg.cit.tum.de/data/datasets/rgbd-dataset)

### R02 {#r02}

[TUM RGB-D benchmark file formats](https://cvg.cit.tum.de/data/datasets/rgbd-dataset/file_formats)

### R03 {#r03}

[OpenCV 4.10.0 Perspective-n-Point pose computation](https://docs.opencv.org/4.10.0/d5/d1f/calib3d_solvePnP.html)

### R04 {#r04}

[Rabiee S and Biswas J. IV-SLAM: Introspective Vision for Simultaneous Localization and Mapping. Proceedings of CoRL, PMLR 155, 2021, pp. 1100–1109.](https://proceedings.mlr.press/v155/rabiee21a.html)

### R05 {#r05}

[De Maio A and Lacroix S. Simultaneously Learning Corrections and Error Models for Geometry-based Visual Odometry Methods. 2020. arXiv:2007.14943.](https://arxiv.org/abs/2007.14943)

### R06 {#r06}

[Messikommer N, Cioffi G, Gehrig M and Scaramuzza D. Reinforcement Learning Meets Visual Odometry. ECCV, 2024. arXiv:2407.15626.](https://arxiv.org/abs/2407.15626)

### R07 {#r07}

[Hu Y and Leus G. On a unified framework for linear nuisance parameters. EURASIP Journal on Advances in Signal Processing, 2017, article 4.](https://link.springer.com/article/10.1186/s13634-016-0438-8)

### R08 {#r08}

[El Ghaoui L and Lebret H. Robust Solutions to Least-Squares Problems with Uncertain Data. SIAM Journal on Matrix Analysis and Applications, 1997.](https://epubs.siam.org/doi/10.1137/S0895479896298130)

### R09 {#r09}

[Barath D, Cavalli L and Pollefeys M. Learning To Find Good Models in RANSAC. CVPR, 2022.](https://openaccess.thecvf.com/content/CVPR2022/html/Barath_Learning_To_Find_Good_Models_in_RANSAC_CVPR_2022_paper.html)

### R10 {#r10}

[Parikh N and Boyd S. Proximal Algorithms. 2014.](https://web.stanford.edu/~boyd/papers/prox_algs.html)

### R11 {#r11}

[Angelopoulos A N, Bates S, Candès E J, Jordan M I and Lei L. Learn then Test: Calibrating Predictive Algorithms to Achieve Risk Control. arXiv:2110.01052.](https://arxiv.org/abs/2110.01052)

### R12 {#r12}

[Mur-Artal R and Tardós J D. ORB-SLAM2: an Open-Source SLAM System for Monocular, Stereo and RGB-D Cameras. arXiv:1610.06475.](https://arxiv.org/abs/1610.06475)

### R13 {#r13}

[Campos C et al. ORB-SLAM3: An Accurate Open-Source Library for Visual, Visual-Inertial and Multi-Map SLAM. arXiv:2007.11898.](https://arxiv.org/abs/2007.11898)

### R14 {#r14}

[Maurer A and Pontil M. Empirical Bernstein Bounds and Sample Variance Penalization. 2009. arXiv:0907.3740.](https://arxiv.org/abs/0907.3740)

### R15 {#r15}

[Open3D 0.19.0 RGBD odometry official documentation](https://www.open3d.org/docs/0.19.0/tutorial/pipelines/rgbd_odometry.html)

## Project evidence register

Repository links are pinned to a0db363bc224c85f5f11264005bf0d9595554b61 unless a release or CI run is named. Historical evidence E08–E15 is included under evidence/historical/ in the report package, with filenames and hashes recorded in source/evidence_registry.json. Its links identify report publication reports-v0.11.0-2026-11-30. Other repository and archive access is required where applicable.

### E01 Project overview {#e01}

README.md establishes project scope and the current entry points.

[Source](https://github.com/ReviveCoding/slam-abc-reliability/blob/a0db363bc224c85f5f11264005bf0d9595554b61/README.md)

### E02 Claim ledger {#e02}

CLAIM_LEDGER.md records the supported scope of implementation and performance claims.

[Source](https://github.com/ReviveCoding/slam-abc-reliability/blob/a0db363bc224c85f5f11264005bf0d9595554b61/CLAIM_LEDGER.md)

### E03 Known limitations {#e03}

KNOWN_LIMITATIONS.md records unvalidated functionality and evaluation limits.

[Source](https://github.com/ReviveCoding/slam-abc-reliability/blob/a0db363bc224c85f5f11264005bf0d9595554b61/KNOWN_LIMITATIONS.md)

### E04 Current development analysis {#e04}

SLAM_ABC_v11_Analysis_KO.md summarizes the current risk, value, selection, and advancement results.

[Source](https://github.com/ReviveCoding/slam-abc-reliability/blob/a0db363bc224c85f5f11264005bf0d9595554b61/SLAM_ABC_v11_Analysis_KO.md)

### E05 Frozen baseline evaluation analysis {#e05}

SLAM_ABC_v10_Analysis_KO.md reports calibration-selected sparse and direct RGB-D comparisons on the sealed recordings.

[Source](https://github.com/ReviveCoding/slam-abc-reliability/blob/a0db363bc224c85f5f11264005bf0d9595554b61/SLAM_ABC_v10_Analysis_KO.md)

### E06 Computation-selection development analysis {#e06}

SLAM_ABC_v9_Analysis_KO.md reports the computation gate and fidelity requirements.

[Source](https://github.com/ReviveCoding/slam-abc-reliability/blob/a0db363bc224c85f5f11264005bf0d9595554b61/SLAM_ABC_v9_Analysis_KO.md)

### E07 Repeated profile evaluation {#e07}

SLAM_ABC_v8_Analysis_KO.md reports profile repetition and aggregation differences.

[Source](https://github.com/ReviveCoding/slam-abc-reliability/blob/a0db363bc224c85f5f11264005bf0d9595554b61/SLAM_ABC_v8_Analysis_KO.md)

### E08 Initial experiment report {#e08}

SLAM_ABC_Initial_Experiment_Report.md describes the original A, B, and C models and experiments.

[Source](https://github.com/ReviveCoding/slam-abc-reliability/blob/reports-v0.11.0-2026-11-30/docs/reports/evidence/historical/SLAM_ABC_Initial_Experiment_Report.md)

### E09 Initial implementation and experiment archive {#e09}

SLAM_ABC_Implementation_and_Experiments.zip contains original code, CSV outputs, and model JSON under slam_reliability_pilot/.

[Source](https://github.com/ReviveCoding/slam-abc-reliability/blob/reports-v0.11.0-2026-11-30/docs/reports/evidence/historical/SLAM_ABC_Implementation_and_Experiments.zip)

### E10 Additional-recording evaluation {#e10}

SLAM_ABC_v2_Analysis_KO.md records new-recording results, conservative policy selection, and the random-sampler audit.

[Source](https://github.com/ReviveCoding/slam-abc-reliability/blob/reports-v0.11.0-2026-11-30/docs/reports/evidence/historical/SLAM_ABC_v2_Analysis_KO.md)

### E11 Error-set and functional-estimation analysis {#e11}

SLAM_ABC_v3_Analysis_KO.md records geometric error sets, functional correction, and explicit correspondence schedules.

[Source](https://github.com/ReviveCoding/slam-abc-reliability/blob/reports-v0.11.0-2026-11-30/docs/reports/evidence/historical/SLAM_ABC_v3_Analysis_KO.md)

### E12 Targeted retrospective analysis {#e12}

SLAM_ABC_v4_Targeted_Analysis_KO.md records retrospective residual and hypothesis-admission investigations.

[Source](https://github.com/ReviveCoding/slam-abc-reliability/blob/reports-v0.11.0-2026-11-30/docs/reports/evidence/historical/SLAM_ABC_v4_Targeted_Analysis_KO.md)

### E13 Branch-preserving correction and selection {#e13}

SLAM_ABC_v5_Analysis_KO.md records hysteresis correction, learned selection, and execution limits.

[Source](https://github.com/ReviveCoding/slam-abc-reliability/blob/reports-v0.11.0-2026-11-30/docs/reports/evidence/historical/SLAM_ABC_v5_Analysis_KO.md)

### E14 Scale and temporal development experiments {#e14}

SLAM_ABC_v6_Analysis_KO.md records adaptive weighting, whole-route evaluation, and the pair/trajectory tradeoff.

[Source](https://github.com/ReviveCoding/slam-abc-reliability/blob/reports-v0.11.0-2026-11-30/docs/reports/evidence/historical/SLAM_ABC_v6_Analysis_KO.md)

### E15 Trajectory and temporal-profile analysis {#e15}

SLAM_ABC_v7_Analysis_KO.md records temporal profiles, corrected trajectory handling, and historical development results.

[Source](https://github.com/ReviveCoding/slam-abc-reliability/blob/reports-v0.11.0-2026-11-30/docs/reports/evidence/historical/SLAM_ABC_v7_Analysis_KO.md)

### E16 Current development protocol {#e16}

protocol_v11.json fixes the development role, canonical seeds, inputs, and progression criteria.

[Source](https://github.com/ReviveCoding/slam-abc-reliability/blob/a0db363bc224c85f5f11264005bf0d9595554b61/protocol_v11.json)

### E17 Risk and value learning protocol {#e17}

docs/V11_HEAD_PROTOCOL.md specifies partitions, allowed inputs, fitting, calibration, tuning, and dispatch before fitting.

[Source](https://github.com/ReviveCoding/slam-abc-reliability/blob/a0db363bc224c85f5f11264005bf0d9595554b61/docs/V11_HEAD_PROTOCOL.md)

### E18 Candidate and diagnostic protocol {#e18}

docs/V11_VALIDITY_RISK_VALUE_PROTOCOL.md specifies candidate expansion, diagnostics, oracle paths, and development evaluation.

[Source](https://github.com/ReviveCoding/slam-abc-reliability/blob/a0db363bc224c85f5f11264005bf0d9595554b61/docs/V11_VALIDITY_RISK_VALUE_PROTOCOL.md)

### E19 Frozen baseline protocol {#e19}

docs/V10_BASELINE_PROTOCOL.md specifies acquisition readiness, calibration/blind roles, baseline selection, timing, and progression.

[Source](https://github.com/ReviveCoding/slam-abc-reliability/blob/a0db363bc224c85f5f11264005bf0d9595554b61/docs/V10_BASELINE_PROTOCOL.md)

### E20 Sealed recording split {#e20}

results/v10_baselines/split/manifest.json is preserved locally and in the private release assets rather than as a Git blob. It identifies records, roles, archive/subset/content hashes, and readiness. Its digest is in Appendix D.

[Source](https://github.com/ReviveCoding/slam-abc-reliability/releases/tag/v0.10.0-alpha.1)

### E21 Acquisition and readiness receipt {#e21}

results/v10_baselines/data/ACQUISITION_AND_READINESS_RECEIPT.json links acquisition, exclusions, and the sealed split. SOURCE_SPLIT_AMENDMENT_001.json and SOURCE_SPLIT_AMENDMENT_002.json are under the external data root E:/SLAM-ABC/data/SLAM_ABC_v10/.

[Source](https://github.com/ReviveCoding/slam-abc-reliability/blob/a0db363bc224c85f5f11264005bf0d9595554b61/results/v10_baselines/data/ACQUISITION_AND_READINESS_RECEIPT.json)

### E22 Environment evidence {#e22}

provenance/environment.json identifies the initial environment. results/v10_baselines/data/V10_ENVIRONMENT_VALIDATION.json is a local/private-release record of exact-lock readback and registry compatibility, with a stated limit on historical process provenance.

[Source](https://github.com/ReviveCoding/slam-abc-reliability/tree/a0db363bc224c85f5f11264005bf0d9595554b61/provenance)

### E23 Candidates and predecision context {#e23}

results/v11_validity_risk_value/candidates/, context/, and taxonomy/ contain candidate transforms, input identities, regimes, and descriptive failure categories.

[Source](https://github.com/ReviveCoding/slam-abc-reliability/tree/a0db363bc224c85f5f11264005bf0d9595554b61/results/v11_validity_risk_value)

### E24 Offline path comparison and geometric admission rules {#e24}

results/v11_validity_risk_value/oracle_reuse/ and trust_region/ contain constrained path comparisons, geometric admission rules, and the earlier rule-selection diagnostics.

[Source](https://github.com/ReviveCoding/slam-abc-reliability/tree/a0db363bc224c85f5f11264005bf0d9595554b61/results/v11_validity_risk_value)

### E25 Action-risk outputs {#e25}

results/v11_validity_risk_value/risk/ includes predictions.csv.gz, metrics, and calibration outputs.

[Source](https://github.com/ReviveCoding/slam-abc-reliability/tree/a0db363bc224c85f5f11264005bf0d9595554b61/results/v11_validity_risk_value/risk)

### E26 First-action value outputs {#e26}

results/v11_validity_risk_value/value/ includes predictions.csv.gz and metrics for first-action targets, lower estimates, and comparison models.

[Source](https://github.com/ReviveCoding/slam-abc-reliability/tree/a0db363bc224c85f5f11264005bf0d9595554b61/results/v11_validity_risk_value/value)

### E27 Policy decisions and recording summaries {#e27}

results/v11_validity_risk_value/selector/ includes decisions.csv.gz, records.csv, summary.csv, folds.json, and regimes.csv.

[Source](https://github.com/ReviveCoding/slam-abc-reliability/tree/a0db363bc224c85f5f11264005bf0d9595554b61/results/v11_validity_risk_value/selector)

### E28 Selection diagnostics {#e28}

results/v11_validity_risk_value/diagnostics/ contains pair-loss regret, sequential winner changes, and traceable case analysis.

[Source](https://github.com/ReviveCoding/slam-abc-reliability/tree/a0db363bc224c85f5f11264005bf0d9595554b61/results/v11_validity_risk_value/diagnostics)

### E29 Advancement decisions {#e29}

results/v11_validity_risk_value/promotion/ contains DEVELOPMENT_GO_NO_GO.json, FULL_REPEAT_GO_NO_GO.json, CONFIRMATORY_GO_NO_GO.json, and DOWNSTREAM_GO_NO_GO.json.

[Source](https://github.com/ReviveCoding/slam-abc-reliability/tree/a0db363bc224c85f5f11264005bf0d9595554b61/results/v11_validity_risk_value/promotion)

### E30 Saved-output audit {#e30}

results/v11_validity_risk_value/audit/ contains FINAL_AUDIT.json, FULL_TEST_RECEIPT.json, and historical receipts.

[Source](https://github.com/ReviveCoding/slam-abc-reliability/tree/a0db363bc224c85f5f11264005bf0d9595554b61/results/v11_validity_risk_value/audit)

### E31 Reproduction instructions {#e31}

SLAM_ABC_v11_Reproduction_README.md distinguishes saved-result readback from refitting and identifies fields outside independent numerical rederivation.

[Source](https://github.com/ReviveCoding/slam-abc-reliability/blob/a0db363bc224c85f5f11264005bf0d9595554b61/SLAM_ABC_v11_Reproduction_README.md)

### E32 Frozen correction model manifest {#e32}

results/v9_models/MODEL_MANIFEST.json identifies frozen_functional_seed_11.npz, frozen_functional_seed_23.npz, frozen_functional_seed_37.npz, frozen_functional_seed_53.npz, and frozen_functional_seed_71.npz.

[Source](https://github.com/ReviveCoding/slam-abc-reliability/blob/a0db363bc224c85f5f11264005bf0d9595554b61/results/v9_models/MODEL_MANIFEST.json)

### E33 Pose-recovery implementation {#e33}

slam_reliability/a_recovery.py, a_v3.py, and ac_v3.py implement the moment, error-set, and common-baseline candidate contracts.

[Source](https://github.com/ReviveCoding/slam-abc-reliability/tree/a0db363bc224c85f5f11264005bf0d9595554b61/slam_reliability)

### E34 Intervention implementation {#e34}

slam_reliability/b_policy.py and b_v3.py implement intervention evaluation. experiments/run_b_v7_policy_eval.py records the later causal feature set and evaluation limits.

[Source](https://github.com/ReviveCoding/slam-abc-reliability/tree/a0db363bc224c85f5f11264005bf0d9595554b61/slam_reliability)

### E35 Observation-correction implementation {#e35}

slam_reliability/c_correction.py, c_v2.py, and c_v3.py implement nuisance removal, estimability, and correction. experiments/run_rgbd_c.py defines controlled pixel labels and initial RGB-D evaluation.

[Source](https://github.com/ReviveCoding/slam-abc-reliability/tree/a0db363bc224c85f5f11264005bf0d9595554b61/slam_reliability)

### E36 Geometry and evaluation implementation {#e36}

slam_reliability/rgbd_backend.py, c_v3.py, c_v5.py, c_v7.py, evaluation/matrix.py, evaluation/metrics.py, and baselines/opencv.py define geometry, sampling, baseline calls, losses, and aggregation.

[Source](https://github.com/ReviveCoding/slam-abc-reliability/tree/a0db363bc224c85f5f11264005bf0d9595554b61/slam_reliability)

### E37 Risk and value selection implementation {#e37}

slam_reliability/v11/head_data.py, risk_heads.py, value_heads.py, dispatch.py, oracles.py, candidates.py, and online.py define the current pipeline. experiments/run_v11_heads.py, scripts/diagnose_v11_heads.py, and scripts/audit_v11_heads.py produce and verify outputs.

[Source](https://github.com/ReviveCoding/slam-abc-reliability/tree/a0db363bc224c85f5f11264005bf0d9595554b61/slam_reliability/v11)

### E38 Data contracts and loaders {#e38}

slam_reliability/contracts/dataset.py, dataset_v9.py, and evaluation/recordings.py define acquisition contracts and loading. Initial subset manifests are under provenance/.

[Source](https://github.com/ReviveCoding/slam-abc-reliability/tree/a0db363bc224c85f5f11264005bf0d9595554b61/slam_reliability)

### E39 Dependency lock {#e39}

requirements-v10-lock.txt fixes the dependency set; its SHA-256 is preserved in Appendix D.

[Source](https://github.com/ReviveCoding/slam-abc-reliability/blob/a0db363bc224c85f5f11264005bf0d9595554b61/requirements-v10-lock.txt)

### E40 Portable workspace instructions {#e40}

docs/PORTABLE_WORKSPACE.md specifies rebuilding the environment, restoring Git history, relocated-data verification, and the limits of historical runner portability.

[Source](https://github.com/ReviveCoding/slam-abc-reliability/blob/a0db363bc224c85f5f11264005bf0d9595554b61/docs/PORTABLE_WORKSPACE.md)

### E41 Portable-workspace verification {#e41}

E:/SLAM-ABC/verification/ contains FINAL_HANDOFF.json, RESTORE_TEST.json, RUNTIME_IDENTITY.json, and PORTABLE_DATA_VERIFICATION.json. These are external local verification records, not Git-hosted artifacts.

### E42 Continuous integration records {#e42}

Main run 46461628937 and v11 run 46461629567 completed successfully at the code snapshot. These are CI records, not new image-level performance evaluations.

[Source](https://github.com/ReviveCoding/slam-abc-reliability/actions/runs/46461628937)

### E43 Next algorithmic experiment protocol {#e43}

docs/V11_NEXT_EXPERIMENT_PROTOCOL.md specifies the unexecuted admission/ranking study and the maximum 210-fit, four-hour, 4-GiB budget.

[Source](https://github.com/ReviveCoding/slam-abc-reliability/blob/a0db363bc224c85f5f11264005bf0d9595554b61/docs/V11_NEXT_EXPERIMENT_PROTOCOL.md)

### E44 Project and third-party conditions {#e44}

LICENSE, PRIVATE_REPOSITORY.md, DATA_LICENSES.md, and THIRD_PARTY.md distinguish project access from external data and software terms.

[Source](https://github.com/ReviveCoding/slam-abc-reliability/tree/a0db363bc224c85f5f11264005bf0d9595554b61/)

### E45 Earlier development results {#e45}

results/v7_trajectory/, v7_b/, v8_profiles/, and v9_pregate/ preserve pair, trajectory, intervention, profile, and computation summaries.

[Source](https://github.com/ReviveCoding/slam-abc-reliability/tree/a0db363bc224c85f5f11264005bf0d9595554b61/results)

### E46 Sparse-baseline diagnostics {#e46}

results/v10_baselines/sparse_diagnostics/ contains selected_record_metrics.csv, paired_record_statistics.csv, and diagnostic_summary.json.

[Source](https://github.com/ReviveCoding/slam-abc-reliability/tree/a0db363bc224c85f5f11264005bf0d9595554b61/results/v10_baselines/sparse_diagnostics)

### E47 Comparison across input families {#e47}

results/v10_baselines/cross_family/CROSS_FAMILY_DECISION.json and compact/V10_COMPACT_SUMMARY.json record the direct/sparse comparison.

[Source](https://github.com/ReviveCoding/slam-abc-reliability/tree/a0db363bc224c85f5f11264005bf0d9595554b61/results/v10_baselines/cross_family)

### E48 Frozen baseline execution and summaries {#e48}

results/v10_baselines/sparse_blind/ and open3d_blind/ contain summary and completion records; calibration records identify the frozen baseline configuration.

[Source](https://github.com/ReviveCoding/slam-abc-reliability/tree/a0db363bc224c85f5f11264005bf0d9595554b61/results/v10_baselines)

### E49 Coefficient-lineage verification {#e49}

The saved model_lineage_verification.json compares the initial archive member results/rgbd_c_frozen_models.json with the current beta_functional_nominal arrays after replacing only the intercept. Appendix D gives the hashes and exact serialization.

[Source](https://github.com/ReviveCoding/slam-abc-reliability/actions/runs/46461629567)

The separate v11 CI record is [run 46461629567](https://github.com/ReviveCoding/slam-abc-reliability/actions/runs/46461629567). The research release is [v0.11.0-alpha.1](https://github.com/ReviveCoding/slam-abc-reliability/releases/tag/v0.11.0-alpha.1).

# Appendix A Exact configuration {#appendices}

## A.1 Software and execution generations

Table A.1. Frozen v10/v11 environment.

| Component | Recorded version or constraint |
| --- | --- |
| Interpreter | CPython 3.11.9; `.venv-v10` |
| Recorded platform | `Windows-10-10.0.26300-SP0` |
| NumPy / SciPy | 2.2.6 / 1.16.3 |
| pandas / scikit-learn | 2.3.2 / 1.9.1 |
| OpenCV distribution / runtime | opencv-contrib-python 4.10.0.84 / 4.10.0 |
| Open3D / matplotlib / pytest | 0.19.0 / 3.10.9 / 9.2.0 |
| Current model numerical worker | 1 |
| Numerical thread variables | OPENBLAS, OMP, MKL, BLIS, VECLIB, NUMEXPR, GOTO limits all 1 |

The lock file is `requirements-v10-lock.txt`, SHA-256 `e318062fd2d7e7ca283a8a371a7512b9cf3dd1ef100e707f9e575eafa97f920e`. The earlier provenance record describes Python 3.12.14 on Linux, NumPy 2.3.5, SciPy 1.17.0, and opencv-python-headless 4.13.0.92. It is a different execution generation. The later environment validation establishes exact-lock readback and registry compatibility, without retroactively proving the executable used by every original process. [[E22]](#e22) [[E39]](#e39)

## A.2 Learned models and decision settings

Table A.2. Current model and selection configuration. [[E17]](#e17) [[E37]](#e37)

| Setting | Fixed value or selection rule |
| --- | --- |
| Model seed | 110101 |
| Logistic regression | C=1; maximum 300 iterations |
| Histogram boosting | 16 iterations; 7 leaves; minimum leaf size 20; learning rate 0.1; no early stopping |
| Probability bin edges | 0, 0.01, 0.05, 0.10, 0.25, 0.50, 1 |
| Calibration | Separate-record sigmoid; smoothed constant for single-class or constant-score cases |
| Wilson setting | One-sided 95%; z=1.6448536269514722; empty-bin upper estimate 1 |
| Risk budgets | 0.02, 0.05, 0.10, 0.20 |
| Applicability | Correspondences ≥20; baseline condition ≤500; finite baseline motion |
| Value model | Ridge alpha=10; horizons 3/5/10; primary fitting on admitted rows |
| Value margin | Maximum of zero and recording-balanced 0.8 quantile of signed calibration overprediction |
| Comparator bins | Motion boundaries 0.01/0.05 m; prior Full-use boundaries 0.25/0.75 |
| Cost coefficient | 0.0001 or 0.001 composite-loss units per second |
| Temporal retention | Previous currently admitted, positive-score action within 10⁻⁶ of best score |

Risk-budget tuning prioritizes unsafe admitted mass, missed-severe fraction, coverage, then smaller budget. Cost-coefficient tuning prioritizes severe count, failures, recording-balanced pair loss, then smaller coefficient. N/F use 48 explicit six-correspondence hypotheses; extra RANSAC uses 144. M uses the calibration-frozen 50-iteration mask-LM configuration. These budgets are distinct from standard OpenCV internal RANSAC settings. [[E17]](#e17) [[E19]](#e19) [[E36]](#e36) [[E37]](#e37)

The sealed split digest is `63ae668b8a4cf50f8e2d3ede15d57e175eb5c47628e3f22339ddbfd48f8dc3cd`. Per-record archive, subset, and content hashes remain in the split and acquisition receipts. Their original path strings are preserved as historical metadata. [[E20]](#e20) [[E21]](#e21) [[E40]](#e40)

# Appendix B Mathematical derivation checks {#appendix-b}

This appendix separates algebraic validity, numerical solution accuracy, and the validity of supplied uncertainty models. Establishing one does not establish the others. Symbols follow Sections 4 and 5. [[E33]](#e33) [[E34]](#e34) [[E35]](#e35) [[E36]](#e36) [[E37]](#e37)

## B.1 From quadratic loss to the moment bound

Expanding the loss for \(e_Q=e_0+GQz\) gives

\[
\mathbb E[e_0^\top We_0-e_Q^\top We_Q]
=-2\mathbb E[e_0^\top WGQz]
-\mathbb E[z^\top QG^\top WGQz].
\]

The trace identity converts the first expectation to \(\operatorname{tr}(CWGQ)\). Because Q is symmetric, only the symmetric part of CWG contributes. The second becomes \(\operatorname{tr}(S_GQM_zQ)\). Neither identity subtracts the means, explaining why centered covariances would change the objective when innovations or baseline errors are biased. [[E33]](#e33)

The uncertainty substitution is valid if \(A-\widehat A\succeq-\epsilon_A I\) and \(\overline M_z-M_z\succeq0\), where \(\overline M_z=\widehat M_z+\epsilon_M I\). Since \(Q\succeq0\), the first condition lower-bounds the linear term. Since \(S_G\succeq0\), the quadratic-term difference is nonnegative:

\[
\operatorname{tr}\{(QS_GQ)(\overline M_z-M_z)\}\ge0.
\]

Thus substituting the larger second moment lowers the gain objective. Positive semidefinite W and \(\overline M_z\) also make the quadratic penalty convex in Q. Together with the convex spectral and trace constraints, this supports the numerical optimization contract. [[E33]](#e33)

A separately justified reference-error radius can enlarge the uncertainty term. Empirical calibration cannot establish its own missing assumptions. A small optimization gap certifies proximity to the supplied problem's optimum; it does not show that the supplied moments bound the true conditional moments. [[E08]](#e08) [[E33]](#e33)

## B.2 Support functions, projection, and physical rotation

For weighted error q and action v, the quadratic improvement is \(-2q^\top v-\|v\|^2\). Minimizing over the error set therefore uses its support function in direction v. Support functions add under Minkowski addition. The ellipsoid and ball contribute \(\|S_E^\top v\|\) and \(\eta\|v\|\), respectively. The unbounded subspace contributes infinity unless \(U^\top v=0\). This establishes the finite-bound condition rather than treating an unbounded direction as a low-variance direction. [[E33]](#e33)

For \(q_0=\operatorname{proj}_{\mathcal E}(0)\), convex projection gives \(q_0^\top(q-q_0)\ge0\). Setting \(v=-q_0\) consequently yields improvement at least \(\|q_0\|^2\) for every admissible q. Conversely, the admissible error \(q=q_0\) gives

\[
-2q_0^\top v-\|v\|^2
=\|q_0\|^2-\|v+q_0\|^2
\le\|q_0\|^2.
\]

The matching bounds prove the unconstrained minimax claim for a nonempty closed convex set. They do not establish an improved average loss under a particular data distribution. [[E11]](#e11) [[E33]](#e33) [[R10]](#r10)

For the physical update, let \(e_r=-\operatorname{Log}(R_0^\top R_{\mathrm{true}})\) and obtain \(d_r\) from the actual endpoint. The rotation exponential's path-length inequality gives

\[
\theta(R_{\mathrm{true}}^\top R_1)
\le\|e_r+d_r\|_2.
\]

The baseline principal angle equals \(\|e_r\|\), while translation errors add exactly under the declared product update. Isotropic rotational weighting therefore transfers the quadratic lower bound to the final pose when the set contains the true weighted error. This is an inequality, not an assumption that rotation logarithms add. Recomputing the capped endpoint preserves the stated evaluation procedure; common scaling does not prove global optimality under separate translation and rotation caps. [[E11]](#e11) [[E33]](#e33)

## B.3 Eliminating nuisance and deriving the linear risk

The constraints \(KH=L\) and \(KN_\nu=0\) reduce estimation error to \(KBu+K\epsilon\). Without nuisance annihilation, an unbounded nuisance coefficient could create an arbitrarily large error. After applying this complete nuisance-removing contrast, estimability requires \(\ker(C_NH)\subseteq\ker(L)\): observationally indistinguishable coefficients must have identical target values. Whitening and scaling support numerical diagnosis without supplying missing identification information. [[E35]](#e35) [[R07]](#r07)

For a positive semidefinite output metric \(W_C\) and fixed admissible u, conditional mean-zero noise removes the cross term between leakage and random error. Hence expected weighted squared error equals

\[
\operatorname{tr}(W_CK\Sigma_\epsilon K^\top)
+\|W_C^{1/2}KBu\|_2^2.
\]

Covariance ordering bounds the first term by its value at \(\overline\Sigma\). Maximizing the second over the Euclidean radius-\(\rho\) ball yields \(\rho^2\|W_C^{1/2}KB\|_{\mathrm{op}}^2\), explaining the implemented objective. The noise model, design, and selection must satisfy the stated conditional assumptions. [[E35]](#e35)

The resulting optimum is restricted to signal-preserving linear estimators under that uncertainty model. A primal-dual gap must be accompanied by residual checks on the original constraints; scaling can otherwise hide infeasibility. Neither check validates estimated covariance, uncertain physical labels, or a nonlinear geometry branch. Claims covering all nonlinear estimators or guaranteed final-pose improvement would require additional results. [[E35]](#e35) [[R08]](#r08)

## B.4 Paired utility intervals and learned predictions

If each branch satisfies \(U_j^-\le U_j\le U_j^+\), subtraction immediately gives \(U_a^- - U_0^+\le U_a-U_0\le U_a^+ - U_0^-\). The pointwise reference bounds justify the branch intervals. Common checkpoint state, exogenous input, continuation policy, and endpoint define the intended intervention comparison. Missing references widen utility uncertainty rather than establishing failure. [[E34]](#e34)

Replacing either endpoint with a fitted regression prediction breaks the preceding deterministic argument: no pointwise containment follows from minimizing training error. Even separately accurate regressions need not preserve interval ordering or simultaneous coverage after policy selection. The implemented learning experiments therefore evaluate predictions empirically rather than inheriting the reference-based interval guarantee. [[E34]](#e34)

## B.5 Why calibrated margins remain empirical

The value adjustment takes the positive part of the weighted 0.8 quantile of all signed prediction-minus-target residuals. Discarding negative residuals first changes the reference distribution and the margin. The implemented calculation supplies an empirical correction, without a proved coverage statement for future admitted actions. [[E26]](#e26) [[E37]](#e37)

Similarly, the Wilson calculation inserts a weighted event rate and \(n_{\mathrm{eff}}=(\sum w)^2/\sum w^2\) into a binomial-style interval formula. This substitution does not create independent Bernoulli trials from correlated frames. Taking the maximum with the calibrated probability, assigning empty bins upper estimate one, and tuning an admission budget do not repair that missing statistical premise. Formal risk-control or finite-sample claims require their own sampling and validation conditions, distinct from solver correctness and descriptive calibration. [[E25]](#e25) [[E37]](#e37) [[R11]](#r11) [[R14]](#r14)

# Appendix C Detailed numerical summaries {#appendix-c}

## C.1 All sparse methods in the frozen blind evaluation

Tables C.1 and C.2 reproduce all 17 sparse methods from the original summary. Data comprise six blind recordings and six label/sampler combinations. Rates are recording-equal percentages; they are not raw-row proportions. Repeated losses are averaged within physical pairs before the recorded harm classifications. Stored method identifiers are retained here for reproducibility. [[E19]](#e19) [[E46]](#e46) [[E48]](#e48)

Table C.1. Full sparse-method pair results. Gains are relative to N.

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

Table C.2. Full sparse-method segment and runtime results. These segment errors restart after failure or missing reference. Reduction columns are recording-equal averages of recording-specific relative reductions against N; they are not ratios calculated from the mean RMSE columns.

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

The following table uses the canonical label/sampler combination only. Gain is relative to the same recording's M loss. Both validation designs use the same ten development recordings under different holdout assignments. [[E27]](#e27)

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

# Appendix D Source identity and model lineage {#appendix-d}

## D.1 Version and input identity

The maintenance/document snapshot is a0db363bc224c85f5f11264005bf0d9595554b61. The scientific release v0.11.0-alpha.1 points to f1ceb0d38db01d1b342a8fe56ef578de1a9a5521. The historical baseline freeze is 7ddbc1d8b0fb96c6739591c1ffdd60dcb78168d5. The head protocol was fixed at fa8710f before fitting. These identifiers refer to different evidence layers. [[E16]](#e16) [[E17]](#e17) [[E19]](#e19) [[E30]](#e30) [[E31]](#e31)

Sealed split SHA-256:

63ae668b8a4cf50f8e2d3ede15d57e175eb5c47628e3f22339ddbfd48f8dc3cd

Dependency lock SHA-256:

e318062fd2d7e7ca283a8a371a7512b9cf3dd1ef100e707f9e575eafa97f920e

The raw-data split and acquisition receipts contain every recording's archive, selected-image, subset, and content identity. A matching hash establishes received-content identity; it does not independently authenticate an official publisher checksum or validate the scientific measurement. [[E20]](#e20) [[E21]](#e21)

## D.2 Initial correction coefficients and current frozen arrays

The original archive SHA-256 is:

f9794cbc7287640ca9db76c38278848ac25d1421de9bf0f73be0a95362e8af37

The archive member slam_reliability_pilot/results/rgbd_c_frozen_models.json has SHA-256:

304696bbe168e9542339914aef8a487089f06c040919211538e62438a6849d3d

For each preserved seed, the robust_linear coefficient matrix has shape 5 by 2. Replacing only its first row with (0,0), preserving rows 1 through 4, and serializing as contiguous row-major little-endian float64 bytes gives the same array hash as beta_functional_nominal in the corresponding current NPZ. File-container hashes and coefficient-array hashes are separate checks. [[E09]](#e09) [[E32]](#e32) [[E49]](#e49)

### Seed 11

Coefficient-array SHA-256:

bb8acc85fdeaabae21b5abd538dbcba557e2f87d9282d1ee09514e6f9ac6694e

Current NPZ SHA-256:

c68c52e8de10ac99989ddbd8434c2f06aa4284492c1428b531e6c729a9d28718

### Seed 23

Coefficient-array SHA-256:

cce02882373d96ca3cc4547dede76dc55b6ebdf01d8804d6fce9a6c694cb575d

Current NPZ SHA-256:

36001674a18dab05eefe5a85f36ec791925d780a1758ac540d4cb00b5242bca3

### Seed 37

Coefficient-array SHA-256:

2cac83dc33f2b045fd5e6aedea444c4a1c61072f05e8331cdd1852bbca224a9b

Current NPZ SHA-256:

ec6cd3edcc14a8a265d1ec677bcba0c3848b1729b40da21a54e582ad7a80dace

### Seed 53

Coefficient-array SHA-256:

23b70b250e95e1201006293fb489477b0fde22de4884b808a97671a223e38275

Current NPZ SHA-256:

f4c35e4c55be04568da385e61065bb5c715af25a0dd798eb4e6ba33322da554c

### Seed 71

Coefficient-array SHA-256:

9cdd99248be2547f1a0e34dd7c18b1d00ab586a90a24a891faf36e0527b7d1b9

Current NPZ SHA-256:

3661adadd626e6511f8d9a2e5fe4e8c6e6308c47db4979a482998657b4c0eb3b

All five arrays match. This verifies the saved coefficient lineage; it does not rerun the original estimation procedure or independently refit the current risk and value models.

## D.3 Linking a claim to an experimental row

A reproducible join uses recording identity, physical pair, label seed, sampler seed, action, validation design, and horizon as appropriate. Reference availability and input hash must also agree. Candidate transforms feed offline targets; risk and value predictions feed dispatch; chronological decisions feed rolling evaluation; recording summaries feed the advancement checks. A matching filename alone is insufficient evidence of the same experiment. [[E23]](#e23) [[E24]](#e24) [[E25]](#e25) [[E26]](#e26) [[E27]](#e27) [[E28]](#e28) [[E29]](#e29) [[E30]](#e30)

# Appendix E Reproducibility procedure and verification status {#appendix-e}

## E.1 Recovering the preserved checkpoint

The current maintenance commit is `a0db363bc224c85f5f11264005bf0d9595554b61`; the research release is `v0.11.0-alpha.1` at `f1ceb0d38db01d1b342a8fe56ef578de1a9a5521`. The portable workspace at `E:\SLAM-ABC` includes complete Git history, release assets, original data, an offline Git bundle, CPython, and wheels. A source ZIP alone is insufficient for every reproduction path. Private assets require authorized access. [[E31]](#e31) [[E40]](#e40) [[E41]](#e41)

On a fresh Windows x64 destination, preserve any copied virtual environment and rebuild it with the bundled runtime. From the repository directory, the documented setup and verification sequence is:

```powershell
$slamWorkspace = (Resolve-Path ..).Path
$env:Path = (Join-Path $slamWorkspace 'environment\git\cmd') + ';' + $env:Path
& ..\environment\python311\python.exe scripts/setup_v11_workspace.py --wheelhouse ..\environment\wheelhouse

$threadVariables = @('OPENBLAS_NUM_THREADS','OMP_NUM_THREADS','MKL_NUM_THREADS',
    'BLIS_NUM_THREADS','VECLIB_MAXIMUM_THREADS','NUMEXPR_NUM_THREADS','GOTO_NUM_THREADS')
foreach ($threadVariable in $threadVariables) {
    Set-Item -Path "Env:$threadVariable" -Value '1'
}
$env:PYTHONDONTWRITEBYTECODE = '1'
$env:PYTHONUTF8 = '1'

& .\.venv-v10\Scripts\python.exe scripts/check_v10_environment.py --environment-only
& .\.venv-v10\Scripts\python.exe -m pytest -p no:cacheprovider -q
& .\.venv-v10\Scripts\python.exe scripts/audit_v11_phase2.py
& .\.venv-v10\Scripts\python.exe scripts/audit_v11_heads.py
& .\.venv-v10\Scripts\python.exe scripts/verify_portable_data.py --data-root ..\data\SLAM_ABC_v10
```

Each command must finish successfully before proceeding. Audits are invoked without `--save` to preserve committed receipts. Raw-data verification checks relocated archives, subsets, and selected content. The portable-record adapter changes paths in memory without changing the sealed split. Historical geometry runners do not automatically use this adapter; an image-level rerun must explicitly consume verified relocated records. New training, geometry evaluation, and exported summaries require separate output destinations. [[E31]](#e31) [[E40]](#e40)

## E.2 What the preserved checks establish

Table E.1. Verification levels at the current checkpoint.

| Level | Observed status | Boundary |
| --- | --- | --- |
| Release regression record | 339 passing tests | Earlier release-verification checkpoint |
| Maintenance and restoration | 376 tests; zero failures, errors, or skips; both audits passed | Current checkpoint, same physical host |
| Saved-result readback | Targets, dispatch, trajectories, selected summaries and decisions reconciled | Saved predictions; no independent model/calibration refit |
| Raw-data relocation | Ten recordings verified; original split digest retained | Content identity, not new geometry performance |
| Offline restoration | New directory restored from bundle and local wheels | Different physical computer remains untested |
| External scientific reproduction | Not established | Independent refitting and image-to-result reproduction remain outstanding |

The final handoff records 20,198 durable files and 11,241,133,504 bytes. Its workspace-manifest digest is `c0c11537c6ad0176de9675a6d503abc99ae0426ca5b27032fe7e9ee4730baea0`. The saved final head-audit digest is `743ce01bbb3d5d9cb5ababfc25dea6b471ddd979e06e22e784a4f5e681e1dcc5`. Main and v11 CI succeeded at the maintenance commit. These checks support preserved code and evidence integrity; the scientific decision remains No-go. [[E30]](#e30) [[E41]](#e41) [[E42]](#e42)

# Appendix F Historical development and negative results {#appendix-f}

The early development reports preserve experiments that influenced the current design but are not all represented by complete raw execution histories in the current repository. The statements below retain that evidence level. They should not be read as newly repeated experiments or as a single comparable sequence of benchmark scores. [[E10]](#e10) [[E11]](#e11) [[E12]](#e12) [[E13]](#e13) [[E14]](#e14) [[E15]](#e15)

## F.1 Additional recordings and the limits of conservative selection

The second-stage evaluation used three new Freiburg1 recordings, desk2, room, and plant, after xyz training and rpy development. The separate floor and 360 recordings served calibration roles. The new adjacent-pair population contained 691 physical transitions. Three corruption levels produced 2,073 A evaluation rows, not 2,073 independently acquired environments. A geometry-conditioned ridge alternative produced recording gains of +3.1528%, −4.0509%, and +1.9755%, respectively. The final frozen choice was no correction. A geometry-full alternative did not consistently exceed the diagonal comparison; its numerical optimization also exceeded the requested gap tolerance in 617 of 2,073 cases. This limits conclusions about a fully converged alternative. [[E10]](#e10)

The B primary result improved mean qualified time by 1.3656 s relative to the risk heuristic, but the gain was concentrated in plant and the room result included 20 failures. A separate continuation-policy variant accumulated 225 failures across desk2 and room. Conservative policy-selection bounds were too wide to admit any candidate: in a controlled calibration set of 16 routes, a penalty of 0.79649 exceeded even the reported feasible improvement ceiling of 0.42668. The real-data calibration set was smaller still. Such universal rejection establishes conservatism, not useful discrimination between beneficial and harmful policies. [[E10]](#e10)

The sampling audit found that changes to the requested OpenCV global random seed did not change outputs across 96,740 evaluated groups. The effective sampling repeat count was corrected to one, and the original evidence was retained. A later permutation diagnostic changed correspondence order and did exhibit ranking variation, but it was a retrospective diagnosis rather than a new blind evaluation. The explicit physical-correspondence subset schedule used later addresses this specific experimental-control problem. [[E10]](#e10) [[E36]](#e36)

## F.2 Conditional validity and estimability

The next evaluation introduced teddy, Freiburg2 xyz, and Freiburg2 desk. Their reference-covered pair counts were 239, 239, and 188. Long reference-interpolation intervals excluded 42 frames and 51 pairs in Freiburg2 desk, while duplicated timestamps in Freiburg2 xyz were audited in the loader. These cases motivated an explicit distinction between reference coverage and estimator failure. [[E11]](#e11)

A's empirical error sets also exposed a selection problem. High marginal coverage did not imply that the cases selected for action were covered. A larger set could cover most observations while failing to cover the earlier selected corrections. Consequently, the project does not interpret a marginal coverage rate as a conditional guarantee for chosen actions. [[E11]](#e11)

B's frozen direct model took no additional action on the three new recordings and matched the heuristic. Some training-effect coordinates were identically zero. This outcome did not establish learned safety or a useful failure model. For C, direct estimation of the needed functional was algebraically and numerically identical to the previous zero-intercept robust estimator in the evaluated design. The improved statement of estimability was therefore a modeling contribution, not an additional measured coefficient or performance gain. [[E11]](#e11) [[E35]](#e35)

## F.3 Retrospective gates and branch-preserving correction

A residual-consistency gate chosen on older observations acted only three times when replayed on the next three recordings, and one action was harmful. B variants that removed a hard-support restriction could intervene more often, but the intervention removed a protection and was tested retrospectively. C's hypothesis and inlier-consistency rules reduced severe tails at the cost of additional computation and lost improvement. Residual reduction, consensus stability, and additional opportunities each required direct pose or policy evaluation. [[E12]](#e12)

On the six observed recordings, half-strength correction with separate inlier entry and retention thresholds was a useful simple comparison. A single severe repeated row in plant disappeared under physical-pair repeat averaging, illustrating why an aggregate zero does not prove every repeated execution was harmless. Learned alternatives still had negative worst-record gains. Repeated random-forest fits also encountered delayed memory release, and some nonessential comparisons were excluded. Two Freiburg2 intervention replays were restricted to the first 120 frames after a longer replay exceeded execution limits. Those reduced-scope results are not full-recording performance claims. [[E13]](#e13)

## F.4 Weighting and whole-route evaluation

Adaptive correction scales did not consistently beat the fixed half-strength rule. Soft and temporal weighting worsened the development rpy subset by approximately 3.2–3.5% in the relevant loss comparison, with ordinary harm around 56–63%, so their complete six-recording experiment was not run. Whole-route B performance was much smaller than performance on selected labeled checkpoints. For C, a method with favorable immediate pair behavior could retain less accumulated improvement than full re-estimation. [[E14]](#e14)

The next temporal profiles explicitly examined the H/F disagreement and persistence. Historical short-horizon path diagnostics used two actions and a ten-step beam width of 16; the current oracle uses four actions and width 64 at ten transitions. They are different references. A trajectory-frame duplication issue was corrected before the later saved development summaries, which are preferred for historical trajectory figures. [[E15]](#e15) [[E45]](#e45)

# Appendix G Representative-case evidence {#appendix-g}

The cases in Section 8 connect inputs, forecasts, dispatch, and outcomes through preserved identifiers. Their selection is explanatory; two cases do not estimate population-wide behavior. [[E23]](#e23) [[E25]](#e25) [[E26]](#e26) [[E27]](#e27) [[E28]](#e28)

## G.1 Severe degradation with fixed-mask correction

Recording: rgbd_dataset_freiburg3_walking_halfsphere. Physical pair: 157. Label seed: 11. Sampler seed: 101. RNG identifier: 101000460.

Input SHA-256:

ae55ecd66bd76735a2b8845423732e1125d1fb65343c4f2900116d69b52ab17e

The input has 23 correspondences, median depth 2.541 m, median flow 17.663739 px, 20 baseline inliers, and baseline condition approximately 108.05. P100 is a valid estimate with fixed baseline membership; its hypothesis identifier is inherited. The correction's 95th-percentile magnitude is 4.69407994 px.

For the LORO prediction, the severe probability is approximately 0.001048218, severe upper estimate 0.0056517905, invalidity probability 0.0001954028, invalidity upper estimate 0.0056874331, and selected risk budget 0.02. The calibration set is structure_texture_far plus sitting_xyz, each with 238 reference-covered transitions. Both are equally weighted, and zero severe P100 observations produce the smoothed constant 0.5/477. H is rejected because its severe upper estimate is 1.0, exceeding its own budget of 0.20.

The P100 H5 and H10 lower estimates are 0.0018893255 and 0.0021124488; their mean is 0.0020008872. Both true first-action targets are zero because pair 160's M estimate is invalid. The stored M reason is missing_or_mismatched_baseline; N reports insufficient_correspondences_or_schedule. Both the all-M and P100-then-M paths receive the common failure penalty. This future event is part of the offline target and is not a feature available at pair 157.

## G.2 Opposite effects at different horizons

Recording: rgbd_dataset_freiburg3_nostructure_texture_far. Physical pair: 227. Label seed: 11. Sampler seed: 101. RNG identifier: 101000530.

Input SHA-256:

d9deff35ccd051c64e0d656225664e1c151064542d70077de8e46f9b13097e2b

The input has 47 correspondences, median depth 2.744 m, and median flow 7.033173 px. N has 38 inliers and H has 36; their mask Jaccard overlap is approximately 0.897436. Both validation designs select H.

The pair loss changes from M's 0.0185410601 to H's 0.0087673380. Under first-action-then-M continuation, H5 loss changes from 0.0425626494 to 0.0269160211, but H10 changes from 0.0341884322 to 0.0492182301. The corresponding target values are +0.0156466283 and −0.0150297979. This demonstrates horizon-dependent effects within the saved experiment, not a general sign rule for half correction.

# Appendix H Evidence availability and interpretation checks {#appendix-h}

## H.1 Evidence available at the report cutoff

The evidence review covered the preserved initial report and implementation archive, historical analyses through the temporal-profile stage, current repository documents and source, stored candidate and learned-selector results, original-data identity records, release and CI records, and portable-workspace verification. Relevant numerical summaries and the original C coefficient lineage were recalculated from saved material.

Several intermediate analyses are supported by preserved contemporary reports rather than by a fresh audit of their complete raw execution histories. The evidence register identifies the available sources and their verification scope.

No new model fitting, geometry experiment, or full project test suite was executed to create this report. Figures reproduce stored quantities or illustrate documented data and control structure. New extraction and formatting checks validate the report and its result readbacks, not new algorithmic performance.

## H.2 Checks applied to quantitative interpretation

The numerical account separates recording, pair, repeated execution, action opportunity, and overlapping window. It keeps source/reference absence apart from estimation failure; preserves the evaluation role of each dataset at each stage; distinguishes absolute loss differences, relative changes, and percentage-point differences; and checks code, model, data, and result identifiers.

The interpretation separates mathematical validity under assumptions from empirical coverage, numerical solver convergence from statistical validity, saved-output readback from independent refitting, and same-device restoration from external reproduction. It also separates immediate pair regret from finite-horizon value, fixed-prediction winner changes from complete ablation, and measured runtime from proposed resource limits.

## H.3 Remaining information and validation needs

The remaining evidence needs are complete original execution packages for some intermediate stages, historical measurement-hardware records, independent head and calibration refitting, complete computational measurement, and a test on a second physical computer. Additional scientific validation requires passing the existing development prerequisites, executing the prescribed repeats, evaluating unused recordings after freeze, and then testing the intended system integration. These are outstanding items, not omitted positive results.
