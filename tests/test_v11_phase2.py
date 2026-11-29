from types import SimpleNamespace

import numpy as np
import pandas as pd
import pytest

from experiments.run_v11_phase2 import RAW, ROOT, SPLIT, V10, validate_alignment
from experiments import run_rgbd_c
from slam_reliability.contracts.dataset import verified
from slam_reliability.contracts.pose import PoseProblem
from slam_reliability.dataset_v9 import sha256_file
from slam_reliability.evaluation.artifacts import read_json, read_receipt
from slam_reliability.rgbd_backend import K, project
from slam_reliability.v11.ablation import fit_fold, window_scores
from slam_reliability.v11.candidates import ALL, ONLINE, ORACLE, diagnostic_endpoints, online_endpoints
from slam_reliability.v11.online import CATEGORIES, DENIED, FEATURES, choose, make_context, taxonomy


def test_true_bias_decomposition_isolated_from_online_geometry(monkeypatch):
    rng = np.random.default_rng(18)
    xyz = rng.uniform([-1., -.8, 2.], [1., .8, 5.], (40, 3))
    features = rng.normal(size=(len(xyz), 5))
    uv = project(xyz, np.eye(4)) + features @ run_rgbd_c.TRUE_COEFFICIENTS
    p = PoseProblem(xyz, uv, K)
    model = rng.normal(size=(5, 2))
    def generate():
        online, sched, _, _ = online_endpoints(p, features, model, 101000304, 50)
        diagnostic, _ = diagnostic_endpoints(p, features, online["N"], sched, 50)
        return online, diagnostic
    first, truth = generate()
    assert set(first) == set(ONLINE)
    assert set(truth) == set(ORACLE)
    assert np.allclose(truth["T100"].pixels, project(xyz, np.eye(4)))
    for key in ("P25", "P50", "P75", "P100", "T25", "T50", "T75", "T100"):
        e = {**first, **truth}[key]
        np.testing.assert_array_equal(e.mask, first["N"].mask)
        assert e.hypothesis == first["N"].hypothesis
    monkeypatch.setattr(run_rgbd_c, "TRUE_COEFFICIENTS", np.zeros((5, 2)))
    second, changed = generate()
    for action in ONLINE:
        np.testing.assert_array_equal(first[action].pose, second[action].pose)
    assert not np.allclose(changed["T100"].pixels, truth["T100"].pixels)


def safe_features():
    frame = pd.DataFrame(0., index=[0, 1], columns=FEATURES)
    for a in ONLINE:
        frame[f"{a}_valid"] = 1.
        frame[f"{a}_inliers"] = 60.
        frame[f"{a}_residual_mask_jaccard"] = .95
    return frame


@pytest.mark.parametrize("field", (*DENIED, "TF_valid", "T25_correction_p95_px", "recording_id"))
def test_rejects_online_leakage(field):
    with pytest.raises(ValueError, match="allowlist"):
        choose(safe_features().assign(**{field: 0}), "N")
    with pytest.raises(ValueError, match="oracle action"):
        make_context(pd.DataFrame(), pd.DataFrame({"action": ALL}))


def test_trust_region_determinism_missingness_and_no_full_gate_leakage():
    frame = safe_features()
    frame.loc[0, "P100_shift_m"] = .25
    frame.loc[1, "baseline_jac_condition"] = np.nan
    for _ in range(2):
        assert list(choose(frame, "max_safe_partial", "middle")) == ["P75", "M"]
        assert list(choose(frame, "applicable_else_N", "middle")) == ["N", "N"]
    frame.loc[0, "P100_shift_m"] = 0.
    frame.loc[:, [c for c in FEATURES if c.startswith("F_")]] = np.nan
    assert list(choose(frame, "guarded_F", "middle")) == ["F", "M"]
    for action in ORACLE:
        with pytest.raises(ValueError, match="unknown online rule"):
            choose(frame, action)


def test_alignment_requires_exact_covered_keys_and_failure_penalty():
    pairs = pd.DataFrame(dict(sequence=["x", "x"], pair=[1, 2], reference_valid=[True, False],
                              input_sha256=["a", "b"]))
    rows = pd.DataFrame(dict(sequence="x", pair=1, input_sha256="a", action=ALL, loss=1.,
                             valid=0, pose="", failure_reason="no_consensus"))
    validate_alignment(rows, pairs)
    for bad in (rows.iloc[:-1], pd.concat([rows, rows[:1]]), rows.assign(loss=.9),
                rows.assign(pair=2), rows.assign(input_sha256="b")):
        with pytest.raises(ValueError):
            validate_alignment(bad, pairs)


@pytest.mark.parametrize("label,updates", list(zip(CATEGORIES, [
    {"valid": 0, "inliers": 3}, {"inliers": 2}, {"hypothesis": 1, "shift_m": .03},
    {"mask_jaccard": .45}, {"correction_p95_px": 5., "crossing_fraction": .3},
    {"quadrants": 2}, {},
], strict=True)))
def test_taxonomy_priority_and_determinism(label, updates):
    values = dict(action="F", valid=1, inliers=40, correspondences=100, hypothesis=0,
                  baseline_hypothesis=0, shift_m=0., shift_rad=0., mask_jaccard=1.,
                  residual_mask_jaccard=1., correction_p95_px=2., crossing_fraction=.1,
                  baseline_jac_condition=30., quadrants=4, bbox_area_fraction=.3)
    row = SimpleNamespace(**{**values, **updates})
    assert taxonomy(row) == taxonomy(row) == label


def test_fold_local_threshold_fit_and_lexicographic_selection():
    def example(record, profile, severe):
        return dict(sequence=record, family="guarded_F", profile=profile, severe_pairs=severe,
                    failures=0, mean_pair_loss=.01, runtime_s=.2, gain_vs_M=.1,
                    h3_loss=.01, h5_loss=.02, h10_loss=.03)
    raw = pd.DataFrame([example(r, p, int((r == "held") == (p == "tight")))
                        for r in ["a", "b", "held"] for p in ["tight", "wide"]])
    train = raw[raw.sequence != "held"]
    first = fit_fold(train, "held", ["a", "b"])[0]
    raw.loc[raw.sequence == "held", "severe_pairs"] = 1000
    assert fit_fold(raw[raw.sequence != "held"], "held", ["a", "b"])[0] == first == {"guarded_F": "tight"}
    with pytest.raises(ValueError, match="fold training"):
        fit_fold(raw, "held", ["a", "b"])
    with pytest.raises(ValueError, match="incomplete"):
        fit_fold(train.iloc[:-1], "held", ["a", "b"])


def test_window_penalty_and_missing_reference_gap():
    poses = np.tile(np.eye(4), (5, 1, 1))
    refs = poses.copy()
    poses[1] = np.nan
    starts, losses = window_scores(np.array([1, 2, 3, 5, 6]), poses, refs, 2)
    np.testing.assert_array_equal(starts, [1, 2, 5])
    np.testing.assert_array_equal(losses, [1., 1., 0.])


def test_v10_frozen_matrices_split_and_phase1_tables_immutable():
    receipt = read_json(V10 / "data/RAW_ARTIFACT_MANIFEST.json")
    assert receipt["sha256"] == RAW
    for entry in verified(receipt)["files"]:
        p = ROOT / entry["path"]
        assert p.stat().st_size == entry["bytes"]
        assert sha256_file(p) == entry["sha256"]
    split = read_json(V10 / "split/manifest.json")
    assert split["sha256"] == SPLIT and len(verified(split)["records"]) == 10
    folder = ROOT / "results/v11_validity_risk_value/oracle_reuse"
    for filename, digest in read_json(folder / "summary.json")["table_sha256"].items():
        assert sha256_file(folder / filename) == digest


def test_published_phase2_matches_phase1_windows_and_replays_held_out_decisions():
    root = ROOT / "results/v11_validity_risk_value"
    for name in ("candidates", "context", "taxonomy", "trust_region"):
        read_receipt(root / name, "receipt.json")
    original = pd.read_csv(root / "oracle_reuse/sequence_windows.csv", float_precision="round_trip")
    current = pd.read_csv(root / "context/objective_windows.csv.gz", float_precision="round_trip")
    keys = ["sequence", "start_pair", "horizon", "constraint"]
    original = original.set_index(keys).sort_index()
    current = current[current.sequence.isin(original.index.get_level_values("sequence"))].set_index(keys).sort_index()
    pd.testing.assert_index_equal(current.index, original.index)
    pd.testing.assert_frame_equal(current[["status", "oracle_path"]], original[["status", "oracle_path"]])
    np.testing.assert_allclose(current.oracle_loss, original.oracle_loss, rtol=1e-12, atol=1e-14)

    x = pd.read_csv(root / "context/online.csv.gz", float_precision="round_trip").set_index(["sequence", "pair"])
    assert list(x) == list(FEATURES)
    outputs = pd.read_csv(root / "trust_region/held_out_predictions.csv.gz", float_precision="round_trip")
    fits = read_json(root / "trust_region/folds.json")["folds"]
    all_ids = set(x.index.get_level_values("sequence"))
    assert len(fits) == len(all_ids) == 10
    for fold in fits:
        name = fold["held_out"]
        assert set(fold["training_records"]) == all_ids - {name}
        g = outputs[(outputs.sequence == name) & (outputs.evaluation == "fold_selected")].sort_values("pair")
        family = fold["selected_rule"]
        decisions = choose(x.loc[name].loc[g.pair], family, fold["thresholds"][family])
        np.testing.assert_array_equal(g.action, decisions)
        assert set(g.action) <= set(ONLINE)


def test_published_severe_taxonomy_is_exhaustive_and_reproducible():
    root = ROOT / "results/v11_validity_risk_value"
    table = pd.read_csv(root / "candidates/canonical.csv.gz",
                        usecols=["sequence", "pair", "action", "loss"], float_precision="round_trip")
    table = table.join(table[table.action == "N"].set_index(["sequence", "pair"]).loss.rename("N"),
                       on=["sequence", "pair"], validate="many_to_one")
    tail = pd.read_csv(root / "taxonomy/severe_rows.csv.gz", float_precision="round_trip")
    keys = ["sequence", "pair", "action"]
    assert sorted(map(tuple, table.loc[table.loss > table.N + .001, keys].values)) == sorted(
        map(tuple, tail[keys].values))
    assert list(tail.category) == [taxonomy(row) for row in tail.itertuples()]
    assert tail.row_id.is_unique
