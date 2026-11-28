"""Raw-image matrix reported separately from the sparse controlled-bias family."""
from dataclasses import replace
from itertools import product
from time import perf_counter

import numpy as np
import pandas as pd

from ..baselines.open3d import Open3DAdapter, RGBDProblem
from ..c_v7 import pose_loss
from ..contracts.pose import RuntimeTrace, canonical
from ..rgbd_backend import K
from .matrix import REPEATS, scheduled
from .metrics import observation, aligned
from .recordings import checked_frames, read_frame, sparse_problem

RUNTIME_REPEATS = 5


def _median_estimate(estimates):
    """Require deterministic status/pose and retain the median measured stage times."""
    first = estimates[0]
    if any(e.reason != first.reason or e.input_sha256 != first.input_sha256
           or e.config.sha256 != first.config.sha256
           or e.prerequisite_sha256 != first.prerequisite_sha256 for e in estimates):
        raise ValueError("Open3D repeated runs changed status or provenance")
    if first.pose is None:
        if any(e.pose is not None for e in estimates):
            raise ValueError("Open3D repeated runs changed validity")
    elif any(e.pose is None or not np.allclose(e.pose, first.pose, atol=1e-10, rtol=1e-10)
             for e in estimates):
        raise ValueError("Open3D repeated runs changed pose")
    names = [name for name, _ in first.runtime.stages]
    if any([name for name, _ in e.runtime.stages] != names for e in estimates):
        raise ValueError("Open3D repeated runs changed runtime stages")
    stages = tuple((name, float(np.median([dict(e.runtime.stages)[name] for e in estimates])))
                   for name in names)
    incremental = float(np.median([e.runtime.incremental_seconds for e in estimates]))
    solver_values = [e.runtime.solver_seconds for e in estimates]
    solver = None if any(v is None for v in solver_values) else float(np.median(solver_values))
    return replace(first, runtime=RuntimeTrace(stages, incremental, solver))


def _timed(adapter, problem, seed, prior, repeats=RUNTIME_REPEATS):
    if type(repeats) is not int or repeats < 1:
        raise ValueError("runtime repeats must be a positive integer")
    return _median_estimate([adapter.estimate(problem, seed, baseline=prior)
                             for _ in range(repeats)])


def direct_matrix(records, assisted=False, adapters=None, runtime_repeats=RUNTIME_REPEATS):
    if adapters is None:
        adapters = {f"open3d_{term}_{init}": Open3DAdapter(term, init)
                    for term, init in product(("color", "hybrid"),
                                              ("identity", "pnp") if assisted else ("identity",))}
    else:
        adapters = dict(adapters)
        if not adapters or len(adapters) != len(set(adapters)):
            raise ValueError("named Open3D adapters required")
    rows = []
    for record in records:
        root, frames, refs = checked_frames(record)
        for i, (a, b, ref) in enumerate(zip(frames, frames[1:], refs), 1):
            start = perf_counter()
            source, target = read_frame(root, a), read_frame(root, b)
            loaded = perf_counter() - start
            start = perf_counter()
            intrinsics = record.get("intrinsics", K)
            problem = RGBDProblem(*source, *target, intrinsics)
            input_time = loaded + (perf_counter() - start)
            start = perf_counter()
            sparse, _ = sparse_problem(a, b, source, target, record["depth_scale"], intrinsics)
            matching = perf_counter() - start
            bases = {}
            for sampler in sorted({sampler for _, sampler in REPEATS}):
                seed = sampler * 1000003 + i
                base = scheduled("no_correction", sparse, seed, 48)
                bases[sampler] = replace(base, runtime=base.runtime.with_prefix((("matching", matching),)))
            deterministic = {}
            for key, adapter in adapters.items():
                if adapter.initialization == "identity":
                    estimate = _timed(adapter, problem, i, None, runtime_repeats)
                    deterministic[(key, None)] = replace(
                        estimate, runtime=estimate.runtime.with_prefix((("rgbd_input", input_time),)))
                else:
                    for sampler, base in bases.items():
                        seed = sampler * 1000003 + i
                        estimate = _timed(adapter, problem, seed, base, runtime_repeats)
                        deterministic[(key, sampler)] = replace(
                            estimate, runtime=estimate.runtime.with_prefix((("rgbd_input", input_time),)))
            for label, sampler in REPEATS:
                seed = sampler * 1000003 + i
                base = bases[sampler]
                for key, adapter in adapters.items():
                    estimate = deterministic[(key, None if adapter.initialization == "identity" else sampler)]
                    estimate = replace(estimate, seed=seed)
                    rows.append({"sequence": record["canonical_id"], "pair": i, "label_seed": label,
                                 "sampler_seed": sampler, "method": key,
                                 "baseline_pose": canonical(base.pose.tolist()) if base.pose is not None else "",
                                 **observation(estimate, ref, pose_loss(base.pose, ref))})
    raw = pd.DataFrame(rows)
    aligned(raw, adapters, REPEATS)
    return raw
