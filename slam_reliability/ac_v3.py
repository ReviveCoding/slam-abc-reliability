"""One final action choice for A and C candidates relative to a common pose.

No reference pose, pixel target covariance, or true correction is an input.
The score has a physical interpretation only under the A error-set contract.
"""
from __future__ import annotations
from dataclasses import dataclass
import time
import numpy as np
from .a_v3 import final_pose_candidate


@dataclass
class CommonSelection:
    name: str
    pose: np.ndarray
    action: np.ndarray
    lower_gain: float
    candidates: list[dict]
    candidate_generation_seconds: float
    selection_seconds: float


def select_common_pose(baseline, error_set, candidate_poses, *,
                       candidate_costs=None, translation_cap=.03,
                       rotation_cap=.05, margin=1e-14):
    """Compare actual endpoints once; never add independently accepted actions.

    Ties use the lexicographically smallest candidate name. All generation
    costs are charged, including failed or rejected candidates. A failed
    candidate is represented by None. The caller must count baseline/feature
    costs separately. Every nonzero candidate passes final endpoint capping.
    """
    if 'none' in candidate_poses:
        raise ValueError('none is reserved for the original baseline')
    start=time.perf_counter()
    baseline=np.asarray(baseline,float)
    costs={} if candidate_costs is None else dict(candidate_costs)
    if any(not np.isfinite(x) or x<0 for x in costs.values()):
        raise ValueError('candidate costs must be finite and nonnegative')
    best_name='none'; best_pose=baseline.copy(); best_action=np.zeros(6); best_score=0.
    rows=[{'name':'none','valid':True,'active':False,'lower_gain':0.,'cap_alpha':1.}]
    # Abstention still requires a valid pose, including for an empty error set.
    final_pose_candidate(baseline,baseline,error_set,translation_cap,rotation_cap)
    if error_set.empty:
        rows.extend({'name':name,'valid':False,'active':False,'lower_gain':None,
                     'reason':'empty_error_set'} for name in sorted(candidate_poses))
    else:
        for name in sorted(candidate_poses):
            pose=candidate_poses[name]
            if pose is None:
                rows.append({'name':name,'valid':False,'active':False,'lower_gain':None,
                             'reason':'candidate_estimator_failed'})
                continue
            try:
                final, action, detail=final_pose_candidate(
                    baseline,pose,error_set,translation_cap,rotation_cap)
            except (ValueError,np.linalg.LinAlgError) as exc:
                rows.append({'name':name,'valid':False,'active':False,'lower_gain':None,
                             'reason':str(exc)})
                continue
            score=float(detail['lower_gain'])
            rows.append({'name':name,'valid':bool(np.isfinite(score)),**detail,
                         'lower_gain':score if np.isfinite(score) else None})
            if np.isfinite(score) and score>max(margin,best_score):
                best_name,best_pose,best_action,best_score=name,final,action,score
    return CommonSelection(best_name,best_pose,best_action,best_score,rows,
                           float(sum(costs.values())),time.perf_counter()-start)
