## Appendix B. Mathematical Derivation Checks

This appendix separates algebraic validity, numerical solution accuracy, and the validity of supplied uncertainty models. Establishing one does not establish the others. Symbols follow Sections 4 and 5. [E33–E37]

### B.1 From quadratic loss to the moment bound

Expanding the loss for \(e_Q=e_0+GQz\) gives

\[
\mathbb E[e_0^\top We_0-e_Q^\top We_Q]
=-2\mathbb E[e_0^\top WGQz]
-\mathbb E[z^\top QG^\top WGQz].
\]

The trace identity converts the first expectation to \(\operatorname{tr}(CWGQ)\). Because Q is symmetric, only the symmetric part of CWG contributes. The second becomes \(\operatorname{tr}(S_GQM_zQ)\). Neither identity subtracts the means, explaining why centred covariances would change the objective when innovations or baseline errors are biased. [E33]

The uncertainty substitution is valid if \(A-\widehat A\succeq-\epsilon_A I\) and \(\overline M_z-M_z\succeq0\), where \(\overline M_z=\widehat M_z+\epsilon_M I\). Since \(Q\succeq0\), the first condition lower-bounds the linear term. Since \(S_G\succeq0\), the quadratic-term difference is nonnegative:

\[
\operatorname{tr}\{(QS_GQ)(\overline M_z-M_z)\}\ge0.
\]

Thus substituting the larger second moment lowers the gain objective. Positive semidefinite W and \(\overline M_z\) also make the quadratic penalty convex in Q. Together with the convex spectral and trace constraints, this supports the numerical optimization contract. [E33]

A separately justified reference-error radius can enlarge the uncertainty term. Empirical calibration cannot establish its own missing assumptions. A small optimization gap certifies proximity to the supplied problem's optimum; it does not show that the supplied moments bound the true conditional moments. [E08][E33]

### B.2 Support functions, projection, and physical rotation

For weighted error q and action v, the quadratic improvement is \(-2q^\top v-\|v\|^2\). Minimizing over the error set therefore uses its support function in direction v. Support functions add under Minkowski addition. The ellipsoid and ball contribute \(\|S_E^\top v\|\) and \(\eta\|v\|\), respectively. The unbounded subspace contributes infinity unless \(U^\top v=0\). This establishes the finite-bound condition rather than treating an unbounded direction as a low-variance direction. [E33]

For \(q_0=\operatorname{proj}_{\mathcal E}(0)\), convex projection gives \(q_0^\top(q-q_0)\ge0\). Setting \(v=-q_0\) consequently yields improvement at least \(\|q_0\|^2\) for every admissible q. Conversely, the admissible error \(q=q_0\) gives

\[
-2q_0^\top v-\|v\|^2
=\|q_0\|^2-\|v+q_0\|^2
\le\|q_0\|^2.
\]

The matching bounds prove the unconstrained minimax claim for a nonempty closed convex set. They do not establish an improved average loss under a particular data distribution. [E11][E33][R10]

For the physical update, let \(e_r=-\operatorname{Log}(R_0^\top R_{\mathrm{true}})\) and obtain \(d_r\) from the actual endpoint. The rotation exponential's path-length inequality gives

\[
\theta(R_{\mathrm{true}}^\top R_1)
\le\|e_r+d_r\|_2.
\]

The baseline principal angle equals \(\|e_r\|\), while translation errors add exactly under the declared product update. Isotropic rotational weighting therefore transfers the quadratic lower bound to the final pose when the set contains the true weighted error. This is an inequality, not an assumption that rotation logarithms add. Recomputing the capped endpoint preserves the stated evaluation procedure; common scaling does not prove global optimality under separate translation and rotation caps. [E11][E33]

### B.3 Eliminating nuisance and deriving the linear risk

The constraints \(KH=L\) and \(KN_\nu=0\) reduce estimation error to \(KBu+K\epsilon\). Without nuisance annihilation, an unbounded nuisance coefficient could create an arbitrarily large error. After applying a nuisance-removing contrast, estimability requires \(\ker(C_NH)\subseteq\ker(L)\): observationally indistinguishable coefficients must have identical target values. Whitening and scaling support numerical diagnosis without supplying missing identification information. [E35][R07]

For a positive semidefinite output metric \(W_C\) and fixed admissible u, conditional mean-zero noise removes the cross term between leakage and random error. Hence expected weighted squared error equals

\[
\operatorname{tr}(W_CK\Sigma_\epsilon K^\top)
+\|W_C^{1/2}KBu\|_2^2.
\]

Covariance ordering bounds the first term by its value at \(\overline\Sigma\). Maximizing the second over the Euclidean radius-\(\rho\) ball yields \(\rho^2\|W_C^{1/2}KB\|_{\mathrm{op}}^2\), explaining the implemented objective. The noise model, design, and selection must satisfy the stated conditional assumptions. [E35]

The resulting optimum is restricted to signal-preserving linear estimators under that uncertainty model. A primal-dual gap must be accompanied by residual checks on the original constraints; scaling can otherwise hide infeasibility. Neither check validates estimated covariance, uncertain physical labels, or a nonlinear geometry branch. Claims covering all nonlinear estimators or guaranteed final-pose improvement would require additional results. [E35][R08]

### B.4 Paired utility intervals and learned predictions

If each branch satisfies \(U_j^-\le U_j\le U_j^+\), subtraction immediately gives \(U_a^- - U_0^+\le U_a-U_0\le U_a^+ - U_0^-\). The pointwise reference bounds justify the branch intervals. Common checkpoint state, exogenous input, continuation policy, and endpoint define the intended intervention comparison. Missing references widen utility uncertainty rather than establishing failure. [E34]

Replacing either endpoint with a fitted regression prediction breaks the preceding deterministic argument: no pointwise containment follows from minimizing training error. Even separately accurate regressions need not preserve interval ordering or simultaneous coverage after policy selection. The implemented learning experiments therefore evaluate predictions empirically rather than inheriting the reference-based interval guarantee. [E34]

### B.5 Why calibrated margins remain empirical

The value adjustment takes the positive part of the weighted 0.8 quantile of all signed prediction-minus-target residuals. Discarding negative residuals first changes the reference distribution and the margin. The implemented calculation supplies an empirical correction, without a proved coverage statement for future admitted actions. [E26][E37]

Similarly, the Wilson calculation inserts a weighted event rate and \(n_{\mathrm{eff}}=(\sum w)^2/\sum w^2\) into a binomial-style interval formula. This substitution does not create independent Bernoulli trials from correlated frames. Taking the maximum with the calibrated probability, assigning empty bins upper estimate one, and tuning an admission budget do not repair that missing statistical premise. Formal risk-control or finite-sample claims require their own sampling and validation conditions, distinct from solver correctness and descriptive calibration. [E25][E37][R11][R14]
