import json

import cv2
import numpy as np
import pandas as pd
import pytest

from experiments.v10_common import export
from slam_reliability.contracts.pose import canonical
from slam_reliability.evaluation.artifacts import manifest, write_json
from slam_reliability.evaluation.audit import audit_matrix
from slam_reliability.evaluation.calibration import (ORDER, calibrate, freeze, grid, load_frozen, select)
from slam_reliability.evaluation.dense import direct_matrix
from slam_reliability.evaluation.matrix import CONTROLS, REPEATS, defaults, sparse_matrix
from slam_reliability.evaluation.metrics import (aggregate, gate, runtime_complete,
    standard_pnp_gate)
from slam_reliability.evaluation.open3d_calibration import (grid as open3d_grid,
                                                               json_config as open3d_json_config,
    select as select_open3d)
from slam_reliability.evaluation.smoke import example, run_smoke


def fixture_pairs(record):
    p, ref = example("gaussian_noise")
    features = np.ones((len(p.object_points), 5))
    for i in range(1, 3):
        yield i, p, features, ref, .001


def test_sparse_matrix_runs_all_aligned_and_full_costs(tmp_path):
    raw = sparse_matrix([{"canonical_id": "fixture"}], defaults(), inputs=fixture_pairs)
    assert len(raw) == 2 * len(REPEATS) * (len(CONTROLS) + 5)
    assert raw.groupby("pair").input_sha256.nunique().eq(1).all()
    assert all(runtime_complete(r) for r in raw.itertuples())
    for _, group in raw.groupby(["pair", "label_seed", "sampler_seed"]):
        d = group.set_index("method")
        dual = json.loads(d.loc["dual_balanced", "stages"])
        assert dual["baseline"] == json.loads(d.loc["no_correction", "stages"])["baseline"]
        assert dual["full"] == json.loads(d.loc["full", "stages"])["full"]
        assert dual["half"] == json.loads(d.loc["half", "stages"])["half"]
        assert dual["disagreement_state_selection"] > 0
        assert d.loc["dual_balanced", "end_to_end_seconds"] > d.loc["full", "end_to_end_seconds"]
    _, records, summary = aggregate(raw)
    assert set(records.method) == set(summary.method)
    export(tmp_path, raw, "sparse", blind_test=False)
    assert audit_matrix(tmp_path, {*CONTROLS, *defaults()}, REPEATS)["methods"] == 12


@pytest.fixture
def calibration_rows():
    return [{"canonical_id": f"fixture_{i}", "role": "calibration"} for i in range(4)]


def test_calibration_freeze_immutable_and_bound(tmp_path, monkeypatch, calibration_rows):
    def small_matrix(records, adapters, **kwargs):
        return sparse_matrix(records, adapters, inputs=fixture_pairs, **kwargs)
    monkeypatch.setattr("slam_reliability.evaluation.calibration.sparse_matrix", small_matrix)
    directory = tmp_path / "calibration"
    destination = tmp_path / "freeze"
    with pytest.raises(ValueError):
        calibrate(directory, "a", [{**r, "role": "blind"} for r in calibration_rows])
    calibrate(directory, "a", calibration_rows)
    assert (directory / "BASELINE_REGISTRY.json").is_file()
    assert len(pd.read_csv(directory / "CALIBRATION_RESULTS.csv")) == len(grid())
    freeze(directory, destination, "a", calibration_rows)
    frozen, _ = load_frozen(tmp_path, "a")
    assert set(frozen) == {k.replace("_default", "_frozen") for k in defaults()}
    with pytest.raises(FileExistsError):
        freeze(directory, destination, "a", calibration_rows)
    with pytest.raises(ValueError, match="different split"):
        load_frozen(tmp_path, "b")
    (destination / "CONFIG_HASHES.txt").write_text("tamper")
    with pytest.raises(ValueError, match="hash mismatch"):
        load_frozen(tmp_path, "a")


@pytest.mark.parametrize("priority", range(5))
def test_selector_lexicographic_order(priority):
    rows = []
    for key, a in grid().items():
        metrics = dict.fromkeys(ORDER, 4.)
        if key == "epnp_c0":
            metrics[ORDER[priority]] = 2.
            for col in ORDER[priority + 1:]:
                metrics[col] = 200.
        rows.append(dict(solver=a.solver, candidate=key, config_sha256=a.receipt.sha256, **metrics))
    scores = pd.DataFrame(rows)
    assert select(scores.sample(frac=1, random_state=2))["epnp"] == "epnp_c0"
    with pytest.raises(ValueError):
        select(scores.iloc[:-1])


def gate_inputs():
    records, raw = [], []
    for seq in range(6):
        for method, stages in {
                "half": {"frontend": .1, "baseline": .2, "half": .1},
                "full": {"frontend": .1, "full": .9},
                "dual_balanced": {"frontend": .1, "baseline": .2, "half": .1, "full": .9,
                                  "disagreement_state_selection": .1}}.items():
            records.append({"sequence": seq, "method": method, "pair_gain": .15 if method == "dual_balanced" else .1,
                            "pair_harm": .1, "pair_severe": 0., "estimator_failures": 0,
                            "translation_drift_reduction": .4 if method == "half" else .5,
                            "rotation_drift_reduction": .4 if method == "half" else .5})
            for label, sampler in REPEATS:
                raw.append({"sequence": seq, "method": method, "pair": 1, "label_seed": label,
                            "sampler_seed": sampler, "input_sha256": "input", "reference": "ref",
                            "pose_valid": True, "pose_loss": .1, "baseline_loss": .1, "failure_reason": "",
                            "incremental_seconds": .1, "end_to_end_seconds": sum(stages.values()),
                            "stages": canonical(stages)})
    return pd.DataFrame(records), pd.DataFrame(raw)


@pytest.mark.parametrize("axis", ["translation", "rotation"])
def test_gate_worst_trajectory_even_with_good_retention(axis):
    r, raw = gate_inputs()
    good = gate(r, raw, independent_blind=True)
    assert good["local_ba_accuracy_go"] and not good["realtime_deployment_go"]
    assert not gate(r, raw, independent_blind=False)["local_ba_accuracy_go"]
    r.loc[(r.method == "dual_balanced") & (r.sequence == 0), axis + "_drift_reduction"] = .39
    result = gate(r, raw, independent_blind=True)
    assert result["pairwise_accuracy_passed"] and result["checks"][axis + "_retention"]
    assert not result["trajectory_accuracy_passed"] and not result["local_ba_accuracy_go"]


@pytest.mark.parametrize("counterexample", ["missing", "zero", "over_limit", "omitted_seed"])
def test_runtime_gate_counterexamples(counterexample):
    records, raw = gate_inputs()
    mask = raw.method == "dual_balanced"
    if counterexample == "over_limit":
        raw.loc[mask, ["end_to_end_seconds", "stages"]] = [2.1, canonical({
            "frontend": .2, "baseline": .4, "half": .3, "full": .9, "disagreement_state_selection": .3})]
    elif counterexample == "omitted_seed":
        raw = raw[raw.label_seed != 11]
    else:
        raw.loc[mask, "stages"] = canonical({"selection": 1.4}) if counterexample == "missing" else '{"full":0}'
    result = gate(records, raw, independent_blind=True)
    assert result["pairwise_accuracy_passed"] and result["trajectory_accuracy_passed"]
    assert not result["runtime_contract_passed"] and not result["local_ba_accuracy_go"]


def test_reaggregation_repeat_pair_record_and_failure_counts():
    rows = []
    for seq, n in [("a", 1), ("b", 3)]:
        for pair in range(n):
            for seed in [1, 2]:
                failed = seq == "a" and seed == 1
                pose = None if failed else np.eye(4)
                rows.append(dict(sequence=seq, pair=pair, label_seed=11, sampler_seed=seed, method="example",
                    pose_valid=not failed, pose="" if failed else canonical(pose.tolist()),
                    pose_loss=1. if failed else 0., baseline_loss=.55,
                    reference_valid=True, reference=canonical(np.eye(4).tolist()), failure_reason="failed" if failed else "",
                    input_sha256="h", mode="", switched=False, end_to_end_seconds=1.))
    raw = pd.DataFrame(rows)
    pairs, rec, summary = aggregate(raw)
    assert len(pairs) == 4 and not pairs.severe.any()  # One harmful repeat, beneficial repeat mean.
    assert rec.estimator_failures.sum() == .5
    assert summary.iloc[0].mean_loss == .25 and summary.iloc[0].failure_rate == .25
    with pytest.raises(ValueError):
        aggregate(raw.iloc[:-1])


def test_independent_audit_detects_resealed_summary_corruption(tmp_path):
    raw = run_smoke()
    export(tmp_path, raw, "synthetic", blind_test=False)
    check = audit_matrix(tmp_path, defaults(), [(11, 101), (11, 211)])
    assert check["observations"] == 80 and check["retained_failures"] == 20
    summary = pd.read_csv(tmp_path / "summary.csv")
    summary.loc[0, "mean_loss"] += .01
    summary.to_csv(tmp_path / "summary.csv", index=False)
    # Refresh the transport hash. The numerical readback must still catch corruption.
    (tmp_path / "completion.json").unlink()
    write_json(tmp_path / "completion.json", manifest(tmp_path, family="synthetic"))
    with pytest.raises(ValueError, match="summary mean_loss"):
        audit_matrix(tmp_path, defaults(), [(11, 101), (11, 211)])


def test_dense_matrix_raw_inputs_and_assisted_runtime(tmp_path, monkeypatch):
    texture = np.random.default_rng(12).integers(0, 255, (96, 128, 3), dtype=np.uint8)
    depth = np.linspace(5000, 13000, 96 * 128).reshape(96, 128).astype(np.uint16)
    assert cv2.imwrite(str(tmp_path / "rgb.png"), texture)
    assert cv2.imwrite(str(tmp_path / "depth.png"), depth)
    frames = [(0., "rgb.png", "depth.png"), (.03, "rgb.png", "depth.png")]
    monkeypatch.setattr("slam_reliability.evaluation.dense.checked_frames",
                        lambda record: (tmp_path, frames, [np.eye(4)]))
    raw = direct_matrix([{"canonical_id": "fixture", "depth_scale": 5000.}], assisted=True)
    methods = {f"open3d_{term}_{init}" for term in ("color", "hybrid") for init in ("identity", "pnp")}
    assert set(raw.method) == methods and raw.input_sha256.nunique() == 1
    assert raw.inliers.isna().all() and all(runtime_complete(r) for r in raw.itertuples())
    folder = tmp_path / "dense"
    folder.mkdir()
    export(folder, raw, "open3d", blind_test=False)
    assert audit_matrix(folder, methods, REPEATS)["observations"] == 24


def test_preregistered_full_calibration_grid():
    candidates = grid()
    assert len(candidates) == 82
    for solver in ("iterative", "epnp", "ap3p", "p3p"):
        configs = {(
            a.config.iterations, a.config.reprojection_px, a.config.confidence,
            a.config.lm_iterations) for a in candidates.values() if a.solver == solver}
        assert configs == {(iterations, threshold, .99, lm)
                           for iterations in (100, 300)
                           for threshold in (2., 3., 4., 6., 8.)
                           for lm in (20, 50)}
    assert {a.config.lm_iterations for a in candidates.values()
            if a.solver == "mask_lm"} == {20, 50}


def test_standard_pnp_gate_uses_frozen_primary_and_fails_closed():
    records, raw = gate_inputs()
    balanced = records[records.method == "dual_balanced"].copy()
    standard = balanced.copy()
    standard["method"] = "epnp_frozen"
    standard["pair_gain"] -= .03
    standard["pair_harm"] -= .01
    standard["translation_drift_reduction"] -= .05
    standard["rotation_drift_reduction"] -= .05
    standard["end_to_end_seconds"] = .3
    records = pd.concat([records, standard], ignore_index=True)
    extra = []
    for seq in range(6):
        for label, sampler in REPEATS:
            extra.append({"sequence": seq, "method": "epnp_frozen", "pair": 1,
                          "label_seed": label, "sampler_seed": sampler,
                          "input_sha256": "input", "reference": "ref",
                          "pose_valid": True, "pose_loss": .1, "baseline_loss": .1,
                          "failure_reason": "", "incremental_seconds": .2,
                          "end_to_end_seconds": .3,
                          "stages": canonical({"frontend": .1, "opencv": .2})})
    raw = pd.concat([raw, pd.DataFrame(extra)], ignore_index=True)
    result = standard_pnp_gate(records, raw, "epnp_frozen", independent_blind=True)
    assert result["passed"] and result["record_equal_pair_gain_advantage"] >= .02
    records.loc[records.method == "epnp_frozen", "pair_gain"] = .20
    assert not standard_pnp_gate(records, raw, "epnp_frozen", independent_blind=True)["passed"]
    assert not standard_pnp_gate(records, raw, "epnp_frozen", independent_blind=False)["passed"]


def test_open3d_calibration_grid_and_lexicographic_selection():
    candidates = open3d_grid()
    assert len(candidates) == 6
    assert {adapter.term for adapter in candidates.values()} == {"color", "hybrid"}
    assert {adapter.max_depth_diff for adapter in candidates.values()} == {.03, .05, .07}
    sample = candidates["open3d_color_d030"]
    assert open3d_json_config(sample)["iterations"] == [20, 10, 5]
    assert sample.receipt.sha256 == type(sample)(**open3d_json_config(sample)).receipt.sha256
    rows = []
    for key, adapter in candidates.items():
        metrics = dict(severe_harm=1., failures=1., worst_record_loss=1.,
                       record_equal_loss=1., runtime=1.)
        if key.endswith("d050"):
            metrics["severe_harm"] = 0.
        rows.append(dict(term=adapter.term, candidate=key,
                         config_sha256=adapter.receipt.sha256, **metrics))
    selected = select_open3d(pd.DataFrame(rows).sample(frac=1, random_state=7))
    assert selected == {"color": "open3d_color_d050", "hybrid": "open3d_hybrid_d050"}
