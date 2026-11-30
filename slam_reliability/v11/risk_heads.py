"""Group-weighted risk estimation, held-record calibration and budget selection."""
from __future__ import annotations

import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.linear_model import LogisticRegression

from .head_data import SEED, feature_matrix

MODELS = ("logistic", "hgb", "threshold")
TARGETS = ("severe", "invalid", "tail")
EDGES = np.array([.01, .05, .10, .25, .50])
BUDGETS = (.02, .05, .10, .20)
TREE = dict(max_iter=16, max_leaf_nodes=7, min_samples_leaf=20, learning_rate=.1,
            early_stopping=False, random_state=SEED)


def weights(group):
    _, index, counts = np.unique(group, return_inverse=True, return_counts=True)
    w = 1. / counts[index]
    return w / w.mean()


def quantile(values, group, q):
    order = np.argsort(values, kind="stable")
    cumulative = weights(group)[order].cumsum()
    return values[order[np.searchsorted(cumulative, cumulative[-1] * q)]]


class Preprocessor:
    def fit(self, frame, groups):
        x = feature_matrix(frame)
        self.median = np.array([quantile(col[ok], groups[ok], .5) if ok.any() else 0.
                                for col in x.T for ok in [np.isfinite(col)]])
        z = self.fill(x)
        self.center = np.average(z, axis=0, weights=weights(groups))
        self.scale = np.sqrt(np.average((z-self.center)**2, axis=0, weights=weights(groups)))
        self.scale[self.scale < 1e-12] = 1.
        return self

    def fill(self, x):
        return np.column_stack((np.where(np.isnan(x), self.median, x), np.isnan(x)))

    def transform(self, frame):
        return np.clip((self.fill(feature_matrix(frame)) - self.center) / self.scale, -8., 8.)


def wilson(rate, effective_n):
    if effective_n == 0:
        return 1.
    z = 1.6448536269514722
    return min(1., (rate + z*z/(2*effective_n) + z*np.sqrt(
        rate*(1-rate)/effective_n + z*z/(4*effective_n**2))) / (1+z*z/effective_n))


def probability(model, x, y, fit, group, score):
    if model == "threshold":
        return score
    labels, w = y[fit], weights(group[fit])
    if len(np.unique(labels)) == 1:
        return np.full(len(x), (np.dot(w, labels)+.5)/(w.sum()+1))
    estimator = (LogisticRegression(C=1., max_iter=300, random_state=SEED) if model == "logistic"
                 else HistGradientBoostingClassifier(**TREE))
    estimator.fit(x[fit], labels, sample_weight=w)
    return estimator.predict_proba(x)[:, 1]


def calibrate(raw, y, mask, group):
    w = weights(group[mask])
    labels = y[mask]
    if len(np.unique(labels)) == 1 or np.ptp(raw[mask]) == 0:
        prob = np.full(len(raw), (np.dot(w, labels)+.5)/(w.sum()+1))
    else:
        score = np.log(np.clip(raw, 1e-8, 1) / np.clip(1-raw, 1e-8, 1)).reshape(-1, 1)
        platt = LogisticRegression(C=1., max_iter=300, random_state=SEED)
        platt.fit(score[mask], labels, sample_weight=w)
        prob = platt.predict_proba(score)[:, 1]
    bins = np.searchsorted(EDGES, prob, side="right")
    ub = np.ones(len(EDGES)+1)
    for b in range(len(ub)):
        inside = bins[mask] == b
        if inside.any():
            wb = w[inside]
            ub[b] = wilson(np.average(labels[inside], weights=wb), wb.sum()**2 / (wb @ wb))
    return prob, np.maximum(prob, ub[bins])


def budget_score(safe, severe, invalid, group):
    w = weights(group)
    missed = np.dot(w, safe & severe)
    return (np.dot(w, safe & (severe | invalid)) / w.sum(), missed / max(np.dot(w, severe), 1e-30),
            -np.average(safe, weights=w))


def risk_fold(data, x, masks, tag):
    group = data.meta.sequence.to_numpy()
    covered = data.meta.covered.to_numpy()
    fit, cal, tune = [masks[k] & covered for k in ("fit", "calibration", "tuning")]
    test = masks["test"]
    base = data.x
    applies = (base.correspondences.ge(20) & base.baseline_jac_condition.le(500)
               & base.baseline_motion_m.notna()).to_numpy()
    count = ((base.correspondences.lt(40).astype(int) + base.baseline_motion_m.gt(.05).astype(int)
              + 2*base.baseline_motion_m.isna().astype(int)).to_numpy())
    monotone = (.5+count) / 5.
    from .candidates import ONLINE
    verified_safe = np.zeros_like(data.loss, dtype=bool)
    upper = np.ones_like(data.loss)
    raw, rules = [], []
    for j, action in enumerate(ONLINE):
        delta = data.loss[:, j] - data.loss[:, 0]
        tail_cut = max(0., quantile(delta[fit], group[fit], .90))
        ys = [data.loss[:, j] > data.loss[:, 0]+.001, data.valid[:, j] == 0, delta > tail_cut]
        for model in MODELS:
            block = data.meta.loc[test, ["sequence", "pair", "motion", "covered"]].copy()
            block = block.assign(**tag, action=action, model=model, tail_cut=tail_cut,
                                 delta=delta[test], applicable=applies[test])
            bounds = []
            for name, y in zip(TARGETS, ys, strict=True):
                point = probability(model, x, y, fit, group, monotone)
                p, high = calibrate(point, y, cal, group)
                block[name] = np.where(covered[test], y[test], np.nan)
                block[f"p_{name}"], block[f"upper_{name}"] = p[test], high[test]
                bounds.append(high)
            bound = np.maximum(bounds[0], bounds[1])
            scores = []
            for budget in BUDGETS:
                admitted = applies & (bound <= budget)
                score = budget_score(admitted[tune], ys[0][tune], ys[1][tune], group[tune])
                scores.append((*score, budget))
            best = min(scores)[-1]
            for mass, miss, neg_cover, budget in scores:
                rules.append(dict(**tag, action=action, model=model, budget=budget, unsafe_mass=mass,
                                  missed_severe_fraction=miss, coverage=-neg_cover, selected=budget == best,
                                  tuning_pairs=int(tune.sum()), tail_cut=tail_cut))
            admitted = applies & (bound <= best)
            if model == "logistic":
                verified_safe[:, j], upper[:, j] = admitted, bound
            raw.append(block.assign(budget=best, safe=admitted[test]))
    return verified_safe, upper, pd.concat(raw, ignore_index=True), rules


def calibration(y, p):
    bins = np.searchsorted(EDGES, p, side="right")
    rows = []
    for i in range(len(EDGES)+1):
        selected = bins == i
        rows.append(dict(bin=i, count=int(selected.sum()), events=int(y[selected].sum()),
                         predicted_sum=p[selected].sum()))
    ece = sum(abs(r["events"]-r["predicted_sum"]) for r in rows)/len(y)
    return np.square(y-p).mean(), ece, rows


def risk_metrics(raw):
    metrics, bins, curves = [], [], []
    scored = raw[raw.covered]
    for (design, model), block in scored.groupby(["design", "model"]):
        groups = [("overall", "all", block)]
        for field in ("action", "sequence", "motion"):
            groups += [(field, name, g) for name, g in block.groupby(field)]
        for dimension, name, g in groups:
            key = dict(design=design, model=model, dimension=dimension, group=name)
            unsafe = g.severe.eq(1) | g.invalid.eq(1)
            for target in TARGETS:
                y, p = g[target].to_numpy(), g[f"p_{target}"].to_numpy()
                brier, ece, rows = calibration(y, p)
                total, missed = int(y.sum()), int(y[g.safe].sum())
                metrics.append(dict(**key, target=target, scored=len(g), positives=total, missed=missed,
                                    recall=1-missed/total if total else np.nan,
                                    safe=int(g.safe.sum()), false_safe=int((unsafe & g.safe).sum()),
                                    false_safe_rate=unsafe[g.safe].mean(), brier=brier, ece=ece))
                bins.extend(dict(**key, target=target, **r) for r in rows)
            for budget in BUDGETS:
                selected = g.applicable & (g[["upper_severe", "upper_invalid"]].max(axis=1) <= budget)
                curves.append(dict(**key, budget=budget, scored=len(g), admitted=int(selected.sum()),
                                   coverage=selected.mean(), false_safe=int(unsafe[selected].sum()),
                                   severe_admitted=int(g.severe[selected].sum()), invalid_admitted=int(g.invalid[selected].sum()),
                                   severe_total=int(g.severe.sum()), invalid_total=int(g.invalid.sum())))
    return tuple(pd.DataFrame(v) for v in (metrics, bins, curves))
