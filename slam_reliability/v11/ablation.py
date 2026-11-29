"""Fold-local selection and endpoint-value scoring for the deterministic action grid."""
from __future__ import annotations

import numpy as np
import pandas as pd

from .candidates import ONLINE, PARTIAL
from .online import DYNAMIC, FAMILIES, KEY, LIMITS, choose
from .oracles import pair_losses, severe
from .evidence import decode

ORDER = ("severe_pairs", "failures", "worst_record_loss", "horizon_loss", "mean_pair_loss", "runtime_s")


def window_scores(pair_numbers, poses, refs, horizon):
    """Score every fully covered contiguous window. A failed transform propagates a single penalty."""
    n = len(refs) - horizon + 1
    if n <= 0:
        return np.empty(0, int), np.empty(0)
    contiguous = pair_numbers[horizon - 1:] - pair_numbers[:n] == horizon - 1
    endpoint = reference = np.broadcast_to(np.eye(4), (n, 4, 4))
    for offset in range(horizon):
        endpoint = endpoint @ poses[offset:offset + n]
        reference = reference @ refs[offset:offset + n]
    return pair_numbers[:n][contiguous], pair_losses(endpoint[contiguous], reference[contiguous])


def rule_cost(rows, family, selected):
    """Measured primitive costs with each required stage charged once per pair."""
    if family in ONLINE:
        return rows["candidate_s"][family].to_numpy()
    fallback = "N" if family == "applicable_else_N" else "M"
    total = (rows["candidate_s"]["N"] + rows["correction_s"]["P100"]
             + rows["baseline_check_s"]["N"]).to_numpy()
    probes = PARTIAL if family == "max_safe_partial" else ("P100",)
    for a in probes:
        total += (rows["solver_stage_s"][a] + rows["candidate_check_s"][a]).to_numpy()
    if fallback == "M":
        total += np.where(selected == "M", rows["solver_stage_s"]["M"], 0.)
    if family == "guarded_F":
        total += np.where(selected == "F", rows["solver_stage_s"]["F"], 0.)
    return total


def evaluate_record(name, context, rows, pairs):
    rows = rows[rows.action.isin(ONLINE)].pivot(index="pair", columns="action").sort_index()
    x = context.xs(name, level="sequence").loc[rows.index]
    pair_ids = x.index.to_numpy()
    refs = decode(pairs.set_index("pair").loc[pair_ids].reference)
    poses = np.stack([decode(rows["pose"][a].fillna("")) for a in ONLINE], axis=1)
    losses = rows["loss"].loc[:, ONLINE].to_numpy()
    failed = (rows["valid"].loc[:, ONLINE].to_numpy() == 0)
    results, paths = [], {}
    for family in FAMILIES:
        for profile in LIMITS if family in DYNAMIC else ("fixed",):
            actions = choose(x, family, profile)
            columns = pd.Index(ONLINE).get_indexer(actions)
            ix = np.arange(len(actions)), columns
            loss = losses[ix]
            cost = rule_cost(rows, family, actions)
            paths[family, profile] = pd.DataFrame(dict(sequence=name, pair=pair_ids, family=family,
                                                        profile=profile, action=actions, loss=loss,
                                                        severe=severe(loss, losses[:, 0]),
                                                        failed=failed[ix], runtime_s=cost))
            record = dict(sequence=name, family=family, profile=profile, pairs=len(loss),
                          severe_pairs=int(severe(loss, losses[:, 0]).sum()), failures=int(failed[ix].sum()),
                          mean_pair_loss=loss.mean(), runtime_s=cost.mean(),
                          gain_vs_M=(losses[:, 1] - loss).sum() / max(losses[:, 1].sum(), 1e-30))
            for h in (3, 5, 10):
                _, scores = window_scores(pair_ids, poses[ix], refs, h)
                record[f"h{h}_loss"] = scores.mean()
                record[f"h{h}_windows"] = len(scores)
            results.append(record)
    return pd.DataFrame(results), paths


def aggregate(records):
    return dict(records=records.sequence.nunique(), severe_pairs=int(records.severe_pairs.sum()),
                failures=int(records.failures.sum()), worst_record_loss=records.mean_pair_loss.max(),
                horizon_loss=records[["h5_loss", "h10_loss"]].mean().mean(),
                mean_pair_loss=records.mean_pair_loss.mean(), runtime_s=records.runtime_s.mean(),
                mean_gain_vs_M=records.gain_vs_M.mean(), worst_gain_vs_M=records.gain_vs_M.min(),
                **{col: records[col].mean() for col in ("h3_loss", "h5_loss", "h10_loss")})


def fit_fold(training, held_out, expected_train):
    train_ids = set(training.sequence)
    if held_out in train_ids or train_ids != set(expected_train) or not train_ids:
        raise ValueError("threshold fitting requires precisely the fold training recordings")
    scores = []
    for (family, profile), block in training.groupby(["family", "profile"], sort=False):
        if set(block.sequence) != train_ids or block.sequence.duplicated().any():
            raise ValueError("incomplete training ablation")
        scores.append(dict(family=family, profile=profile, **aggregate(block)))
    scored = pd.DataFrame(scores)
    if not np.isfinite(scored[list(ORDER)]).all().all():
        raise ValueError("undefined fold objective")
    # Stable declared grid order breaks exact ties after the six requested objectives.
    ordered = scored.sort_values(list(ORDER), kind="stable")
    winners = ordered.drop_duplicates("family").set_index("family").profile.to_dict()
    return winners, ordered.iloc[0].family, scored


def leave_one_out(all_records, paths):
    folds, predictions, records, scores = [], [], [], []
    names = sorted(set(all_records.sequence))
    for held in names:
        train = [name for name in names if name != held]
        fits, selected, score = fit_fold(all_records[all_records.sequence.isin(train)], held, train)
        folds.append({"held_out": held, "training_records": train, "thresholds": fits, "selected_rule": selected})
        scores.append(score.assign(held_out=held))
        test = all_records[all_records.sequence == held].set_index(["family", "profile"])
        for label, family in [*((k, k) for k in FAMILIES), ("fold_selected", selected)]:
            profile = fits[family]
            prediction = paths[held][family, profile]
            predictions.append(prediction.assign(evaluation=label))
            records.append(dict(evaluation=label, family=family, profile=profile, **test.loc[family, profile].to_dict()))
    metrics = pd.DataFrame(records)
    summary = pd.DataFrame([dict(evaluation=k, **aggregate(g))
                            for k, g in metrics.groupby("evaluation", sort=False)])
    return folds, pd.concat(scores), pd.concat(predictions), metrics, summary
