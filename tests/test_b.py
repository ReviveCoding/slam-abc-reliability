import unittest
from copy import deepcopy
from dataclasses import asdict
import numpy as np
from slam_reliability.b_policy import (
    Config, State, Job, Stream, FixedPolicy, DirectValuePolicy, QuadraticRegressor,
    generate_stream, rollout, paired_rollout, step, decision_eligible, cancel_extra,
    usable_time_bounds, paired_gain_bounds, masked_transition_probabilities,
    repeated_intervention_counterexample, EXTRA_TRANSITIONS,
)


class TestReferenceUtility(unittest.TestCase):
    def test_reference_error_reverses_effect(self):
        a = usable_time_bounds([0.09], 0.10, 0.02, dt=1.0)
        b = usable_time_bounds([0.11], 0.10, 0.02, dt=1.0)
        self.assertEqual(a["point_seconds"] - b["point_seconds"], 1.0)
        lo, hi = paired_gain_bounds(a, b)
        self.assertLessEqual(lo, -1.0)
        self.assertGreaterEqual(hi, -1.0)
        self.assertEqual((lo, hi), (-1.0, 1.0))

    def test_random_pointwise_bounds_contain_truth(self):
        rng = np.random.default_rng(400)
        true = rng.normal(0, 0.15, 1000)
        ref = rng.uniform(-0.02, 0.02, 1000)
        valid = rng.random(1000) > 0.1
        on_time = rng.random(1000) > 0.1
        dt = rng.uniform(0.03, 0.07, 1000)
        out = usable_time_bounds(abs(true - ref), 0.15, 0.02, valid=valid, on_time=on_time, dt=dt)
        truth = dt @ (valid & on_time & (abs(true) <= 0.15))
        self.assertLessEqual(out["lower_seconds"], truth)
        self.assertGreaterEqual(out["upper_seconds"], truth)

    def test_missing_reference_is_unknown_not_failure(self):
        out = usable_time_bounds([np.nan, 0.02], 0.1, 0.01, dt=1)
        self.assertEqual(out["lower_seconds"], 1)
        self.assertEqual(out["upper_seconds"], 2)
        self.assertEqual(out["unknown_reference_seconds"], 1)

    def test_deadline_and_validity_override_accuracy(self):
        out = usable_time_bounds([0, 0, 0], 0.1, 0.01,
                                 valid=[True, False, True], on_time=[False, True, True], dt=0.5)
        self.assertEqual(out["upper_seconds"], 0.5)
        self.assertEqual(out["lower_seconds"], 0.5)

    def test_rotation_combination(self):
        out = usable_time_bounds([0.01, 0.01], 0.1, 0.01, dt=1,
                                 reference_rotation_errors=[0.01, 0.3], rotation_threshold=0.1,
                                 reference_rotation_bounds=0.01)
        self.assertEqual(out["upper_seconds"], 1)


class TestExecution(unittest.TestCase):
    def test_fork_preserves_complete_input_state_and_stream(self):
        cfg = Config(horizon_steps=50)
        stream = generate_stream(223, "test", cfg)
        state = State()
        before = asdict(state)
        texture = stream.texture.copy()
        zero, one = paired_rollout(state, stream, FixedPolicy("native"), cfg)
        self.assertEqual(before, asdict(state))
        np.testing.assert_array_equal(texture, stream.texture)
        self.assertEqual(zero.final_state.tick, 50)
        self.assertEqual(one.final_state.tick, 50)
        self.assertEqual(len(zero.records), 50)
        self.assertEqual(len(one.records), 50)

    def test_aa_determinism(self):
        cfg = Config(horizon_steps=45)
        stream = generate_stream(1, "aa", cfg)
        a = rollout(stream, FixedPolicy("risk_threshold"), cfg)
        b = rollout(stream, FixedPolicy("risk_threshold"), cfg)
        self.assertEqual(a.records, b.records)
        self.assertEqual(asdict(a.final_state), asdict(b.final_state))

    def test_refusal_counted_and_positive_wait(self):
        cfg = Config(horizon_steps=30)
        stream = generate_stream(1, "refusal", cfg)
        stream.texture[0] = 0.05
        state = State()
        record = step(state, stream, cfg, 1)
        self.assertEqual(state.requests, 1)
        self.assertEqual(state.refused, 1)
        self.assertEqual(state.accepted, 0)
        self.assertGreater(state.next_decision_tick, 0)
        self.assertEqual(state.tick, 1)
        self.assertEqual(record["time_seconds"], 0)

    def test_cancel_preserves_request_accounting(self):
        cfg = Config(horizon_steps=30)
        state = State(queue=[Job("extra", 10, 0.5, 0.5, 0)], extra_phase="queued", requests=1, accepted=1)
        self.assertTrue(cancel_extra(state, cfg))
        self.assertEqual(state.canceled, 1)
        self.assertEqual(state.requests, 1)
        self.assertEqual(state.queue, [])
        self.assertFalse(decision_eligible(state, cfg))

    def test_one_extra_pending_and_legal_lifecycle(self):
        cfg = Config(horizon_steps=80)
        stream = generate_stream(11, "stages", cfg)
        out = rollout(stream, FixedPolicy("always_request"), cfg)
        for tick, old, new in out.final_state.event_log:
            self.assertIn(new, EXTRA_TRANSITIONS[old])
        for cp in out.checkpoints:
            self.assertLessEqual(sum(j.kind == "extra" for j in cp.queue), 1)
        self.assertEqual(out.final_state.requests, out.final_state.accepted + out.final_state.refused)
        self.assertEqual(out.final_state.accepted,
                         out.final_state.reflected + out.final_state.canceled +
                         sum(j.kind == "extra" for j in out.final_state.queue))

    def test_common_endpoint_no_reward_after_terminal(self):
        cfg = Config(horizon_steps=30)
        stream = generate_stream(11, "terminal", cfg)
        state = State(tick=29, last_native_tick=28)
        out = rollout(stream, FixedPolicy("native"), cfg, initial=state, first_action=1)
        self.assertEqual(len(out.records), 1)
        self.assertLessEqual(out.summary()["upper_seconds"], cfg.dt)
        self.assertEqual(out.final_state.tick, cfg.horizon_steps)
        with self.assertRaises(ValueError):
            step(out.final_state, stream, cfg)

    def test_mask_blocks_impossible_transition(self):
        p = masked_transition_probabilities([[5, 100, -5], [9, 4, 0]], [[1, 0, 1], [0, 1, 0]])
        self.assertEqual(p[0, 1], 0)
        np.testing.assert_allclose(p.sum(axis=1), 1)
        np.testing.assert_array_equal(p[1], [0, 1, 0])
        with self.assertRaises(ValueError):
            masked_transition_probabilities([0, 1], [False, False])


class TestPolicySemantics(unittest.TestCase):
    def test_repeated_counterexample_and_performance_identity(self):
        out = repeated_intervention_counterexample()
        self.assertGreater(out["first_only"], out["always_wait"])
        self.assertGreater(out["last_only"], out["always_wait"])
        self.assertLess(out["always_request"], out["always_wait"])
        self.assertAlmostEqual(out["continuation_effects"]["wait"], 0.1)
        self.assertAlmostEqual(out["continuation_effects"]["request_if_fresh"], 0)
        self.assertAlmostEqual(out["continuation_effects"]["always_request"], -0.7)
        self.assertAlmostEqual(out["performance_difference"], out["sum_advantages_under_new_policy"])

    def test_uncertainty_retains_current_policy(self):
        coefficient = np.zeros((78, 3))  # 1+11+11*12/2
        cfg = Config(horizon_steps=30)
        stream = generate_stream(11, "fallback", cfg)
        policy = DirectValuePolicy(QuadraticRegressor(coefficient), threshold=0.1,
                                   fallback=FixedPolicy("always_request"))
        self.assertEqual(policy.action(State(), stream, cfg), 1)

    def test_positive_decision_interval_required(self):
        with self.assertRaises(ValueError):
            Config(decision_steps=0)


if __name__ == "__main__":
    unittest.main()
