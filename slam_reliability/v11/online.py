"""Allowlisted context and deterministic, reference-free selectors for Phase 2."""
from __future__ import annotations

import numpy as np
import pandas as pd

from .candidates import ONLINE, PARTIAL

COMMON = (
    "correspondences", "depth_p10_m", "depth_median_m", "depth_p90_m", "flow_median_px",
    "baseline_jac_condition", "hypothesis_inlier_gap", "hypothesis_dispersion_m",
    "hypothesis_dispersion_rad", "baseline_full_translation_m", "baseline_full_rotation_rad",
    "baseline_full_jaccard", "baseline_motion_m", "baseline_motion_rad", "previous_motion_m",
    "previous_residual_median_px", "previous_inlier_fraction", "previous_balanced_duration",
)
MEASUREMENTS = (
    "valid", "inliers", "mask_jaccard", "residual_mask_jaccard", "crossing_fraction",
    "correction_p95_px", "shift_m", "shift_rad", "residual_median_px", "residual_p90_px",
    "residual_p95_px", "quadrants", "bbox_area_fraction",
)
FEATURES = (*COMMON, *(f"{action}_{field}" for action in ONLINE for field in MEASUREMENTS))
DENIED = ("reference", "reference_pose", "reference_valid", "future_loss", "future_action",
          "sequence_length", "remaining_fraction", "remaining_episode_fraction", "oracle_action",
          "oracle_loss", "true_coefficients", "loss", "translation_error_m", "rotation_error_rad")
KEY = ["sequence", "pair"]


def online_frame(frame):
    if not frame.columns.is_unique or set(frame.columns) != set(FEATURES):
        raise ValueError("online inputs must exactly match the deployable feature allowlist")
    if not all(pd.api.types.is_numeric_dtype(frame[col]) for col in FEATURES):
        raise ValueError("online measurements must be numeric")
    return frame.loc[:, FEATURES]


def make_context(pairs, legal):
    if set(legal.action) != set(ONLINE):
        raise ValueError("unknown, missing or oracle action in online context")
    common = pairs.set_index(KEY, verify_integrity=True).loc[:, COMMON]
    wide = legal.pivot(index=KEY, columns="action", values=list(MEASUREMENTS))
    wide.columns = [f"{action}_{field}" for field, action in wide.columns]
    return online_frame(common.loc[wide.index].join(wide, validate="one_to_one"))


def regime(name):
    suffix = name.removeprefix("rgbd_dataset_freiburg3_")
    scene, _, motion = suffix.partition("_")
    return {"motion": motion if motion in ("static", "xyz", "rpy", "halfsphere") else "mixed",
            "scene": scene, "range_metadata": "far" if suffix.endswith("_far") else "unspecified",
            "texture_metadata": "textured" if "_texture_" in suffix else "unspecified"}


# Fixed grid in physical units. Each fold chooses among these profiles on its other nine records.
# Tuple fields: crossing, residual-mask Jaccard, correction px, Jacobian condition, baseline
# motion (m/rad), candidate-to-baseline displacement (m/rad), minimum inliers.
LIMIT_NAMES = ("max_crossing", "min_jaccard", "max_px", "max_condition", "max_motion_m",
               "max_motion_rad", "max_shift_m", "max_shift_rad", "min_inliers")
LIMITS = {
    "tight": (.10, .80, 2., 80., .05, .05, .005, .003, 32),
    "middle": (.25, .60, 4., 200., .15, .15, .015, .010, 20),
    "wide": (.45, .40, 6., 500., .30, .30, .040, .025, 12),
}
DYNAMIC = ("applicable_else_N", "applicable_else_M", "max_safe_partial", "guarded_F")
FAMILIES = (*ONLINE, *DYNAMIC)


def safe_partial(x, action, limits):
    crossing, jaccard, correction, condition, motion_m, motion_rad, shift_m, shift_rad, support = limits
    def column(field):
        return x[f"{action}_{field}"].to_numpy()
    # NaNs and absent poses fail closed. For fixed-mask LM the solver mask is invariant;
    # the 3-pixel post-fit consensus Jaccard is the informative stability check.
    return ((column("valid") == 1) & (column("inliers") >= support)
            & (column("crossing_fraction") <= crossing) & (column("residual_mask_jaccard") >= jaccard)
            & (column("correction_p95_px") <= correction) & (x.baseline_jac_condition.to_numpy() <= condition)
            & (x.baseline_motion_m.to_numpy() <= motion_m) & (x.baseline_motion_rad.to_numpy() <= motion_rad)
            & (column("shift_m") <= shift_m) & (column("shift_rad") <= shift_rad))


def choose(frame, family, profile="fixed"):
    x = online_frame(frame)
    if family in ONLINE and profile == "fixed":
        return np.full(len(x), family, dtype="U4")
    if family not in DYNAMIC or profile not in LIMITS:
        raise ValueError("unknown online rule or threshold profile")
    out = np.full(len(x), "N" if family == "applicable_else_N" else "M", dtype="U4")
    if family == "max_safe_partial":
        for action in PARTIAL:
            out[safe_partial(x, action, LIMITS[profile])] = action
    else:
        admitted = safe_partial(x, "P100", LIMITS[profile])
        out[admitted] = "F" if family == "guarded_F" else "P100"
    return out


def taxonomy(row):
    """First matching proxy wins. Absolute limits are independent of labels and fold fits."""
    if not row.valid:
        return "estimator_invalidity"
    if row.correspondences < 40 or row.inliers < 16:
        return "low_support"
    if (row.action in ("F", "TF") and row.hypothesis != row.baseline_hypothesis
            and (row.shift_m > .02 or row.shift_rad > .015)):
        return "branch_swap"
    if row.mask_jaccard < .5 or row.residual_mask_jaccard < .5:
        return "inlier_topology_collapse"
    if row.correction_p95_px > 4. and row.crossing_fraction > .25:
        return "excessive_correction"
    if row.baseline_jac_condition > 200. or row.quadrants < 3 or row.bbox_area_fraction < .08:
        return "degeneracy_proxy"
    return "unclassified"


CATEGORIES = ("estimator_invalidity", "low_support", "branch_swap", "inlier_topology_collapse",
              "excessive_correction", "degeneracy_proxy", "unclassified")
