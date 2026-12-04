"""Run the RGB-D B pilot with one pose-error pass per policy trajectory.

Use python -m experiments.run_rgbd_b_cached with the frozen pilot's usual arguments.
"""

from __future__ import annotations

import runpy

import numpy as np

from slam_reliability.b_policy import usable_time_bounds


class RouteScorer:
    """Reuse the most recent immutable route while its sensitivity bounds are varied."""

    def __init__(self, score_events):
        self.score_events = score_events
        self.route = None

    def __call__(self, sequence, events, references, *, pos_threshold, rot_threshold,
                 pos_bound=0.0, rot_bound=0.0):
        thresholds = (pos_threshold, rot_threshold)
        if (self.route is None or self.route[0] is not sequence or self.route[1] is not events
                or self.route[2] is not references or self.route[3] != thresholds):
            self.score = self.score_events(
                sequence, events, references, pos_threshold=pos_threshold, rot_threshold=rot_threshold,
                pos_bound=pos_bound, rot_bound=rot_bound,
            )
            self.valid = np.fromiter((event["valid"] for event in events), dtype=bool, count=len(events))
            self.route = sequence, events, references, thresholds
            return self.score
        bounds = usable_time_bounds(
            self.score["position_errors"], pos_threshold, pos_bound, valid=self.valid,
            dt=self.score["durations"], reference_rotation_errors=self.score["rotation_errors"],
            rotation_threshold=rot_threshold, reference_rotation_bounds=rot_bound,
        )
        return dict(self.score, lower_seconds=bounds["lower_seconds"], upper_seconds=bounds["upper_seconds"])


def main():
    # Execute the published CLI in its own namespace, retaining all protocol and output code.
    runner = runpy.run_module("experiments.run_rgbd_b")
    runner["score_events"] = RouteScorer(runner["score_events"])
    runner["main"]()


if __name__ == "__main__":
    main()
