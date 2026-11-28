"""Offline reference loading with explicit duplicate and interpolation-gap rules.

Raw groundtruth files are never edited. Ambiguous duplicate timestamps are
not averaged or selected using estimator outcomes. Query times whose bracketing
endpoints include a conflicting timestamp receive no reference.
"""
from __future__ import annotations
import hashlib
from pathlib import Path
import numpy as np
from scipy.spatial.transform import Rotation, Slerp


def reference_poses_v3(path, timestamps, *, max_gap_seconds=.05, return_audit=False):
    source=Path(path)/'groundtruth.txt'
    values=np.loadtxt(source,ndmin=2)
    if values.ndim!=2 or values.shape[1]!=8 or not np.isfinite(values).all():
        raise ValueError('reference file must contain finite timestamp/translation/quaternion rows')
    if max_gap_seconds<=0 or not np.isfinite(max_gap_seconds):
        raise ValueError('reference interpolation gap must be finite and positive')
    queries=np.asarray(timestamps,float)
    if queries.ndim!=1 or not np.isfinite(queries).all():
        raise ValueError('finite query timestamps required')
    original_nonincreasing=int(np.sum(np.diff(values[:,0])<=0))
    values=values[np.argsort(values[:,0],kind='stable')]
    times,first,counts=np.unique(values[:,0],return_index=True,return_counts=True)
    representatives=values[first]
    rotations=Rotation.from_quat(representatives[:,4:8])
    bad=np.zeros(len(times),bool)
    duplicates=[]
    for j in np.flatnonzero(counts>1):
        group=values[first[j]:first[j]+counts[j]]
        positional=float(np.max(np.linalg.norm(group[:,1:4]-group[0,1:4],axis=1)))
        group_rotations=Rotation.from_quat(group[:,4:8])
        angular=float(np.max((group_rotations[0].inv()*group_rotations).magnitude()))
        bad[j]=positional>1e-12 or angular>1e-12
        duplicates.append({'timestamp':float(times[j]),'rows':int(counts[j]),
                           'translation_spread_m':positional,'rotation_spread_rad':angular,
                           'conflicting':bool(bad[j])})
    interpolator=Slerp(times,rotations) if len(times)>=2 else None
    result=[];reasons=[]
    for stamp in queries:
        right=int(np.searchsorted(times,stamp,side='left'))
        if right<len(times) and stamp==times[right]:
            if bad[right]:
                result.append(None);reasons.append('ambiguous_duplicate_timestamp');continue
            pose=np.eye(4);pose[:3,3]=representatives[right,1:4]
            pose[:3,:3]=rotations[right].as_matrix()
            result.append(pose);reasons.append('exact_reference');continue
        if right==0 or right==len(times):
            result.append(None);reasons.append('outside_reference_range');continue
        left=right-1
        if bad[left] or bad[right]:
            result.append(None);reasons.append('ambiguous_duplicate_bracket');continue
        if times[right]-times[left]>max_gap_seconds:
            result.append(None);reasons.append('reference_gap_exceeds_limit');continue
        pose=np.eye(4)
        fraction=(stamp-times[left])/(times[right]-times[left])
        pose[:3,3]=(1-fraction)*representatives[left,1:4]+fraction*representatives[right,1:4]
        pose[:3,:3]=interpolator([stamp]).as_matrix()[0]
        result.append(pose);reasons.append('interpolated_reference')
    audit={
        'source_sha256':hashlib.sha256(source.read_bytes()).hexdigest(),
        'source_rows':len(values),'unique_timestamps':len(times),
        'original_nonincreasing_pairs':original_nonincreasing,
        'duplicate_groups':duplicates,'conflicting_duplicate_groups':int(bad.sum()),
        'max_gap_seconds':max_gap_seconds,'queries':len(queries),
        'available_reference_queries':sum(p is not None for p in result),
        'query_reasons':reasons,
        'reason_counts':{r:reasons.count(r) for r in sorted(set(reasons))},
        'policy':'raw file preserved; no ambiguous-pose averaging; discard queries touching conflicting duplicate endpoints; maximum interpolation gap 50 ms',
        'scope':'offline reference-relative evaluation only; no verified true-pose error bound',
    }
    return (result,audit) if return_audit else result
