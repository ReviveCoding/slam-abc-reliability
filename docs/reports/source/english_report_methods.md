## 4. Mathematical Foundations of A/B/C

The three components of SLAM-ABC Reliability address distinct decisions. A determines how a proposed observation update should change a pose estimate under uncertainty. B determines whether an intervention is useful under a specified continuation policy and resource budget. C estimates an observation correction when its training labels contain nuisance effects. Their mathematical contracts explain the development of the project, but they do not constitute a single validated SLAM system. The current candidate selector uses a frozen C correction model; the A and B prototypes and the separate A+C experiment provide additional investigations. [E08][E33–E37]

### 4.1 Coordinates, loss, and the meaning of improvement

A stored relative transformation maps the current camera coordinates into the reference camera coordinates. The implementation therefore inverts the object/reference-to-camera transformation returned by OpenCV PnP. Relative transformations are composed in chronological order. For a valid estimated transformation and its reference, the current evaluation loss is

\[
L(T,T_{\mathrm{ref}})
=\|\Delta t\|_2^2+0.1\,\theta(\Delta R)^2,
\]

where translation is measured in metres and the principal rotation angle in radians. This is a weighted composite pose loss, not a translational RMSE. The current implementation does not truncate valid losses at one. It assigns a loss of 1.0 when a reference is available but the estimate fails; consequently, a valid but inaccurate estimate can have a larger loss than this failure penalty. A missing reference makes the corresponding evaluation objective unavailable while leaving the transition in the chronological execution stream. [E23][E36][E37][R03]

An absolute gain is a difference between two losses. The gains in A and the first-action values introduced in Section 5 are absolute quantities. A recording-relative gain instead divides a loss reduction by that recording's baseline loss. These quantities have different scales and cannot be interchanged. The current severe-loss-increase event is \(L(T^a)>L(T^N)+0.001\), with N denoting the baseline estimate. Although promotion compares severe-event counts against M, the event threshold itself remains relative to N. [E17][E27][E37]

### 4.2 A: observation recovery from conditional moments

The original A formulation writes the updated local error as \(e_Q=e_0+GQz\), where \(e_0\) is the baseline error, \(z\) an observation innovation, and \(G\) a fixed mapping into pose-error coordinates. A symmetric matrix \(Q\) controls the recovered update. With a positive semidefinite task metric \(W\), expanding the difference in expected quadratic losses gives

\[
\Delta(Q)=2\operatorname{tr}(AQ)
-\operatorname{tr}(S_GQM_zQ),\qquad
A=-\operatorname{sym}(CWG),\quad S_G=G^\top WG,
\]

where \(C=\mathbb E[ze_0^\top]\) and \(M_z=\mathbb E[zz^\top]\). These are raw moments. Replacing them with centred covariances would remove bias terms that can determine whether an update helps. [E08][E33]

Under supplied conditional uncertainty bounds for these moments, the implemented objective is

\[
\max_{0\preceq Q\preceq I,\;\operatorname{tr}(Q)\le b}
2\operatorname{tr}[(\widehat A-\epsilon_A I)Q]
-\operatorname{tr}[S_GQ(\widehat M_z+\epsilon_M I)Q].
\]

Sufficient moment conditions are \(\|A-\widehat A\|_{\mathrm{op}}\le\epsilon_A\) and \(M_z\preceq\widehat M_z+\epsilon_M I\), conditional on the state information defining the model. The trace bound limits correction strength. It is not a feature count or a measured computation budget. Full and diagonal matrices use a monotone, restarted accelerated projected-gradient solver; scalar recovery has a closed-form solution. A rank-one alternative searches selected positive eigenvector directions and is a feasible heuristic, not a globally optimal rank-one solver. The implementation returns the zero update when its computed robust objective is negative. This fallback responds to the supplied model, rather than detecting true damage without a reference. [E33]

Reference-label uncertainty contributes a separate radius only under an explicit assumption such as \(\mathbb E[\delta_{\mathrm{ref}}^\top W\delta_{\mathrm{ref}}\mid h]\le\eta^2\). Empirical route-bootstrap radii do not establish that the required conditional moment bounds hold. Similarly, the Frank-Wolfe gap measures numerical optimization error within the declared feasible set, not statistical coverage. An additional minimum-trace representation preserves the effective operator \(GQ\) after optimization; it is algebraic postprocessing, not evidence of a faster reduced solver, and need not preserve observation sparsity. [E08][E33]

### 4.3 A: an error-set contract for the final pose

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

Otherwise, its lower bound is negative infinity. Inconsistent information defining an empty set also causes abstention. [E11][E33]

For a nonempty closed convex set, let \(q_0\) be the projection of the origin onto \(\mathcal E\). The unconstrained minimax action is \(-q_0\), with gain \(\|q_0\|_2^2\). The projection condition gives \(q_0^\top q\ge\|q_0\|_2^2\) for every admissible error, establishing this lower bound; choosing the admissible error \(q_0\) establishes the matching upper bound. This applies standard convex projection geometry. If the set contains the origin, the optimal action is zero: uncertainty without useful directional information cannot justify a nonzero worst-case improvement. [E11][E33][R10]

The implemented physical update is \(p_1=p_0+d_p\), \(R_1=R_0\operatorname{Exp}(d_r)\). Its error coordinates are \(e=[p_0-p_{\mathrm{true}},-\operatorname{Log}(R_0^\top R_{\mathrm{true}})]\). The action is recomputed from the actual endpoints as \([p_1-p_0,\operatorname{Log}(R_0^\top R_1)]\), rather than copied from an internal optimizer twist. A common scaling factor limits translation to 0.03 m and rotation to 0.05 rad, after which the endpoint is evaluated again. Connecting the quadratic bound to physical pose loss requires the set to contain this true principal product-coordinate error, the specified product update, and isotropic rotational weighting. This connection uses the rotation exponential's path-length inequality; it does not assume that finite rotation logarithms add exactly. The claim does not extend automatically to anisotropic rotation metrics, translation-rotation cross terms, or subsequent bundle adjustment. The capped action is not asserted to solve the corresponding block-constrained minimax problem globally. [E11][E33]

The real-image error sets use learned centres and empirical residual shapes and radii. Their actual coverage has no established probability guarantee. The separate A+C selector evaluates candidate endpoints against one common baseline, chooses a positive computed lower bound under the supplied set, and charges candidate-generation work including rejected candidates. It does not add independently accepted A and C increments or equate C coefficient uncertainty with pose-error uncertainty. [E11][E33]

### 4.4 B: intervention effects depend on subsequent policy

B defines an intervention effect by copying the complete checkpoint state, changing only the initial intervention, and continuing both branches under the same policy \(\pi\), exogenous inputs, and terminal time:

\[
D^\pi=Y^{1\rightarrow\pi}-Y^{0\rightarrow\pi}.
\]

Changing the continuation policy changes the target. The initial simulator explicitly represents queued work, processing, reflection into state, cooldown, refusal, and cancellation. Its utility is time during which the output is valid, timely, and sufficiently accurate. This is a controlled scheduling surrogate, not a validated timing model of ORB-SLAM3. [E08][E34]

When the reference error has a justified pointwise bound \(\eta\), an observed reference discrepancy \(e_{\mathrm{ref}}\) guarantees acceptance at threshold \(\tau\) if \(e_{\mathrm{ref}}+\eta\le\tau\), and permits acceptance if \(\max(e_{\mathrm{ref}}-\eta,0)\le\tau\). Integrating these conditions gives utility bounds \(U^-\le U\le U^+\) and the effect interval

\[
[U_a^- - U_0^+,\;U_a^+ - U_0^-].
\]

Missing references contribute zero to the lower utility and the full valid, timely duration to the upper utility. They are not tracking failures. An RMS reference bound cannot replace the required pointwise bound, and regression predictions of these interval endpoints do not inherit their deterministic coverage. [E34]

Later RGB-D experiments allowed at most one learned keyframe intervention above a fixed risk heuristic. Baseline and learned extra insertions shared a budget of \(\lfloor0.2\times\text{evaluation frames}\rfloor\). The copied state included pose, keyframes, history, remaining budget, and failure streak; the unchanged branch had to reproduce its suffix. Real-image utility counted valid, reference-covered time within 0.05 m and 5 degrees, but keyframes became active immediately, so asynchronous deployment-latency improvement was not measured. [E34][E45]

Now-versus-wait experiments compared direct effect regression with separate outcome regression. With identical ridge fitting operators, subtracting two fitted outcomes equals fitting their difference; this is an equivalence control. An earlier intervention-value regressor implemented a custom Huber objective and analytic gradient, using SciPy L-BFGS-B for numerical optimization. The project supplied the regression objective and gradient; SciPy supplied the optimizer. A later hurdle model separated nontrivial-effect probability, positive-effect probability, and magnitude. The wait and gain policies ultimately chose the same checkpoints on the six development recordings examined, leaving the wait model's additional behavioral contribution unestablished. The work therefore supports an intervention-evaluation framework rather than a promoted learned scheduler. [E07][E15][E34][E45]

### 4.5 C: identifiable correction under nuisance and bounded leakage

C uses the fixed-design model

\[
y=H\beta+N_\nu\nu+Bu+\epsilon,\qquad \|u\|_2\le\rho.
\]

The nuisance loading \(N_\nu\) is known exactly, while \(\nu\) is unbounded. Leakage \(Bu\) is bounded; random error is conditionally mean zero with covariance bounded by the supplied positive definite matrix \(\overline\Sigma\). These assumptions apply conditional on the design and selection mechanism. Selection depending on labels cannot simply be ignored. [E35]

To estimate a required functional \(L\beta\), a signal-preserving linear estimator \(Ky\) must satisfy \(KH=L\) and \(KN_\nu=0\). A contrast \(C_N\) removes nuisance when \(C_NN_\nu=0\). The target is estimable only if \(L\) annihilates the null space of \(C_NH\); a partial functional may be estimable even when the full coefficient vector is not. Whitening, column scaling, and numerical SVD implement this check. A small nuisance loading cannot be discarded merely because its numerical magnitude is small, since its coefficient is unbounded. A free physical intercept and a free common anchor offset are confounded unless additional structure identifies them. The structural zero used by the later correction model is therefore an explicit assumption, not information recovered from indistinguishable labels. [E35][R07]

Within this specified linear estimator class, the minimax objective is

\[
\min_{K:\,KH=L,\,KN_\nu=0}
\operatorname{tr}(W_CK\overline\Sigma K^\top)
+\rho^2\|W_C^{1/2}KB\|_{\mathrm{op}}^2.
\]

The trace term represents the random-error contribution; the operator norm represents worst-case bounded leakage. The solver uses a positive semidefinite dual variable with trace at most \(\rho^2\), repeatedly solving constrained best linear unbiased estimation problems with risk matrix \(\overline\Sigma+B U_d B^\top\). A primal-dual gap is checked together with residuals in the original signal and nuisance constraints. Neither convergence nor a small gap verifies the supplied covariance or loading assumptions. Optimality is confined to the declared signal-preserving linear class, not all nonlinear estimators. [E35][R07][R08]

For uncertain scalar loading \(b_0+Dv\), \(\|v\|\le r\), a conservative extension uses

\[
\overline\Sigma+\rho^2\big[(1+\zeta)b_0b_0^\top
+(1+1/\zeta)r^2DD^\top\big],\qquad\zeta>0.
\]

The zero-uncertainty case returns to the nominal expression without unnecessary inflation. This is a risk matrix, not a claim about physical measurement-noise covariance. Likewise, a fixed-branch local pose sensitivity can connect correction uncertainty to a local pose functional, but does not differentiate through hard consensus changes or guarantee final-pose improvement. [E35]

## 5. Candidate Generation and Risk-Value Selection

### 5.1 Frozen observation correction

The current observation model predicts a two-dimensional pixel displacement from

\[
\phi(u,v,z,k)=
[1,k,k(u-c_x)/f_x,k(v-c_y)/f_y,kz/4].
\]

Its intercept is structurally zero, ensuring zero predicted correction at \(k=0\). Here \(k\) is the known strength of the injected corruption. It is not an inferred natural-image bias indicator. The clean detected target pixel identifies the injected component only, rather than providing perfect truth for natural feature localization. [E09][E35]

The deployed experimental coefficients preserve the original robust slopes and replace only the intercept with zero. Array-level comparisons confirmed this relationship for all five archived seed models. The current canonical candidate run uses seed 11; it does not retrain the functional correction estimator. The newly fitted models estimate action risk and first-action value. This distinction separates inherited observation estimation from the latest decision-learning experiments. [E32][E35][E49]

### 5.2 Candidate geometry and what each comparison isolates

Candidate construction starts from the same source 3D points and injected target pixels. The scheduled baseline evaluates 48 explicitly generated six-correspondence subsets, with physical correspondence identifiers determining stable ordering. Each EPnP hypothesis is scored using a 3-pixel threshold. Selection prioritizes inlier count, then clipped squared residual, then schedule order; at least eight inliers are required. All hypotheses are attempted, followed by a 20-iteration LM refinement. The selected pre-refinement mask and post-refinement residuals are recorded separately. [E36]

| Candidate | Pixel modification | Geometry operation and interpretation |
| --- | --- | --- |
| N, baseline | None | Scheduled PnP and baseline LM refinement. |
| M, refinement control | None | Further LM from N's final pose, with N's mask fixed and a calibration-frozen 50-iteration configuration. |
| P25, P50, P75, P100 | Subtract 25%, 50%, 75%, or 100% of the frozen prediction | Each independently starts from N's final pose, fixes N's mask, and uses M's refinement configuration. |
| H, hysteresis refinement | Subtract 50% of the prediction | Start from N's pose; retain baseline inliers up to 4 pixels and admit other points up to 3 pixels, then apply 20-iteration LM refinement. |
| F, full re-estimation | Subtract 100% of the prediction | Re-evaluate the same scheduled subsets on corrected pixels, permitting a different winning hypothesis and consensus. |
| True-injection diagnostics | Subtract known injected displacement | Four fixed-mask strengths and one full re-estimation diagnostic; excluded from deployable actions. |

The eight legal actions are N, M, four P variants, H, and F. M isolates additional optimization from pixel correction. P100 and F use the same correction strength but different consensus procedures; P50 and H differ in mask updating. The four partial corrections are independent refinements, not a sequence of increasingly corrected poses. H's hysteresis concerns membership relative to the current pair's baseline mask, not an inlier history carried across frames. [E23][E37]

M, P, and H inherit N's hypothesis identifier. Matching identifiers therefore do not prove independently selected hypotheses or unchanged geometry. These actions also depend on a valid baseline, whereas F can attempt its own solve. Within scheduled comparisons, N and F share the actual physical subset schedule. Standard OpenCV baselines share immutable inputs and declared per-pair seeds, but can use different sample sizes, iteration counts, and internal schedules. A common seed alone does not make all solvers' samples identical. [E19][E23][E36][E37]

Earlier alternatives explored scale-adaptive thresholds, soft inlier weights, robust weighted Gauss-Newton, and temporal disagreement rules. Soft weighting used sigmoid inlier membership with different entry and retention thresholds, combined with a Huber residual penalty; scale estimates used median absolute deviations and clipping. This changed the optimization objective as well as the correspondence treatment. Frozen temporal profiles instead compared the translation and principal-rotation disagreement between H and F, required repeated entry or exit evidence, and tracked an exponentially smoothed direction. Their six-dimensional direction cosine mixed translation and rotation units and was a diagnostic feature, not a covariance-calibrated distance. [E13–E15][E36]

These alternatives did not establish consistent superiority over simpler fixed correction. A separate computation pre-gate tried to avoid unnecessary F solves; it addressed computation allocation, whereas the current risk gate controls action admission. Neither the historical soft-weighted solver nor the pre-gate is the current primary selection algorithm. [E06][E07][E12–E15][E45]

### 5.3 Information boundaries and fitting roles

The primary models use nine quantities available before the current action: correspondence count; median, 10th-percentile, and 90th-percentile depth; median optical flow; baseline projection-Jacobian condition; baseline translation and rotation magnitudes; and the preceding baseline translation magnitude. They exclude recording identity, pair index, candidate success or loss, reference pose, and future-window availability. A separate comparator uses only the preceding eight Balanced-policy modes to estimate historical F usage. [E17][E37]

Leave-one-recording-out evaluation has ten outer folds, each with five fitting, two calibration, two tuning, and one evaluation recording. Leave-one-motion-group-out evaluation has five outer folds, each holding out two recordings and allocating the remainder as four fitting, two calibration, and two tuning recordings. Deterministic hashed identifier ordering assigns the inner roles. Overlapping windows remain within their recording's role. [E17][E27][E37]

Record-balanced weights give every fitting recording equal total weight. Fitting data alone determine weighted-median imputation, nine missingness indicators, and weighted centring and scaling; the resulting 18 dimensions are clipped to [-8,8]. Infinite inputs are rejected rather than silently treated as ordinary missing observations. These controls prevent specific computational leakage paths, but all ten recordings had already entered project development. Outer folds do not turn them into new confirmatory data. [E16][E17][E37]

### 5.4 Action risk and empirical admission

Each action has models for severe increase, invalidity, and a tail event. The tail threshold is the larger of zero and the fitting recordings' weighted 90th percentile of \(L_a-L_N\). The primary model is L2-regularized logistic regression with \(C=1\), 300 maximum iterations, and seed 110101. Comparators use a small histogram gradient-boosting model or a threshold score derived from correspondence support and motion. The boosting configuration has 16 iterations, at most seven leaves, minimum leaf size 20, learning rate 0.1, and no early stopping. The threshold comparator adds indicators for fewer than 40 correspondences, translation above 0.05 m, and missing translation, with respective weights 1, 1, and 2, then adds 0.5 and divides by five. [E17][E25][E37]

Separate calibration recordings fit a sigmoid mapping to raw logits. Single-class labels or constant raw probabilities instead produce the smoothed constant \((\sum wy+0.5)/(\sum w+1)\). Calibrated probabilities are binned at 0.01, 0.05, 0.10, 0.25, and 0.50. The weighted event rate and effective count

\[
n_{\mathrm{eff}}=(\sum w)^2/\sum w^2
\]

enter a one-sided 95% Wilson calculation. An empty bin has upper estimate one. The implemented event upper estimate is the maximum of the calibrated probability and its bin's Wilson upper estimate. [E25][E37]

An action passes admission only when the larger severe and invalidity upper estimate is within the chosen risk budget, correspondence count is at least 20, baseline Jacobian condition is at most 500, and baseline motion is finite. Tail predictions are diagnostic and do not directly enter this gate. Budgets 0.02, 0.05, 0.10, and 0.20 are compared on tuning recordings by accepted unsafe mass, missed-severe fraction, greater coverage, and smaller budget, in that order. Unsafe admission means a severe or invalid action was allowed. Its rate divides by admitted action opportunities and is unavailable, rather than zero, when none were admitted. [E17][E37]

These are empirical admission rules. Weighted effective counts do not remove temporal dependence, and Wilson estimates do not provide pointwise or distribution-free safety for selected actions on correlated frames. Risk-control results requiring separate sampling and testing assumptions cannot be transferred merely because the system uses calibration. [E17][E25][R11][R14]

### 5.5 First-action value and its conservative adjustment

For horizons \(H\in\{3,5,10\}\), the target changes only the first action and uses M for the remaining \(H-1\) transitions:

\[
V_H(t,a)=
L\!\left(\prod_{j=0}^{H-1}T^M_{t+j},\prod_{j=0}^{H-1}T^{\mathrm{ref}}_{t+j}\right)
-L\!\left(T^a_t\prod_{j=1}^{H-1}T^M_{t+j},\prod_{j=0}^{H-1}T^{\mathrm{ref}}_{t+j}\right).
\]

Both products contain exactly H chronological transitions. A positive value means an absolute composite-loss reduction relative to all-M continuation. It is neither an optimal action-value function nor the return of the policy that repeatedly selects new actions. Separate heads predict squared translation, squared rotation, and composite-loss differences. Missing-reference windows have unavailable targets. Failed paths receive composite loss 1.0; component differences require both endpoints to be valid. Two failed paths can therefore yield zero composite value without equivalent valid geometry. [E26][E37]

Primary ridge regression uses regularization 10 and fits only valid-target rows that pass that action's risk gate; M remains eligible with exactly zero relative value. Comparators include the small boosting model, translation-magnitude bins split at 0.01 and 0.05 m, and historical F-use bins split at 0.25 and 0.75. An unsupported bin backs off to its fitting-population mean; an action with no fitting observations remains unavailable. The value-only comparison fits available targets without the risk-admission restriction. [E26][E37]

On eligible calibration rows, define the signed residual \(r=\widehat V_H-V_H\). The lower estimate is

\[
\underline V_H=\widehat V_H-
\max\{0,Q^{\mathrm{record}}_{0.8}(r)\}.
\]

The quantile uses all signed residuals before taking its positive part. It is not the quantile after discarding negative residuals. This empirical subtraction is not a guaranteed confidence interval. Actions lacking fitting or calibration support cannot supply an admissible lower estimate and are excluded from constrained dispatch. [E26][E37]

### 5.6 Cost, fallback, and the limits of diagnostic regret

For admitted actions, dispatch uses

\[
s_t(a)=\tfrac12\{\underline V_5(t,a)+\underline V_{10}(t,a)\}
-\lambda\{\bar c_{\mathrm{fit}}(a)-\bar c_{\mathrm{fit}}(M)\}.
\]

Costs are record-balanced fitting averages of incremental geometry work. The tuning candidates \(\lambda=0.0001\) and 0.001 have units of composite loss per second and are ranked by severe count, failure count, mean pair loss, and then lambda. M is always available with score zero; missing or nonpositive alternatives lead to M. This fallback does not guarantee successful pose estimation. Positive exact ties follow declared action order. Temporal smoothing retains the previous action only if it remains admitted, positive, and within \(10^{-6}\) of the winner, so smoothing cannot restore a currently rejected action. [E27][E37]

The diagnostic decomposition uses immediate pair loss:

\[
R_{\mathrm{gate}}=\min_{a\in\mathcal A_{\mathrm{allowed}}}L_a
-\min_{a\in\mathcal A_{\mathrm{legal}}}L_a,
\qquad
R_{\mathrm{selection}}=L_{a_{\mathrm{chosen}}}
-\min_{a\in\mathcal A_{\mathrm{allowed}}}L_a.
\]

These are not horizon-value regrets. The second difference includes the effects of horizon objectives, cost, and smoothing as well as prediction ranking. Consequently, it cannot by itself establish a causal value-model error. Likewise, counts of winner changes after a margin, cost, or smoothing stage describe sequential decision sensitivity, not a complete policy ablation. [E28][E37]

## 6. Implementation and Technical Capabilities

### 6.1 Component ownership and interfaces

The implementation separates observation construction, candidate geometry, offline targets, learned decisions, and audit artifacts. This separation permits a candidate transformation to be traced to physical correspondences and a selected action to its permitted inputs, predictions, calibration, and configuration. Reference poses belong to target construction and evaluation; they are excluded from decision-model features. The current experiment evaluates selection over stored candidates and therefore does not establish an integrated live-system execution benchmark. [E23][E27][E30][E37]

| Layer | Project-specific implementation | External numerical functionality |
| --- | --- | --- |
| A/B/C contracts | Moment and error-set objectives, nuisance constraints, state copying, utility accounting, functional estimability checks | NumPy/SciPy linear algebra and optimization primitives. |
| RGB-D geometry | Data association and caches, physical-ID sampling schedules, candidate masks, correction branches, failure and cost records | OpenCV ORB, Hamming matching, EPnP, PnP variants, and LM refinement. |
| Risk and value decisions | Feature allowlist, recording folds, preprocessing roles, targets, calibration, admission, costs, fallback, and chronological state | scikit-learn regression, classification, and boosting estimators. |
| Evaluation and portability | Transformation conventions, retained failures and reference gaps, hashes, independent aggregation, release and restore receipts | Standard serialization, test and CI tools; Open3D for separate direct-odometry comparisons. |

This attribution places the contribution in the problem contracts, experimental controls, selection architecture, and auditable implementation. It does not claim a new ORB detector, EPnP solver, generic regression algorithm, or complete mapping system. ORB-SLAM2 and ORB-SLAM3 provide useful reference points for the mapping and integration capabilities outside the present backend's demonstrated scope. [E33–E40][R03][R12][R13][R15]

### 6.2 Observation handling and numerical safeguards

The RGB-D backend uses ORB with up to 1,800 features and FAST threshold 15, Hamming two-neighbour matching, a ratio below 0.75, and unique target correspondences. Depth is converted using the scale 5,000 and retained between 0.2 and 6 m. The experimental intrinsics are \(f_x=f_y=525\), \(c_x=319.5\), and \(c_y=239.5\). These configured values describe the evaluated pipeline; they are not a universal calibration for arbitrary cameras. [E35][E36][R02]

Explicit scheduling addresses a concrete reproducibility problem: setting a library's global random seed did not sufficiently establish the sampled hypotheses. Stable physical identifiers, declared subset generation, complete hypothesis evaluation, and deterministic tie handling make the scheduled comparisons inspectable. This does not equalize native OpenCV or direct-odometry computation budgets. The initial backend's 120-iteration OpenCV RANSAC, the scheduled baseline, and M's additional 50-iteration refinement are separate configurations. [E19][E36]

Finite-value, positive-depth, support, rotation, and transformation checks reject invalid geometry. Nuisance estimation checks original constraint residuals after scaling; error-set selection uses declared numerical tolerances for rank and orthogonality. Such checks establish implementation contracts within floating-point arithmetic. They are not interval-arithmetic proofs or evidence that the data-generating assumptions are true. Missing references remain distinct from solver failure, and chronological state is retained across unevaluated transitions. [E33][E35–E38]

### 6.3 Runtime scope, verification, and portable execution

The locked current environment records CPython 3.11.9, NumPy 2.2.6, SciPy 1.16.3, pandas 2.3.2, scikit-learn 1.9.1, OpenCV 4.10.0, Open3D 0.19.0, and pytest 9.2.0. Earlier experiments recorded Python 3.12.14 on Linux with OpenCV 4.13.0. Environment readback verifies the current dependency combination and compatibility records; it does not retrospectively identify the executable of every original benchmark process. [E22][E39]

Geometry timing includes the instrumented candidate-generation stages and supports the declared cost term. It omits a complete measurement of context construction, feature preparation, model inference, and integrated execution. The available values therefore cannot establish end-to-end latency, throughput, or production memory requirements. Candidate reuse in offline analysis must also be distinguished from the cost of generating candidates in a deployed system. [E27][E37]

Recorded tests and independent audits check feature restrictions, fold isolation, deterministic behavior, failure and target handling, saved predictions, action choices, aggregation, and input correspondence. Successful tests and CI establish software consistency for their covered contracts; they do not demonstrate improved SLAM performance or validate uncertainty assumptions. The current development decision remains No-go, and further repeats, new confirmation, local bundle adjustment, and native SLAM integration have not been promoted. [E29–E31][E42]

The portable workspace preserves code history, data, frozen models, results, a Windows x64 runtime, and restore instructions. Same-device restoration and data verification are recorded, while continuation on a different computer remains unverified. Legacy geometry runners do not automatically adopt the relocated data adapter, so a full raw-image rerun must explicitly use the verified paths. Private assets, the numerical dependency lock, and separately preserved imagery remain necessary external conditions for reproduction. [E31][E39–E41]
