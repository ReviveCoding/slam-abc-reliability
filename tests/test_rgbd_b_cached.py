from types import SimpleNamespace
from unittest.mock import Mock

import numpy as np

from experiments.run_rgbd_b import score_events
from experiments.run_rgbd_b_cached import RouteScorer


def test_route_cache_equals_frozen_scorer_for_every_metric_and_bound():
    sequence = SimpleNamespace(features=[SimpleNamespace(timestamp=t) for t in (0, .1, .3, .6)])
    references = [None, np.eye(4), None, np.eye(4)]
    pose = np.eye(4)
    pose[0, 3] = .09
    events = [{"index": i, "pose": pose, "valid": i != 3} for i in (1, 2, 3)]
    original = Mock(wraps=score_events)
    cached = RouteScorer(original)
    for pbound, rbound in ((0, 0), (.01, .01), (.03, .1), (.1, .2)):
        kw = dict(pos_threshold=.1, rot_threshold=.2, pos_bound=pbound, rot_bound=rbound)
        expected = score_events(sequence, events, references, **kw)
        actual = cached(sequence, events, references, **kw)
        assert actual.keys() == expected.keys()
        for key in expected:
            np.testing.assert_array_equal(actual[key], expected[key])
    assert original.call_count == 1
    cached(sequence, list(events), references, **kw)
    cached(sequence, events, references, **dict(kw, pos_threshold=.15))
    assert original.call_count == 3
