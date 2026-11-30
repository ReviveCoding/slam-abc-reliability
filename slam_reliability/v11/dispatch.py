"""Constrained dispatch and exact physical-pair and composed-window denominators."""
from __future__ import annotations

import numpy as np
import pandas as pd

from .candidates import ONLINE
from .head_data import HORIZONS, endpoint_parts
from .risk_heads import weights

CONVERSIONS = (.0001, .001)
M = ONLINE.index("M")
FIXED = ("N", "M", "H", "F")


def maximum(scores):
    """Always offer fallback M at zero. An exact tie prefers fallback."""
    values = np.where(np.isfinite(scores), scores, -np.inf)
    values[:, M] = 0.
    ix = values.argmax(axis=1)
    return np.where(values.max(axis=1) > 0., ix, M)


def smooth(meta, scores, raw):
    chosen = raw.copy()
    for ix in meta.groupby("sequence", sort=False).indices.values():
        previous = M
        for i in ix:
            current = raw[i]
            if scores[i, previous] > 0 and scores[i, previous] >= scores[i, current] - .000001:
                chosen[i] = previous
            previous = chosen[i]
    return chosen


def dispatch_fold(data, safe, upper, heads, masks, tag):
    n = len(data.meta)
    row = np.arange(n)
    seq = data.meta.sequence.to_numpy()
    covered = data.meta.covered.to_numpy()
    fit = masks["fit"] & covered
    tune = masks["tuning"] & covered
    test = masks["test"]
    cost = np.average(data.extra[fit], axis=0, weights=weights(seq[fit]))
    relative = cost-cost[M]
    def horizon_mean(field):
        return (heads[5][field]+heads[10][field])/2
    lower = horizon_mean("lower")
    scores, grids = [], []
    for conversion in CONVERSIONS:
        score = np.where(safe, lower-conversion*relative, -np.inf)
        score[:, M] = 0.
        raw = maximum(score)
        chosen = smooth(data.meta, score, raw)
        loss = data.loss[row, chosen]
        valid = data.valid[row, chosen]
        rank = (int((loss[tune] > data.loss[tune, 0]+.001).sum()), int((valid[tune] == 0).sum()),
                np.average(loss[tune], weights=weights(seq[tune])), conversion)
        grids.append(dict(**tag, conversion=conversion, severe=rank[0], failures=rank[1],
                          mean_loss=rank[2], tuning_pairs=int(tune.sum())))
        scores.append((rank, score, raw, chosen))
    rank, score, raw, chosen = min(scores, key=lambda s: s[0])
    for g in grids:
        g["selected"] = g["conversion"] == rank[-1]
    costs = [dict(**tag, action=a, fit_extra_s=v, relative_to_M_s=v-cost[M])
             for a, v in zip(ONLINE, cost, strict=True)]
    policies = {"constrained": chosen, "pre_smoothing": raw,
                "value_only": maximum(horizon_mean("ungated")),
                "simple_regime": maximum(np.where(safe, horizon_mean("motion_bin"), np.nan)),
                "full_use_rate": maximum(np.where(safe, horizon_mean("full_rate"), np.nan))}
    strength = np.array([0., 0., .25, .50, .75, 1., .51, 1.01])
    policies["risk_only"] = maximum(np.where(safe, strength, np.nan))
    policies.update({a: np.full(n, ONLINE.index(a)) for a in FIXED})
    for profile in ("balanced", "gain"):
        policies[profile.capitalize()] = np.where(data.modes[f"{profile}_mode"]=="F", ONLINE.index("F"), ONLINE.index("H"))
    policies.update({k: v[0] for k, v in data.trust.items()})
    for name, menu in (("pair_greedy", FIXED), ("pair_oracle", ONLINE)):
        cols = [ONLINE.index(a) for a in menu]
        best = np.array(cols)[np.argmin(data.loss[:, cols], axis=1)]
        policies[name] = np.where(covered, best, -1)
    base = data.meta.loc[test].assign(**tag)
    outputs = []
    for name, choices in policies.items():
        offline = name in ("pair_greedy", "pair_oracle")
        action = np.asarray(ONLINE)[choices]
        runtime = data.common_cost + data.extra[row, choices]
        if name in FIXED:
            runtime = data.direct[row, choices]
        elif name in ("Balanced", "Gain"):
            runtime = data.profile_cost
        elif name in data.trust:
            runtime = data.trust[name][1]
        elif offline:
            runtime = np.full(n, np.nan)
        frame = base.assign(policy=name, action=np.where(choices >= 0, action, "")[test],
                            loss=data.loss[row, choices][test], valid=data.valid[row, choices][test],
                            severe=np.where(covered, data.loss[row, choices]>data.loss[:, 0]+.001, np.nan)[test],
                            measured_geometry_s=runtime[test])
        if name == "constrained":
            frame["raw_action"] = np.asarray(ONLINE)[raw[test]]
            frame["safe_mask"] = (safe[test] * (1 << np.arange(len(ONLINE)))).sum(axis=1)
            frame["selected_upper"] = upper[row, choices][test]
            frame["selected_lower"] = lower[row, choices][test]
            frame["score"] = score[row, choices][test]
            frame["conversion"] = rank[-1]
            frame["fit_relative_s"] = relative[choices[test]]
            frame["fallback"] = (choices[test] == M)
        outputs.append(frame)
    return pd.concat(outputs, ignore_index=True), grids, costs


def evaluation(data, decisions):
    records, windows = [], []
    objective = data.objectives.set_index(
        ["sequence", "horizon", "constraint", "start_pair"], verify_integrity=True).sort_index()
    names = data.meta.groupby("sequence").indices
    for (design, name, policy), g in decisions.groupby(["design", "sequence", "policy"]):
        g = g.sort_values("pair")
        indices = names[name]
        if not np.array_equal(g.pair, np.arange(1, 240)):
            raise ValueError("missing held-out physical denominator")
        ix = pd.Index(ONLINE).get_indexer(g.action)
        covered = g.covered.to_numpy()
        if (ix[covered] < 0).any():
            raise ValueError("missing or denied held-out action")
        endpoint = data.poses[indices, ix]
        m, base = data.loss[indices[covered], M], data.loss[indices[covered], 0]
        scored = g[covered]
        tag = dict(design=design, sequence=name, motion=g.motion.iloc[0], policy=policy)
        rec = dict(**tag, scheduled=len(g), pairs=len(scored), loss_sum=scored.loss.sum(),
                   mean_pair_loss=scored.loss.mean(), gain_vs_M=(m-scored.loss).sum()/max(m.sum(),1e-30),
                   harm_pairs=int((scored.loss > base).sum()), severe_pairs=int(scored.severe.sum()),
                   failures=int(scored.valid.eq(0).sum()), full_rate=scored.action.eq("F").mean(),
                   runtime_s=scored.measured_geometry_s.mean())
        for h in HORIZONS:
            n = len(g)-h+1
            pose = endpoint[:n].copy()
            ref = data.refs[indices[:n]].copy()
            for k in range(1, h):
                pose = pose @ endpoint[k:k+n]
                ref = ref @ data.refs[indices[k:k+n]]
            valid_ref = np.isfinite(ref[:, 0, 0])
            oracle = objective.loc[(name, h, "no_severe_pair_vs_N")].sort_index()
            if not (np.array_equal(oracle.index, np.arange(1,n+1))
                    and np.array_equal(oracle.oracle_loss.notna(), valid_ref) and valid_ref.any()):
                raise ValueError("missing or misaligned horizon denominator")
            parts = endpoint_parts(pose, ref)
            failed = ~np.isfinite(pose[:, 0, 0])
            parts[~valid_ref] = np.nan
            windows.append(pd.DataFrame(dict(**tag, horizon=h, start_pair=oracle.index, covered=valid_ref,
                failed=np.where(valid_ref, failed, np.nan), translation_sq=parts[:, 0], rotation_sq=parts[:, 1],
                loss=parts[:, 2], constrained_oracle=oracle.oracle_loss.to_numpy())))
            rec[f"h{h}_loss"] = parts[valid_ref, 2].mean()
            rec[f"h{h}_windows"] = int(valid_ref.sum())
        records.append(rec)
    return pd.DataFrame(records), pd.concat(windows, ignore_index=True)


def promotion(records, windows, expected):
    results = {}
    for design in ("LORO", "LORGO"):
        r = records[records.design == design]
        def select(policy):
            g = r[r.policy == policy].set_index("sequence", verify_integrity=True).sort_index()
            required = ["pairs","gain_vs_M","severe_pairs","failures", "h5_windows","h5_loss",
                        "h10_windows","h10_loss"]
            if (list(g.index) != expected or not np.isfinite(g[required]).all().all()
                    or g[["pairs","h5_windows","h10_windows"]].le(0).any().any()):
                raise ValueError("missing promotion denominator")
            return g
        s, m, h = map(select, ("constrained", "M", "H"))
        counts = ["pairs","h5_windows","h10_windows"]
        if not s[counts].equals(m[counts]) or not s[counts].equals(h[counts]):
            raise ValueError("unmatched promotion denominators")
        positive = s.gain_vs_M.clip(lower=0)
        share = positive.max()/positive.sum() if positive.sum() else None
        checks = dict(nonnegative_each=bool(s.gain_vs_M.ge(0).all()), failures_each=bool((s.failures<=m.failures).all()),
                      severe_each=bool((s.severe_pairs<=m.severe_pairs).all()),
                      worst_gain_exceeds_H=bool(s.gain_vs_M.min()>h.gain_vs_M.min()),
                      gain_concentration=bool(share is not None and share <= .5))
        retention = {}
        for horizon in (5,10):
            win = windows[(windows.design==design) & (windows.policy=="constrained") & (windows.horizon==horizon)]
            groups = win.groupby("sequence").constrained_oracle
            if not np.array_equal(groups.count().reindex(expected), s[f"h{horizon}_windows"]):
                raise ValueError("oracle coverage differs from selector")
            oracle = groups.mean().mean()
            base, selected = m[f"h{horizon}_loss"].mean(), s[f"h{horizon}_loss"].mean()
            fraction = (base-selected)/(base-oracle) if base>oracle else None
            checks[f"h{horizon}_strict_improvement"] = bool(selected < base)
            checks[f"h{horizon}_retention"] = fraction is None or bool(fraction >= .8)
            retention[str(horizon)] = dict(M=base, selected=selected, oracle=oracle, fraction=fraction)
        results[design] = dict(checks=checks, all_pass=all(checks.values()), horizons=retention,
                              max_positive_share=share, worst_gain=s.gain_vs_M.min(),
                              worst_H_gain=h.gain_vs_M.min(), severe=int(s.severe_pairs.sum()),
                              failures=int(s.failures.sum()), negative_records=int((s.gain_vs_M<0).sum()))
    return results
