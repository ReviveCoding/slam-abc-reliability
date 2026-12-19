"""Exercise the opt-in paths against the original estimators."""

import numpy as np
import pytest

from slam_reliability import b_policy, c_v3, development
from slam_reliability.rgbd_backend import K


def test_pair_collection_matches_frozen_estimator():
    config = b_policy.Config(horizon_steps=24)
    stream = b_policy.generate_stream(3, "test", config)
    args = ([stream], b_policy.FixedPolicy("delay_aware"), config)
    expected = b_policy.collect_pairs(*args, add_request_branch=True)
    actual = development.collect_pairs(*args, add_request_branch=True)
    assert expected["rows"] and actual["rows"] == expected["rows"]
    for name in ("targets", "x", "occupancy0", "occupancy1"):
        np.testing.assert_array_equal(actual[name], expected[name])


def test_schedule_mapping_preserves_output_and_errors():
    points = np.random.default_rng(71).normal(size=(20, 3))
    points[:, 2] += 7
    pixels = (points @ K.T)[:, :2] / points[:, 2:3]
    ids = np.arange(200, 220)[::-1]
    schedule = c_v3.subset_schedule(ids, 4, hypotheses=12)
    args = (points, pixels, schedule)
    old = c_v3.scheduled_pnp(*args, correspondence_ids=ids)
    new = development.scheduled_pnp(*args, correspondence_ids=ids)
    assert old[2]["valid"] and new[2]["valid"]
    np.testing.assert_allclose(old[0], new[0], atol=1e-10)
    np.testing.assert_array_equal(old[1], new[1])
    for key in ("inlier_ids", "selected_hypothesis", "schedule_sha256", "hypotheses_attempted"):
        assert old[2][key] == new[2][key]
    schedule[-1, 0] = -1
    with pytest.raises(ValueError, match="unavailable physical ID"):
        development.scheduled_pnp(*args, correspondence_ids=ids)
