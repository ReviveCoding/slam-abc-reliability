import unittest
from types import SimpleNamespace
import numpy as np
from slam_reliability.rgbd_backend import KeyframeTracker
from experiments.run_rgbd_b import collect_pairs, value_features, score_events


class ScriptedGeometrySequence:
    """Deterministic registration interface for execution-contract unit tests."""
    def __init__(self, count=15):
        self.name = "scripted_geometry"
        self.features = [SimpleNamespace(timestamp=i * 0.1) for i in range(count)]
        self.match_cache, self.pose_cache = {}, {}

    def registration(self, reference, current):
        pose = np.eye(4)
        pose[0, 3] = 0.01 * (current - reference) + 0.0003 * reference * (current - reference)
        details = {"matches": 100, "inliers": 80, "inlier_fraction": 0.8,
                   "reprojection_rmse_px": 0.5, "seconds": 0.001, "valid": True}
        return pose, np.ones(100, dtype=bool), details


class TestImageInterventionContract(unittest.TestCase):
    def test_extra_requires_legal_current_frame(self):
        sequence = ScriptedGeometrySequence()
        tracker = KeyframeTracker(sequence)
        event = tracker.step(1, forced=True)
        self.assertFalse(event["extra_keyframe"])
        event = tracker.step(2, forced=True)
        self.assertTrue(event["extra_keyframe"])
        self.assertEqual(tracker.state.keyframe, 2)
        self.assertEqual(tracker.state.extra_requests, 1)

    def test_native_event_is_not_counted_as_extra(self):
        tracker = KeyframeTracker(ScriptedGeometrySequence())
        for i in range(1, 8):
            tracker.step(i)
        event = tracker.step(8, forced=True)
        self.assertTrue(event["native_keyframe"])
        self.assertFalse(event["legal"])
        self.assertFalse(event["extra_keyframe"])
        self.assertEqual(tracker.state.extra_requests, 0)

    def test_immediate_keyframe_preserves_current_pose_but_changes_future(self):
        sequence = ScriptedGeometrySequence()
        baseline = KeyframeTracker(sequence)
        for i in range(1, 4):
            baseline.step(i)
        old_pose = baseline.state.pose.copy()
        initial = baseline.state.clone()
        zero, one = KeyframeTracker(sequence, initial), KeyframeTracker(sequence, initial)
        self.assertTrue(one.insert_current())
        np.testing.assert_array_equal(one.state.pose, old_pose)
        np.testing.assert_array_equal(baseline.state.pose, old_pose)
        self.assertEqual(baseline.state.keyframe, 0)
        event0, event1 = zero.step(4), one.step(4)
        self.assertGreater(np.linalg.norm(event0["pose"] - event1["pose"]), 0)
        self.assertEqual(len(baseline.state.history), 3)
        self.assertEqual(len(one.state.history), 4)

    def test_partial_pair_windows_have_common_endpoint(self):
        sequence = ScriptedGeometrySequence(13)
        references = []
        for i in range(13):
            pose = np.eye(4)
            pose[0, 3] = 0.01 * i
            references.append(pose)
        x, y, rows = collect_pairs(sequence, 0, references, horizon_frames=4, stride=1)
        self.assertGreater(len(rows), 0)
        self.assertTrue(any(r["partial_final_window"] for r in rows))
        self.assertTrue(all(r["endpoint_frame"] <= 12 for r in rows))
        for row in rows:
            expected = 0.1 * (row["endpoint_frame"] - row["checkpoint_frame"])
            self.assertAlmostEqual(row["duration_seconds"], expected)
        self.assertEqual(x.shape[1], 7)
        self.assertEqual(len(y), len(rows))

    def test_online_features_do_not_include_reference(self):
        raw = np.array([0.5, 0.3, 0.2, 0.7, 0.1, 1.0])
        feature = value_features(raw, index=95, frame_count=100, horizon_frames=20)
        np.testing.assert_array_equal(feature[:6], raw)
        self.assertEqual(feature[-1], 0.2)


if __name__ == "__main__":
    unittest.main()
