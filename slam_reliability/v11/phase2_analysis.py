"""Readback of the canonical Phase 2 candidate bundle and fold-local ablations."""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

from experiments.run_v11_phase2 import ROOT, csv, read_csv, validate_alignment
from ..evaluation.artifacts import manifest, read_json, read_receipt, staging, write_json
from .ablation import ORDER, evaluate_record, leave_one_out
from .candidates import ALL, ONLINE, ORACLE, PARTIAL
from .diagnostics import summarize_windows, window_diagnostics
from .evidence import Evidence, decode
from .online import (CATEGORIES, DENIED, FEATURES, KEY, LIMIT_NAMES, LIMITS,
                     make_context, regime, taxonomy)
from .oracles import ACTIONS, METHODS, pair_losses, severe


def verify_geometry(rows, pairs):
    """Independent arithmetic and bit-packed mask readback before fitting any fold."""
    ordered = rows.set_index(KEY)
    keys = pairs.set_index(KEY)
    if not (rows.label_seed.eq(11).all() and rows.sampler_seed.eq(101).all()
            and pairs.label_seed.eq(11).all() and pairs.sampler_seed.eq(101).all()
            and pairs.rng_seed.eq(101 * 1000003 + pairs.pair).all()):
        raise ValueError("unexpected repeat or per-pair RNG seed")
    refs = decode(keys.reference.reindex(ordered.index))
    poses = decode(ordered.pose.fillna(""))
    if not np.allclose(pair_losses(poses, refs), rows.loss, atol=1e-14, rtol=1e-12):
        raise ValueError("pose loss differs from serialized endpoints")
    valid = rows.valid.eq(1).to_numpy()
    labels = rows[["translation_error_m", "rotation_error_rad"]]
    if (not labels[~valid].isna().all().all() or not np.isfinite(labels[valid]).all().all()
            or not np.allclose((labels.translation_error_m**2 + .1 * labels.rotation_error_rad**2)[valid],
                               rows.loss[valid], rtol=1e-11, atol=1e-14)):
        raise ValueError("translation or rotation error contradicts loss")
    baseline = ordered[ordered.action == "N"]
    fixed = ordered[ordered.action.isin(["M", *PARTIAL, *ORACLE[:-1]])]
    same = ["mask_hex", "mask_length", "hypothesis"]
    if not fixed[same].equals(baseline[same].reindex(fixed.index)):
        raise ValueError("fixed baseline branch changed")
    for row in rows[["mask_hex", "mask_length", "inliers"]].itertuples():
        packed = row.mask_hex if isinstance(row.mask_hex, str) else ""
        bits = np.unpackbits(np.frombuffer(bytes.fromhex(packed), np.uint8), bitorder="little")
        if (len(bits) != 8 * ((row.mask_length + 7) // 8) or bits[row.mask_length:].any()
                or bits.sum() != row.inliers):
            raise ValueError("mask bytes differ from recorded support")


def regimes(pairs, context):
    meta = pd.DataFrame([dict(sequence=name, **regime(name)) for name in pairs.sequence.unique()])
    atlas = pairs[KEY].merge(meta, on="sequence", validate="many_to_one").set_index(KEY).loc[context.index]
    atlas["support"] = np.select([context.correspondences < 40, context.correspondences < 120],
                                 ["under_40", "40_to_119"], default="120_plus")
    atlas["baseline_status"] = np.where(context.N_valid == 1, "valid", "invalid")
    return atlas


def gap_evidence(rows, pairs):
    pair_index = pairs.set_index(KEY, verify_integrity=True)
    covered = pair_index[pair_index.reference_valid]
    loss = rows.pivot(index=KEY, columns="action", values="loss").loc[covered.index, ALL].copy()
    for name in ("balanced", "gain"):
        # Frozen invalid-half fallback encodes mode N with a failed H endpoint.
        loss[name] = np.where(covered[f"{name}_mode"] == "F", loss.F, loss.H)
    small = loss.loc[:, ACTIONS]
    legal = loss.loc[:, ONLINE]
    gaps = pd.DataFrame(index=loss.index)
    gaps["pair_oracle_4"] = small.idxmin(axis=1)
    gaps["pair_oracle_expanded"] = legal.idxmin(axis=1)
    gaps["oracle4_loss"] = small.min(axis=1)
    gaps["expanded_loss"] = legal.min(axis=1)
    gaps["all_including_truth_loss"] = loss.loc[:, ALL].min(axis=1)
    valid = rows.pivot(index=KEY, columns="action", values="valid").loc[covered.index]
    for column, actions in (("oracle4", gaps.pair_oracle_4), ("expanded", gaps.pair_oracle_expanded)):
        index = valid.columns.get_indexer(actions)
        gaps[f"{column}_failure"] = 1 - valid.to_numpy()[np.arange(len(valid)), index]
        gaps[f"{column}_severe"] = severe(gaps[f"{column}_loss"], loss.N).astype(int)
    gaps["candidate_regret"] = gaps.expanded_loss - gaps.all_including_truth_loss
    gaps["partial_menu_value"] = gaps.oracle4_loss - gaps.expanded_loss
    for p, t in zip(PARTIAL, ORACLE[:-1], strict=True):
        gaps[f"model_{p}_minus_{t}"] = loss[p] - loss[t]
    gaps["branch_TF_minus_T100"] = loss.TF - loss.T100
    gaps["branch_F_minus_P100"] = loss.F - loss.P100
    gaps["hysteresis_H_minus_P50"] = loss.H - loss.P50
    for name in ("balanced", "gain", "F", "H"):
        gaps[f"policy_{name}_minus_oracle4"] = loss[name] - gaps.oracle4_loss
        gaps[f"selector_{name}_minus_expanded"] = loss[name] - gaps.expanded_loss
    return gaps


def objective_evidence(rows, pairs, protocol):
    keys = pairs[[*KEY, "label_seed", "sampler_seed", "reference_valid"]].reset_index(drop=True)
    grid = pd.MultiIndex.from_frame(keys[KEY])
    refs = decode(pairs.reference.fillna(""))
    wide = rows.pivot(index=KEY, columns="action", values="pose").reindex(grid)
    loss = rows.pivot(index=KEY, columns="action", values="loss").reindex(grid)
    for name in ("balanced", "gain"):
        full = pairs[f"{name}_mode"].eq("F").to_numpy()
        wide[name.capitalize()] = np.where(full, wide.F, wide.H)
        loss[name.capitalize()] = np.where(full, loss.F, loss.H)
    poses = np.stack([decode(wide[a].fillna("")) for a in METHODS], axis=1)
    evidence = Evidence(keys, refs, poses, loss.loc[:, METHODS].fillna(1.).to_numpy(), None, None)
    windows = window_diagnostics(evidence, protocol)
    return windows, summarize_windows(windows)


def stratify(data, metrics, dimensions):
    groups = []
    for field in dimensions:
        means = data.groupby(field)[metrics].mean()
        means.insert(0, "pairs", data.groupby(field).size())
        groups.append(means.rename_axis("group").reset_index().assign(dimension=field))
    return pd.concat(groups, ignore_index=True)


def tails(rows, pairs, atlas):
    base = rows[rows.action == "N"][[*KEY, "loss", "hypothesis"]].rename(
        columns={"loss": "baseline_loss", "hypothesis": "baseline_hypothesis"})
    r = rows.merge(base, validate="many_to_one", on=KEY).merge(
        pairs[[*KEY, "correspondences", "baseline_jac_condition"]], validate="many_to_one", on=KEY)
    r = r.join(atlas, on=KEY, validate="many_to_one")
    affected = r[severe(r.loss, r.baseline_loss)].copy()
    affected["delta_vs_N"] = affected.loss - affected.baseline_loss
    affected["category"] = [taxonomy(row) for row in affected.itertuples()]
    affected["row_id"] = affected.sequence + "/" + affected.pair.astype(str) + "/11/101/" + affected.action
    affected = affected.sort_values(["delta_vs_N", "row_id"], ascending=[False, True])
    summaries = []
    for field in ("all", "action", "sequence", "motion"):
        for key in (["all"] if field == "all" else sorted(r[field].unique())):
            subset = affected if field == "all" else affected[affected[field] == key]
            n = len(r) if field == "all" else int(r[field].eq(key).sum())
            for category in CATEGORIES:
                g = subset[subset.category == category]
                summaries.append(dict(dimension=field, group=key, category=category, count=len(g),
                                      severe_rows=len(subset), candidate_rows=n, rate_all=len(g) / n,
                                      share_of_tail=len(g) / len(subset) if len(subset) else np.nan,
                                      representative_row_id=g.row_id.iloc[0] if len(g) else ""))
    return affected.drop(columns=["pose", "mask_hex"]), pd.DataFrame(summaries)


def promotion(records, windows):
    scores = records[records.evaluation == "fold_selected"].set_index("sequence")
    m = records[records.evaluation == "M"].set_index("sequence").loc[scores.index]
    h = records[records.evaluation == "H"].set_index("sequence").loc[scores.index]
    positive = scores.gain_vs_M.clip(lower=0.)
    checks = dict(nonnegative_each=bool(scores.gain_vs_M.ge(0).all()),
                  failures_each=bool((scores.failures <= m.failures).all()),
                  severe_each=bool((scores.severe_pairs <= m.severe_pairs).all()),
                  worst_gain_exceeds_H=bool(scores.gain_vs_M.min() > h.gain_vs_M.min()),
                  gain_concentration=bool(positive.sum() > 0 and positive.max() <= .5 * positive.sum()))
    retention = {}
    for horizon in (5, 10):
        g = windows[(windows.constraint == "no_severe_pair_vs_N") & (windows.horizon == horizon)]
        base, policy = m[f"h{horizon}_loss"].mean(), scores[f"h{horizon}_loss"].mean()
        oracle = g.oracle_mean_loss.mean()
        if not np.isclose(base, g.M_mean_loss.mean(), rtol=1e-12, atol=1e-15):
            raise ValueError("horizon denominator or composition differs from Phase 1")
        fraction = (base - policy) / (base - oracle) if base > oracle else None
        retention[str(horizon)] = dict(M=base, selected=policy, constrained_oracle=oracle, fraction=fraction)
        checks[f"h{horizon}_strict_improvement"] = bool(policy < base)
        checks[f"h{horizon}_retention"] = fraction is None or bool(fraction >= .8)
    return dict(canonical_loro_checks=checks, endpoint_retention=retention,
                full_repeat_schedule="unevaluated", leave_one_regime_out="unevaluated",
                decision="No-go", scope="confirmatory execution", evidence_role="development_only")


def write_context(stage, context, atlas, candidates, pairs):
    csv(stage / "online.csv.gz", context.reset_index())
    csv(stage / "regime_atlas.csv.gz", atlas.reset_index())
    write_json(stage / "feature_contract.json", {
        "online_feature_columns": list(FEATURES), "online_action_allowlist": list(ONLINE),
        "diagnostic_only_actions": list(ORACLE), "reject_unknown_columns": True,
        "explicitly_rejected": list(DENIED), "join_only_identifiers": [*KEY, "label_seed", "sampler_seed"],
        "offline_metadata_columns": list(atlas.columns), "candidate_artifact_columns": list(candidates.columns),
        "pair_artifact_columns": list(pairs.columns),
        "label_or_oracle_columns": ["reference", "reference_valid", "loss", "translation_error_m",
                                    "rotation_error_rad", "oracle_action", "oracle_loss", "all T*/TF fields"],
        "history": "Previous physical pair in the same recording, including unreferenced inputs. Reset at start.",
        "missing": "Empty numeric measurements are unavailable. Failed comparisons abstain.",
        "availability": "Features are available after their named candidate runs. Gated F reads only P100 and baseline checks.",
        "residuals": "Pixel norm quantiles on the candidate solver mask at its refined pose and its own target pixels.",
        "crossing_fraction": "Fraction of all correspondences that move across 3 px at the unchanged baseline pose when target pixels are corrected.",
        "mask_jaccard": "Intersection/union of original solver masks. residual_mask_jaccard compares candidate post-fit 3-px consensus against N's original solver mask.",
        "spatial_support": "Occupied target quadrants around the principal point and axis-aligned solver-inlier pixel extent divided by 640 x 480.",
        "geometry": "Hypothesis dispersion compares the top two unrefined poses from the canonical schedule. Condition is the 2-norm condition number of the baseline inlier projection Jacobian.",
        "proxies": "Injected target flow includes rotation and bias. Correspondence count proxies texture support. Descriptor distances, independent seed dispersion and calibrated covariance are unavailable.",
        "mask": "mask_hex packs physical correspondence order, little bit order per byte; mask_length excludes padding.",
    })


def analyze(destination):
    root = Path(destination)
    candidate = read_receipt(root / "candidates", "receipt.json")
    pairs = read_csv(root / "candidates/pairs.csv.gz")
    rows = read_csv(root / "candidates/canonical.csv.gz")
    validate_alignment(rows, pairs)
    verify_geometry(rows, pairs)
    protocol = read_json(ROOT / "protocol_v11.json")
    context = make_context(pairs, rows[rows.action.isin(ONLINE)])
    atlas = regimes(pairs, context)
    gaps = gap_evidence(rows, pairs)
    dimensions = ["sequence", "motion", "scene", "support", "range_metadata", "baseline_status"]
    windows, window_records = objective_evidence(rows, pairs, protocol)
    # Report the motion regime of the first step, on the same feasible/scored denominators.
    first = windows.rename(columns={"start_pair": "pair"}).join(atlas, on=KEY)
    first["objective_gap"] = first.pair_greedy_loss - first.oracle_loss
    objective = []
    for field in dimensions:
        group = first.groupby([field, "horizon", "constraint"])
        stats = group.agg(windows=("oracle_loss", "count"), feasible=("first_disagrees", "count"),
                          disagreements=("first_disagrees", "sum"), disagreement_rate=("first_disagrees", "mean"),
                          mean_endpoint_gap=("objective_gap", "mean"))
        objective.append(stats.reset_index().rename(columns={field: "group"}).assign(dimension=field))
    affected, frequencies = tails(rows, pairs, atlas)
    raw, paths = [], {}
    for name, g in rows.groupby("sequence"):
        results, paths[name] = evaluate_record(name, context, g, pairs[pairs.sequence == name])
        raw.append(results)
    folds, training, predictions, records, summary = leave_one_out(pd.concat(raw), paths)
    decision = promotion(records, window_records)
    chosen = predictions[predictions.evaluation == "fold_selected"].set_index(KEY).loss
    gaps["selector_fold_selected_minus_expanded"] = chosen - gaps.expanded_loss
    gap_groups = stratify(gaps.join(atlas).reset_index(), list(gaps.select_dtypes("number")), dimensions)
    regret = gap_groups[gap_groups.dimension == "sequence"].select_dtypes("number").mean()
    decision["record_equal_candidate_regret"] = regret.candidate_regret
    decision["record_equal_selector_regret"] = regret.selector_fold_selected_minus_expanded
    decision["larger_mean_component"] = ("selector" if decision["record_equal_selector_regret"] >
                                         decision["record_equal_candidate_regret"] else "candidate")
    folders = ["context", "taxonomy", "trust_region"]
    if any((root / name).exists() for name in folders):
        raise FileExistsError("Phase 2 analysis outputs already exist; use a fresh reproduction directory")
    with staging(root) as stage:
        for name in folders:
            (stage / name).mkdir()
        ctx, tax, trust = (stage / name for name in folders)
        write_context(ctx, context, atlas, rows, pairs)
        csv(ctx / "pair_gaps.csv.gz", gaps.reset_index())
        csv(ctx / "gaps_by_record_and_regime.csv", gap_groups)
        counts = gaps.reset_index().groupby(["sequence", "pair_oracle_4", "pair_oracle_expanded"]).size()
        csv(ctx / "pair_oracle_action_counts.csv", counts.rename("pairs").reset_index())
        csv(ctx / "objective_windows.csv.gz", windows)
        csv(ctx / "objective_by_record_and_regime.csv", pd.concat(objective, ignore_index=True))
        csv(ctx / "objective_by_record.csv", window_records)
        csv(tax / "severe_rows.csv.gz", affected)
        csv(tax / "frequencies.csv", frequencies)
        csv(trust / "training_scores.csv", training)
        csv(trust / "held_out_predictions.csv.gz", predictions)
        csv(trust / "held_out_records.csv", records)
        csv(trust / "summary.csv", summary)
        write_json(trust / "folds.json", {"order": list(ORDER), "limits": {
            k: dict(zip(LIMIT_NAMES, v, strict=True)) for k, v in LIMITS.items()}, "folds": folds})
        write_json(trust / "GO_NO_GO.json", decision)
        from .phase2_reports import write_reports
        write_reports(ctx, tax, trust, candidate, pairs, rows, gap_groups, objective, frequencies,
                      summary, decision, folds)
        for part in (ctx, tax, trust):
            write_json(part / "receipt.json", manifest(part, candidates_sha256=candidate["sha256"],
                                                      evidence_role="development_only"))
        for name in folders:
            (stage / name).rename(root / name)
