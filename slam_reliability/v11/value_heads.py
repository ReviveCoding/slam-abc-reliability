"""First-action advantage conditional on a fixed M continuation."""
from __future__ import annotations

import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingRegressor
from sklearn.linear_model import Ridge

from .candidates import ONLINE
from .head_data import COMPONENTS, HORIZONS
from .risk_heads import TREE, quantile, weights

MODELS = ("ridge", "hgb", "motion_bin", "full_rate")


def estimate(model, x, y, fit, group, strata):
    if not fit.any():
        return np.full(len(x), np.nan)
    w = weights(group[fit])
    if model in ("motion_bin", "full_rate"):
        pred = np.full(len(x), np.average(y[fit], weights=w))
        for level in np.unique(strata[fit]):
            included = fit & (strata == level)
            pred[strata == level] = np.average(y[included], weights=weights(group[included]))
        return pred
    if np.ptp(y[fit]) <= 1e-18:
        return np.full(len(x), np.average(y[fit], weights=w))
    estimator = Ridge(alpha=10.) if model == "ridge" else HistGradientBoostingRegressor(**TREE)
    estimator.fit(x[fit], y[fit], sample_weight=w)
    return estimator.predict(x)


def value_fold(data, labels, x, safe, masks, tag):
    group = data.meta.sequence.to_numpy()
    test = masks["test"]
    motion = np.digitize(data.x.baseline_motion_m.fillna(np.inf), [.01, .05])
    historical = np.digitize(data.full_rate, [.25, .75])
    heads = {h: {k: np.full_like(data.loss, np.nan) for k in (*MODELS, "lower", "ungated")}
             for h in HORIZONS}
    raw, fits = [], []
    for h, (targets, losses) in labels.items():
        for j, action in enumerate(ONLINE):
            eligible = safe[:, j] | (action == "M")
            for c, component in enumerate(COMPONENTS):
                y = targets[:, j, c]
                available = np.isfinite(y)
                fit = masks["fit"] & eligible & available
                cal = masks["calibration"] & eligible & available
                row = data.meta.loc[test, ["sequence", "pair", "motion", "covered"]].assign(
                    **tag, action=action, horizon=h, component=component, eligible=eligible[test],
                    window=np.isfinite(targets[test, j, 2]), target=y[test], endpoint=losses[test, j, c])
                for model in MODELS:
                    pred = (np.zeros(len(x)) if action == "M" else
                            estimate(model, x, y, fit, group, historical if model == "full_rate" else motion))
                    row[model] = pred[test]
                    if component == "combined":
                        heads[h][model][:, j] = pred
                penalty = np.nan
                if component == "combined":
                    ridge = heads[h]["ridge"][:, j]
                    if action == "M":
                        penalty = 0.
                    elif fit.any() and cal.any():
                        penalty = max(0., quantile(ridge[cal]-y[cal], group[cal], .8))
                    lower = ridge - penalty
                    ungated = (np.zeros(len(x)) if action == "M" else
                               estimate("ridge", x, y, masks["fit"] & available, group, motion))
                    heads[h]["lower"][:, j], heads[h]["ungated"][:, j] = lower, ungated
                    row["lower"], row["ungated"] = lower[test], ungated[test]
                fits.append(dict(**tag, action=action, horizon=h, component=component, fit_rows=int(fit.sum()),
                                 fit_records=len(set(group[fit])), calibration_rows=int(cal.sum()),
                                 lower_residual=penalty, status="identity" if action == "M" else
                                 "fitted" if fit.any() else "empty_safe_fit"))
                raw.append(row)
    return heads, pd.concat(raw, ignore_index=True), fits


def value_metrics(raw):
    metrics, bins, dispatched = [], [], []
    for (design, h, component), block in raw.groupby(["design", "horizon", "component"]):
        eligible = block[block.eligible & block.window].copy()
        eligible["order"] = eligible.action.map({a: i for i, a in enumerate(("M", *(a for a in ONLINE if a!="M")))})
        eligible.sort_values(["sequence", "pair", "order"], inplace=True)
        keys = ["sequence", "pair"]
        eligible["best"] = eligible.groupby(keys).target.transform("max")
        for model in MODELS:
            tag = dict(design=design, horizon=h, component=component, model=model)
            finite = eligible[eligible[model].notna()]
            chosen = finite.loc[finite.groupby(keys)[model].idxmax()].copy()
            chosen["correct"] = np.where(chosen.target.notna(), chosen.target.eq(chosen.best), np.nan)
            dispatched.append(chosen[[*keys, "motion", "action", "target", "endpoint", "correct"]].assign(**tag))
            valid = finite.dropna(subset=["target"])
            for dimension in ("all", "sequence", "motion"):
                groups = [("all", valid)] if dimension == "all" else valid.groupby(dimension)
                for name, group in groups:
                    pred, y = group[model], group.target
                    dispatch = chosen if dimension == "all" else chosen[chosen[dimension] == name]
                    rho = pred.rank().corr(y.rank()) if pred.nunique()>1 and y.nunique()>1 else np.nan
                    metrics.append(dict(**tag, dimension=dimension, group=name, scored=len(y),
                                        mae=(pred-y).abs().mean(), rank_correlation=rho,
                                        dispatch_windows=len(dispatch), dispatch_scored=int(dispatch.endpoint.count()),
                                        top_scored=int(dispatch.correct.count()), top_accuracy=dispatch.correct.mean(),
                                        realized_endpoint=dispatch.endpoint.mean(), realized_value=dispatch.target.mean()))
            for b, g in valid.groupby(np.digitize(valid[model], [-.001, -.0001, 0., .0001, .001])):
                bins.append(dict(**tag, bin=int(b), count=len(g), mean_predicted=g[model].mean(),
                                 mean_observed=g.target.mean()))
    metrics = pd.DataFrame(metrics)
    key = ["design", "horizon", "component", "dimension", "group"]
    for model in ("motion_bin", "full_rate"):
        base = metrics[metrics.model == model].set_index(key)
        matches = base.reindex(pd.MultiIndex.from_frame(metrics[key]))
        metrics[f"mae_reduction_vs_{model}"] = matches.mae.to_numpy() - metrics.mae
        metrics[f"endpoint_reduction_vs_{model}"] = matches.realized_endpoint.to_numpy() - metrics.realized_endpoint
    return metrics, pd.DataFrame(bins), pd.concat(dispatched, ignore_index=True)
