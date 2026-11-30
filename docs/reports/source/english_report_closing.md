# 10 Further development and extension {#future}

## 10.1 Improve admission and selection through separate controlled comparisons

The immediate research priority follows from two observations: harmful actions still pass admission, and the selected action often differs from the best immediate-pair action among admitted candidates. These observations identify two places to investigate; they do not establish that either has a single cause. In particular, the second diagnostic includes deliberate tradeoffs for future endpoint value, cost, and smoothing. Treating all of it as regression error would optimize the wrong target. [E25][E26][E28]

The preserved next-experiment protocol therefore separates changes to admission from changes to action ranking. Grouped risk modeling and prediction of upper loss increases are proposed for admission. A preference objective with a numerical-value anchor is proposed for ranking. The ranking comparison includes a point-value control using the same model and training population so that a change in objective can be separated from a change in available training rows. The existing candidate pool, recording folds, input restrictions, failure convention, and baseline comparisons remain fixed for the development comparison. [E43]

Table 10.1. Planned controlled comparisons. These are recorded or explicitly identified proposals, not completed improvements.

| Comparison | Changed element | Purpose and required evidence |
| --- | --- | --- |
| Admission only | Risk grouping or upper-loss estimate | Reduce admitted degradation while retaining useful actions; evaluate every existing requirement |
| Ranking only | Preference objective plus value anchor | Improve ordering under the existing gate; compare with a matched point-value control |
| Combined method | Admission and ranking | Measure interaction without attributing the full change to one component |
| Matched population control | Same model and data, point-value objective | Separate the training-population effect from the ranking-objective effect |
| Cost and smoothing analysis | Cost, residual margin, temporal persistence | Distinguish fixed-prediction sensitivity from complete policy reevaluation |

The protocol limits the planned study to at most 210 new fits, four hours of wall time, 4 GiB of memory, and one numerical worker. These are planned resource constraints, not observed runtime or memory results. The criterion for success remains the existing set of nine conditions in both outer designs, rather than an isolated improvement in Brier score, mean pair gain, or one horizon. [E29][E43]

## 10.2 Revisit uncertainty and objective alignment

The current gate accepts actions whose descriptive risk upper estimates fall below positive budgets. The empirical progression criterion, however, permits no increase over M's zero severe events. A small predicted event probability does not logically imply zero realized events. This difference does not by itself diagnose the current failures, but it explains why probability calibration and progression must be evaluated separately. The recorded single-class calibration example further motivates analysis at the recording and action level rather than reliance on an overall probability score. [E17][E25][E28][E29]

Two additional sensitivity analyses arise from the metric definitions. First, the valid-pose loss is unbounded while a failed estimate receives a fixed penalty of 1.0. Stored valid estimates above 1.0 show that the failure penalty is not the largest possible outcome. A separate analysis should determine whether and where alternative penalties or clipping rules change candidate ranking, oracle comparisons, and policy decisions. It should preserve the original reported results and label any changed objective as a new evaluation contract. No improvement from such a change is currently established. [E23][E36][E37]

Second, a fixed number of selected transitions corresponds to different elapsed times across recordings. Evaluating fixed-time horizons, or stratifying by actual elapsed time, could clarify whether performance differences reflect control behavior or temporal sampling. Window membership, reference availability, and the treatment of failures would have to be specified before comparing results. This is a proposed analysis, not an unreported completed experiment. [E23][E38]

## 10.3 Reproduction and complete computational measurement

A separate refitting exercise should reproduce preprocessing, risk models, probability calibration, budgets, value models, residual adjustments, and final tuning from the frozen source and inputs. It should write new outputs and compare predictions, decisions, summaries, and advancement results under declared numerical tolerances. Recomputing summaries from saved predictions provides a useful integrity check but cannot substitute for this task. [E30][E31]

Computational measurement should include the complete feature-extraction, candidate-generation, learned-inference, selection, and I/O path. Hardware, worker count, numerical threads, warmup, batch configuration, and input scale should be recorded. Latency distributions, throughput, and the memory of the complete worker tree should be distinguished from geometry subtotals and parent-process RSS. The current results support neither a complete real-time claim nor a measured scaling law. [E22][E27][E39][E48]

The portable workspace can support this work after an offline environment rebuild. A second physical computer remains a useful validation target. Matching archive, model, and source hashes establishes that the intended material was restored; execution and numerical comparison establish a different property. The report keeps those checks separate. [E40][E41]

## 10.4 Confirmation and full SLAM integration

The current ten recordings have all contributed to development. Further algorithm selection on them cannot create a new independent confirmation set. Under the recorded progression plan, both canonical validation designs must pass before running the original six label/sampler combinations. The method, fitted model, and evaluation contract must then be frozen before acquiring and sealing previously unused confirmatory recordings. The available evidence does not support inventing a required sample count or a promised effect size; these depend on the actual recording inventory and variability. [E16][E29][E43]

Expansion to natural feature bias requires more than varying the injected strength. It requires a defensible observation or anchor model that can identify the desired correction without assuming the true bias is known. New cameras, scenes, dynamic content, and low-texture conditions would test additional distribution shifts. Acquisition readiness filters and exclusions must be reported because they define which operating conditions were evaluated. [E09][E21][E35][E38]

Local bundle adjustment and native SLAM integration are later stages. Integration should evaluate tracking continuity, local optimization, map consistency, relocalization, loop handling, complete trajectories, and runtime under the target system's own contracts. Those outcomes cannot be inferred from pairwise geometry or segment-reset RMSE. The existing downstream plan treats local bundle adjustment and native SLAM as tasks with unmet prerequisites, not as completed features. [E03][E29][R12][R13]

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

SLAM-ABC Reliability implements a connected set of models and experiments for examining reliability in visual pose correction and intervention. A makes the interpretation of pose recovery depend on explicit moment or error-set assumptions. B defines intervention effects through paired state evolution, a common continuation policy, and a common evaluation endpoint. C separates reference nuisance from identifiable correction and evaluates the downstream consequence of applying that correction. The current candidate and learned-selection system extends this work by separating risk admission, first-action value, cost, fallback, and chronological execution. [E08][E33][E34][E35][E37]

The project has achieved substantial implementation and evaluation infrastructure. It preserves alternative candidate estimates, explicit sampling identities, missing-reference cases, failed estimates, model coefficients, input hashes, prediction records, selected actions, summaries, and advancement decisions. It also records important negative results instead of allowing a favorable intermediate objective to stand in for the final objective. The trace from original correction coefficients to the current frozen models is verified for all five preserved seeds. [E09][E23][E27][E30][E32][E49]

Performance evidence is more limited. Development profiles produced useful gains on already observed recordings, but the frozen comparison on new recordings did not establish the required advantage over the primary sparse baseline. The current selector improves recording-equal mean pair and endpoint loss slightly, while introducing severe degradations and failing to recover the required fraction of constrained-oracle improvement. Both current designs fail four of nine progression conditions. These results answer the original reliability objective directly: the present implementation can measure and diagnose the tradeoffs, but it has not yet achieved the required nondegradation and risk behavior. [E27][E29][E45][E46][E48]

The supported scientific findings are the demonstrated separation among observation accuracy, relative-pose accuracy, accumulated endpoint error, intervention utility, and empirical risk. The evidence does not establish universal superiority, distribution-free conditional safety, natural-bias correction, or complete SLAM deployment performance. Regression tests, output audits, and portable restoration support software and evidence integrity; they do not replace independent refitting or new-environment evaluation. [E02][E03][E30][E31][E40][E41]

Further development is most directly justified by the remaining admission and selection problems, followed by independent refitting, full computational measurement, prescribed repeated evaluation, and unused confirmatory recordings. System integration becomes a subsequent validation problem with its own metrics. The current checkpoint is therefore a reproducible research foundation with explicit remaining conditions, rather than a completed demonstration of reliable end-to-end SLAM improvement.
