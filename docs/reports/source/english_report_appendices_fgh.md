# Appendix F Historical development and negative results

The early development reports preserve experiments that influenced the current design but are not all represented by complete raw execution histories in the current repository. The statements below retain that evidence level. They should not be read as newly repeated experiments or as a single comparable sequence of benchmark scores. [E10–E15]

## F.1 Additional recordings and the limits of conservative selection

The second-stage evaluation used three new Freiburg1 recordings, desk2, room, and plant, after xyz training and rpy development. The separate floor and 360 recordings served calibration roles. The new adjacent-pair population contained 691 physical transitions. Three corruption levels produced 2,073 A evaluation rows, not 2,073 independently acquired environments. A geometry-conditioned ridge alternative produced recording gains of +3.1528%, −4.0509%, and +1.9755%, respectively. The final frozen choice was no correction. A geometry-full alternative did not consistently exceed the diagonal comparison; its numerical optimization also exceeded the requested gap tolerance in 617 of 2,073 cases. This limits conclusions about a fully converged alternative. [E10]

The B primary result improved mean qualified time by 1.3656 s relative to the risk heuristic, but the gain was concentrated in plant and the room result included 20 failures. A separate continuation-policy variant accumulated 225 failures across desk2 and room. Conservative policy-selection bounds were too wide to admit any candidate: in a controlled calibration set of 16 routes, a penalty of 0.79649 exceeded even the reported feasible improvement ceiling of 0.42668. The real-data calibration set was smaller still. Such universal rejection establishes conservatism, not useful discrimination between beneficial and harmful policies. [E10]

The sampling audit found that changes to the requested OpenCV global random seed did not change outputs across 96,740 evaluated groups. The effective sampling repeat count was corrected to one, and the original evidence was retained. A later permutation diagnostic changed correspondence order and did exhibit ranking variation, but it was a retrospective diagnosis rather than a new blind evaluation. The explicit physical-correspondence subset schedule used later addresses this specific experimental-control problem. [E10][E36]

## F.2 Conditional validity and estimability

The next evaluation introduced teddy, Freiburg2 xyz, and Freiburg2 desk. Their reference-covered pair counts were 239, 239, and 188. Long reference-interpolation intervals excluded 42 frames and 51 pairs in Freiburg2 desk, while duplicated timestamps in Freiburg2 xyz were audited in the loader. These cases motivated an explicit distinction between reference coverage and estimator failure. [E11]

A's empirical error sets also exposed a selection problem. High marginal coverage did not imply that the cases selected for action were covered. A larger set could cover most observations while failing to cover the earlier selected corrections. Consequently, the project does not interpret a marginal coverage rate as a conditional guarantee for chosen actions. [E11]

B's frozen direct model took no additional action on the three new recordings and matched the heuristic. Some training-effect coordinates were identically zero. This outcome did not establish learned safety or a useful failure model. For C, direct estimation of the needed functional was algebraically and numerically identical to the previous zero-intercept robust estimator in the evaluated design. The improved statement of estimability was therefore a modeling contribution, not an additional measured coefficient or performance gain. [E11][E35]

## F.3 Retrospective gates and branch-preserving correction

A residual-consistency gate chosen on older observations acted only three times when replayed on the next three recordings, and one action was harmful. B variants that removed a hard-support restriction could intervene more often, but the intervention removed a protection and was tested retrospectively. C's hypothesis and inlier-consistency rules reduced severe tails at the cost of additional computation and lost improvement. Residual reduction, consensus stability, and additional opportunities each required direct pose or policy evaluation. [E12]

On the six observed recordings, half-strength correction with separate inlier entry and retention thresholds was a useful simple comparison. A single severe repeated row in plant disappeared under physical-pair repeat averaging, illustrating why an aggregate zero does not prove every repeated execution was harmless. Learned alternatives still had negative worst-record gains. Repeated random-forest fits also encountered delayed memory release, and some nonessential comparisons were excluded. Two Freiburg2 intervention replays were restricted to the first 120 frames after a longer replay exceeded execution limits. Those reduced-scope results are not full-recording performance claims. [E13]

## F.4 Weighting and whole-route evaluation

Adaptive correction scales did not consistently beat the fixed half-strength rule. Soft and temporal weighting worsened the development rpy subset by approximately 3.2–3.5% in the relevant loss comparison, with ordinary harm around 56–63%, so their complete six-recording experiment was not run. Whole-route B performance was much smaller than performance on selected labeled checkpoints. For C, a method with favorable immediate pair behavior could retain less accumulated improvement than full re-estimation. [E14]

The next temporal profiles explicitly examined the H/F disagreement and persistence. Historical short-horizon path diagnostics used two actions and a ten-step beam width of 16; the current oracle uses four actions and width 64 at ten transitions. They are different references. A trajectory-frame duplication issue was corrected before the later saved development summaries, which are preferred for historical trajectory figures. [E15][E45]

# Appendix G Representative-case evidence

The cases in Section 8 connect inputs, forecasts, dispatch, and outcomes through preserved identifiers. Their selection is explanatory; two cases do not estimate population-wide behavior. [E23][E25–E28]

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

# Appendix H Evidence availability and interpretation checks

## H.1 Evidence available at the report cutoff

The evidence review covered the preserved initial report and implementation archive, historical analyses through the temporal-profile stage, current repository documents and source, stored candidate and learned-selector results, original-data identity records, release and CI records, and portable-workspace verification. Relevant numerical summaries and the original C coefficient lineage were recalculated from saved material.

Several intermediate analyses are supported by preserved contemporary reports rather than by a fresh audit of their complete raw execution histories. The evidence register identifies the available sources and their verification scope.

No new model fitting, geometry experiment, or full project test suite was executed to create this report. Figures reproduce stored quantities or illustrate documented data and control structure. New extraction and formatting checks validate the report and its result readbacks, not new algorithmic performance.

## H.2 Checks applied to quantitative interpretation

The numerical account separates recording, pair, repeated execution, action opportunity, and overlapping window. It keeps source/reference absence apart from estimation failure; preserves the evaluation role of each dataset at each stage; distinguishes absolute loss differences, relative changes, and percentage-point differences; and checks code, model, data, and result identifiers.

The interpretation separates mathematical validity under assumptions from empirical coverage, numerical solver convergence from statistical validity, saved-output readback from independent refitting, and same-device restoration from external reproduction. It also separates immediate pair regret from finite-horizon value, fixed-prediction winner changes from complete ablation, and measured runtime from proposed resource limits.

## H.3 Remaining information and validation needs

The remaining evidence needs are complete original execution packages for some intermediate stages, historical measurement-hardware records, independent head and calibration refitting, complete computational measurement, and a test on a second physical computer. Additional scientific validation requires passing the existing development prerequisites, executing the prescribed repeats, evaluating unused recordings after freeze, and then testing the intended system integration. These are outstanding items, not omitted positive results.
