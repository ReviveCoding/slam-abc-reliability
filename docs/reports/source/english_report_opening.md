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

The report distinguishes mathematical statements under stated assumptions, measured experimental outcomes, interpretations, and proposed extensions. Project evidence is cited as E01–E49; primary papers and official documentation are cited as R01–R15. The evidence register gives exact source locations and the relevant version. The current maintenance snapshot and the scientific release identify different checkpoints. The report does not imply a new execution of their experiments. [E01][E16][E29][E30][E31][E40][E41]

# Abstract

SLAM-ABC Reliability investigates how uncertain reference information, observation correction, and computational intervention affect the reliability of visual pose estimation. Its three research components address related but distinct decisions: A controls pose recovery under uncertain error information; B evaluates the effect of intervention under an explicit continuation policy; and C estimates observation corrections while separating reference nuisance from identifiable signal. The most extensively evaluated current implementation applies a frozen correction model to controlled pixel bias on real RGB-D correspondences, generates alternative pose estimates, and uses separate risk and finite-horizon value predictors to select an action. The implementation combines explicit sampling schedules, recording-level data partitions, failure-preserving evaluation, and traceable experiment records.

Experiments show that improvement in an intermediate objective does not necessarily transfer to the final estimation objective. In an initial RGB-D experiment, robust correction reduced injected-component pixel mean squared error by 93.24755% relative to contrast generalized least squares, while translation root mean squared error increased by approximately 0.09707 mm. On six previously unused recordings, Balanced reduced recording-equal mean segment translation and rotation RMSE by 59.86% and 64.24% relative to the preselected sparse pose baseline, while the combined reliability and statistical conditions for superiority were not met. In the current ten-recording development evaluation, the learned selector reduced recording-equal mean pair loss by 0.12375% and 0.12048% under leave-one-recording-out and leave-one-motion-group-out designs. It retained 81 estimation failures but introduced 15 and 17 severe degradation events, respectively, against zero for the refinement baseline. Both designs failed four of nine advancement conditions, including the requirement to recover at least 80% of available constrained-oracle improvement at five- and ten-transition horizons.

The demonstrated contributions are an implemented evaluation framework, explicit modeling and validity contracts, traceable correction and selection mechanisms, and experimental evidence of objective and validation mismatches. Generalization to natural feature bias, independent refitting, complete runtime performance, and integration into a full SLAM system remain to be established. [E08][E09][E27][E29][E33][E34][E35][E46][E48]

# Executive assessment

The project provides a working research system for asking when a correction should be applied, how its effect should be measured, and what evidence is sufficient to advance a method. It has progressed beyond a single correction model: the implementation retains alternative hypotheses, preserves failures and missing-reference cases, separates risk admission from action selection, and links decisions to their inputs and experiment contracts. This makes both improvements and failures inspectable. [E01][E02][E23][E27][E30][E37]

The strongest current findings concern the relationship between objectives. Pixel correction quality, immediate relative-pose accuracy, accumulated endpoint error, usable tracking time, and computational cost can move in different directions. Candidate validity and inlier preservation do not establish nondegradation. A low average probability error does not imply adequate rejection of rare harmful actions. These are observations from the evaluated conditions, not a claim that every correction or learning approach must fail. [E09][E25][E26][E27][E28][E46][E47]

The current selector satisfies the failure-count, worst-record comparison, gain-concentration, and average five- and ten-transition improvement conditions. It fails all-record nondegradation, severe-event nonincrease, and both oracle-improvement retention conditions. Consequently, the next justified algorithmic work concerns admission and selection under the existing evaluation contract. Full repeated evaluation, new confirmatory recordings, local bundle adjustment, and native SLAM integration remain subsequent stages with unmet prerequisites. [E29][E43]

Software and evidence validation have a different status. Stored-output audits and regression checks support implementation consistency. The current handoff records 376 passing tests, while the scientific release preserves its earlier 339-test receipt. The portable workspace was restored offline in another directory on the same physical computer. Those results do not constitute independent model refitting, a successful test on another physical computer, or deployment validation. [E30][E31][E40][E41][E42]

# Contents

1. [Problem definition and development objectives](#problem)
2. [Related research and contributions](#related)
3. [Data and evidence lineage](#data)
4. [Mathematical foundations of A B and C](#foundations)
5. [Candidate generation and risk and value selection](#selection)
6. [Implementation and technical capabilities](#implementation)
7. [Experimental design and evaluation validity](#evaluation)
8. [Experimental results](#results)
9. [Interpretation validation status and limitations](#interpretation)
10. [Further development and extension](#future)
11. [Conclusions](#conclusions)
12. [References and project evidence](#references)
13. [Technical appendices](#appendices)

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
| \(\overline g\) | Equal-weight average of recording-specific relative gains |
| \(g_{\rm mean}\) | Relative reduction in recording-equal mean loss |
| Severe event | Action loss exceeding N loss by more than 0.001 |
| Oracle | A reference-dependent offline comparison; not an executable online policy |
| No-go | Failure to meet recorded advancement criteria |

The symbol H also appears as a design matrix in the C derivation; that local mathematical definition is distinct from the action identifier H. Likewise, A's absolute gain bounds and the value target are not the relative recording gain \(g_r\). Units are stated with each metric. The composite loss combines squared translation in meters and squared rotation in radians using a fixed weight; it is not an error measured in meters or degrees alone.

# 1 Problem definition and development objectives {#problem}

## 1.1 Why reliability requires more than a local correction

Visual pose estimation converts noisy image measurements into geometric state estimates. A correction applied to image coordinates, excluded residuals, or tracking decisions may improve the quantity used to construct it while degrading the state estimate that matters to an application. Several mechanisms can cause this mismatch. A reference label may share a systematic error across observations. Geometry may amplify a small pixel change in a weakly constrained direction. A robust estimator may switch between discrete hypotheses. Successive relative-pose errors may cancel or accumulate. An additional tracking operation may consume time without improving the common evaluation interval.

SLAM-ABC Reliability studies these interactions through explicit models and executable experiments. The motivating question is how to retain useful corrective action while exposing its assumptions, costs, and failure conditions. The project is relevant to visual motion estimation used in robotics and related perception systems, but no particular product, customer, or operational safety requirement is established by the present evidence. Its evaluated domain is a research RGB-D backend with controlled perturbations and selected recordings. [E01][E03][E08][E33][E34][E35]

An initial correction experiment illustrates the need for this separation. Robust linear correction removed much more of a deliberately injected pixel component than contrast generalized least squares, yet it produced slightly worse translation RMSE. The change in the measurement objective was real; its implication for the pose objective was limited. Subsequent work therefore examined inlier membership, hypothesis preservation, correction strength, and temporal composition rather than treating a lower pixel residual as sufficient evidence of improvement. Section 8 presents the original conditions and quantitative comparison. [E08][E09][E10][E11][E12][E13]

## 1.2 Three research contracts and the current execution path

A investigates how much residual information should be restored into a pose estimate when the relation between that information and the current error is uncertain. It first uses raw conditional moments to retain bias and correlation, then examines a geometric error-set formulation. The implementation allows abstention when its stated robust objective does not support action. The difficulty is obtaining an uncertainty description that is both valid for the selected action and informative enough to permit useful correction. [E08][E11][E33]

B investigates whether an intervention improves future tracking utility. It compares two branches from the same complete checkpoint, changes the first intervention, specifies the subsequent policy, and measures both branches to a common endpoint. This design makes the meaning of an intervention effect explicit. It also prevents improvements caused only by different continuation policies, different budgets, or different stopping times from being attributed to the first action. A latency-aware simulator and a small RGB-D backend provide different levels of evidence for this contract. [E08][E34]

C investigates what component of an observation bias can be estimated when reference labels contain nuisance effects. It distinguishes an unbounded nuisance term, bounded leakage, and stochastic noise; checks which target function is identifiable; and constructs a constrained linear estimator. Its RGB-D implementation uses known injected bias to evaluate pixel correction and downstream pose estimation separately. A zero-intercept version of the original robust coefficients is frozen in the current candidate generator. [E09][E11][E32][E35][E49]

The latest learned selector is attached to the C-based candidate path. It uses predecision features to predict risk and finite-horizon value, admits candidate actions under descriptive risk bounds, and chooses among them with a cost term and causal smoothing. This is the most developed current evaluation path. A and B remain substantive research components, but their individual experiments and the current selector do not form a demonstrated end-to-end combination of all three components. Figure 1 shows that boundary. [E23][E25][E26][E27][E37]

![Research scope and implemented connections. A and B have their own mathematical and experimental contracts. The current learned selector is evaluated after the frozen C correction and pose-candidate generator. The diagram represents research scope, not a completed full SLAM system. Sources: E08, E23, E33–E37.](figures/figure_01_scope.png)

## 1.3 Objectives and recorded requirements

The initial objective was to turn the three reliability questions into explicit mathematical contracts and executable tests, including counterexamples. Later development added mean performance, worst-record behavior, severe degradation, failures, accumulated error, and computational cost. These objectives are related but cannot be reduced to a single favorable average. [E08][E10][E11][E12][E13][E14][E15]

For the current development selector, advancement requires all nine recorded conditions in each of the two outer validation designs. Every recording must have nonnegative gain relative to M. Every recording must have no additional severe events or failures relative to M. The worst recording gain must exceed the fixed H comparator's worst gain. No recording may account for more than 50% of the sum of positive recording-relative gains. Mean endpoint loss must improve over M at both five and ten transitions, and the selector must recover at least 80% of the corresponding positive constrained-oracle improvement. Section 9 connects every condition to its observed result. [E16][E17][E18][E29]

These requirements differ from the historical independent baseline protocol. That protocol used a separate calibration/blind split, repeated label and sampler seeds, comparisons against H and a calibration-selected primary sparse baseline, trajectory-retention conditions, and a recorded runtime contract. Its results remain valid evidence for that frozen evaluation. Reusing its recordings for later development changes their subsequent role; it does not retrospectively change the historical protocol. [E19][E20][E46][E48]

This report also identifies useful additional analyses, including failure-penalty sensitivity, horizons defined in elapsed time, and complete runtime measurement. They are proposals arising from the evidence review. They are not added retroactively to the original success criteria.

## 1.4 Intended value and current applicability

The implemented system can generate and compare pose candidates, replay causal decisions, evaluate first-action and rolling-policy objectives, retain failed and unevaluable transitions, and audit the relationship between input identity and final advancement decisions. It is useful as a research platform for distinguishing geometry, admission, selection, and evaluation problems. [E23][E24][E27][E28][E30][E37]

Its current evidence does not establish a naturally occurring feature-bias model, performance on an unused confirmatory dataset, complete online cost, or operation inside a native mapping system with bundle adjustment, relocalization, and loop closure. Those are distinct evaluation targets. The report therefore assesses both what the implementation can currently do and which performance claims it can support.

# 2 Related research and contributions {#related}

## 2.1 Learning observation quality and visual odometry correction

IV-SLAM models visual reprojection error as dependent on image context and uses the learned noise model in feature extraction and estimation. It provides an established precedent for learning context-dependent observation quality. SLAM-ABC's use of context is consequently not a novelty claim by itself. The present project instead concentrates on reference nuisance, candidate-specific degradation, and the separation between an admissible action and a beneficial selected action. IV-SLAM has not been rerun under the present controlled-bias protocol, so its published results are not a performance baseline in the project's numerical tables. [R04][E02]

De Maio and Lacroix jointly study learned corrections and error models for geometric visual odometry. Their work places learned bias compensation and heteroscedastic residual covariance within an existing research direction. C's role here is more specific: it exposes a structured nuisance model and an identifiability requirement, uses a deliberately limited linear estimator, and tests whether correction of the injected component transfers to pose accuracy. The claim supported by the current evidence is this implemented formulation and its evaluated behavior, rather than a general superiority of linear correction over learned VO correction. [R05][E09][E35]

The RANSAC model-quality literature also cautions against equating consensus support with estimation quality. MQ-Net learns to identify good models within RANSAC. The relevance to this project is the distinction between convenient geometric proxies and the final pose objective. It does not make a stable inlier count or a preserved hypothesis sufficient for nondegradation, nor does it supply an unperformed comparison against the present selector. [R09][E23][E28]

## 2.2 Sequential intervention and decision objectives

Reinforcement Learning Meets Visual Odometry treats choices such as keyframe and grid-size selection as sequential decisions. This is a direct conceptual precedent for adapting the computational behavior of a VO pipeline. B's contribution lies in specifying the paired intervention experiment, continuation policy, common horizon, and reference-dependent utility bounds. The current learned selector's target is different again: it evaluates one initial candidate action followed by a fixed M continuation. It is not an optimal action-value function or the return of the continuously deployed selector. [R06][E34][E37]

That distinction matters experimentally. A policy can exploit states that appeared beneficial in a collection of selected checkpoints yet have little effect on the states encountered during a complete rollout. Similarly, an action that improves one relative pose can worsen a later endpoint. The project tests these relationships rather than treating a local supervised target as equivalent to complete-policy performance. [E14][E15][E26][E28]

## 2.3 Statistical and optimization foundations

Several mathematical ingredients are established techniques. Generalized least squares, whitening, nuisance projection, and their equivalence under appropriate linear assumptions are standard foundations; Hu and Leus provide a unified treatment of linear nuisance parameters. Robust least squares under uncertain data has an extensive optimization literature, including El Ghaoui and Lebret. Convex projection and proximal formulations provide the background for the geometric A model. The report uses these references to locate the mathematics and state its conditions. It does not attribute these general techniques to this project. [R07][R08][R10]

Risk control also requires explicit sampling and calibration assumptions. Empirical Bernstein bounds and Learn then Test provide relevant examples of methods whose guarantees depend on specified statistical conditions. The present action-admission implementation uses calibrated probabilities, weighted bins, and Wilson upper estimates on correlated recording data. It does not thereby inherit the distributional or testing guarantees of those methods. Implementation of an uncertainty calculation, numerical convergence, and validity for selected real observations remain separate claims. [R11][R14][E17][E25][E33][E35]

## 2.4 Evaluated baselines and full-system context

OpenCV supplies the actual PnP and refinement routines used by the sparse evaluation. Open3D supplies the directly evaluated RGB-D odometry family. These are implemented comparators with preserved conditions and outputs. However, the sparse methods receive post-matching controlled bias, whereas the direct Open3D methods process raw RGB-D observations. Their comparison informs system-level tradeoffs across different input families; it is not a matched ablation of the same corrupted correspondences. [R03][R15][E19][E47][E48]

ORB-SLAM2 and ORB-SLAM3 establish the relevant full-system context, including tracking, mapping, bundle adjustment, relocalization, and loop-related behavior. The current research backend does not reproduce that complete scope. Their publications define future integration and evaluation requirements, not measured competitors in the current result tables. [R12][R13][E03][E29]

## 2.5 Contribution statement

Table 1 separates inherited components from project-specific design and the evidence available for each contribution. The review establishes a supported contribution boundary; it is not an exhaustive priority search establishing that every combination is unprecedented.

Table 1. Contributions and supporting evidence.

| Contribution | Project-specific work | Evidence and boundary |
| --- | --- | --- |
| Reliability problem formulation | Explicit links among reference error, observation correction, pose error, intervention, and utility | Mathematical contracts and counterexamples; actual assumptions still require validation [E08][E33–E35] |
| Pose and intervention mechanisms | Matrix or error-set recovery, paired state cloning, common continuation and utility accounting | Controlled and RGB-D experiments, including abstention and failures [E08][E10][E11][E34] |
| Identifiable correction and candidate system | Nuisance separation, target estimability, frozen zero-intercept correction, branch-sensitive candidates | Implementation, coefficient provenance, and controlled-bias pose evaluation [E09][E23][E32][E35][E49] |
| Risk and value selection | Recording-level fitting, calibrated admission, first-action value, costs, fallback, causal smoothing | Implemented and evaluated on development data; current advancement criteria fail [E17][E25–E29][E37] |
| Experimental findings | Demonstrated mismatches among pixel, pair, endpoint, utility, and risk metrics | Source-linked positive and negative results, with evaluation conditions preserved [E09][E28][E46–E48] |
| Reproducibility engineering | Input identity, frozen configuration, output readback, regression checks, portable restoration | Audits and same-device restoration; external refitting and deployment remain unverified [E30][E31][E40–E42] |

The technical contribution is therefore a combination of modeling, implementation, controlled data generation, evaluation design, and empirical diagnosis. Its positive implementation and reproducibility results are retained alongside the unsuccessful performance decisions.
