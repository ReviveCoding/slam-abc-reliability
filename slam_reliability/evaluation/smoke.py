"""Repeatable geometry fixtures with an asymmetric, non-identity camera pose."""
from dataclasses import replace
from time import perf_counter

import cv2
import numpy as np
import pandas as pd

from ..contracts.pose import PoseProblem
from ..rgbd_backend import K, project
from ..c_v7 import pose_loss
from .matrix import defaults, scheduled
from .metrics import observation

CASES = ("exact", "gaussian_noise", "outliers_20", "outliers_50", "planar", "low_parallax",
         "insufficient", "invalid_depth")


def example(case):
    rng = np.random.default_rng(90210)
    x = rng.uniform([-1, -.7, 1.3], [1, .7, 4.5], size=(120, 3))
    reference = np.eye(4)
    reference[:3, :3] = cv2.Rodrigues(np.array([.035, -.06, .012]))[0]
    reference[:3, 3] = [.08, -.02, .04]
    if case == "low_parallax":
        reference[:3, 3] *= .001
    if case == "planar":
        x[:, 2] = 2.8
    uv = project(x, reference)
    if case == "gaussian_noise":
        uv += rng.normal(0, .45, uv.shape)
    if case.startswith("outliers_"):
        ids = rng.choice(len(x), len(x) * int(case.split("_")[1]) // 100, replace=False)
        uv[ids] = rng.uniform([0, 0], [640, 480], (len(ids), 2))
    if case == "insufficient":
        x, uv = x[:3], uv[:3]
    if case == "invalid_depth":
        x[0, 2] = -1
        x[1, 2] = np.nan
    return PoseProblem(x, uv, K), reference


def run_smoke():
    rows = []
    for i, case in enumerate(CASES):
        start = perf_counter()
        p, ref = example(case)
        frontend = perf_counter() - start
        for seed in (101, 211):
            prior = scheduled("no_correction", p, seed, 48)
            base_loss = pose_loss(prior.pose, ref)
            for key, adapter in defaults().items():
                e = adapter.estimate(p, seed, baseline=prior if adapter.solver == "mask_lm" else None)
                e = replace(e, runtime=e.runtime.with_prefix((("frontend", frontend),)))
                # Independent geometries never form a contiguous trajectory segment.
                rows.append({"sequence": "synthetic", "pair": 2 * i, "case": case, "label_seed": 11,
                             "sampler_seed": seed, "method": key, **observation(e, ref, base_loss)})
    return pd.DataFrame(rows)
