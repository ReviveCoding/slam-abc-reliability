"""Small auditable RGB-D keyframe odometry backend for integration pilots.

This is not ORB-SLAM3. It uses ORB image descriptors, RGB-D 3D/2D matching,
PnP-RANSAC and keyframe anchoring. No BA, loop closure, learned semantics or IMU.
Ground-truth poses are exclusively handled by the separate evaluation helpers.
"""
from __future__ import annotations
from dataclasses import dataclass, field
import copy
import json
from pathlib import Path
import time
import numpy as np
from scipy.spatial.transform import Rotation, Slerp
try:
    import cv2
except ImportError as exc:
    raise ImportError('Install the pinned opencv-python-headless dependency for RGB-D pilots') from exc

# The dataset authors recommend the registered-depth ROS-default intrinsics.
K = np.array([[525., 0., 319.5], [0., 525., 239.5], [0., 0., 1.]])
cv2.setNumThreads(1)


def invert_pose(t):
    out = np.eye(4)
    out[:3,:3] = t[:3,:3].T
    out[:3,3] = -out[:3,:3] @ t[:3,3]
    return out


def product_update(t, delta):
    out = t.copy()
    out[:3,3] += delta[:3]
    out[:3,:3] = t[:3,:3] @ Rotation.from_rotvec(delta[3:]).as_matrix()
    return out


def pose_error(estimate, reference):
    return np.r_[estimate[:3,3]-reference[:3,3],
                 -Rotation.from_matrix(estimate[:3,:3].T @ reference[:3,:3]).as_rotvec()]


def project(points_reference, pose_reference_camera):
    points = (points_reference - pose_reference_camera[:3,3]) @ pose_reference_camera[:3,:3]
    z = np.maximum(points[:,2], 1e-8)
    return np.column_stack((K[0,0]*points[:,0]/z+K[0,2], K[1,1]*points[:,1]/z+K[1,2]))


def projection_jacobian(points, pose, step=1e-6):
    jac = np.empty((len(points),2,6))
    for k in range(6):
        d = np.zeros(6); d[k]=step
        jac[:,:,k] = (project(points,product_update(pose,d))-project(points,product_update(pose,-d)))/(2*step)
    return jac


@dataclass
class Features:
    timestamp: float
    pixels: np.ndarray
    descriptors: np.ndarray
    points: np.ndarray
    depth_valid: np.ndarray
    extract_seconds: float


@dataclass
class Matches:
    points: np.ndarray
    pixels: np.ndarray
    descriptor_distance: np.ndarray
    source_pixels: np.ndarray


class RGBDSequence:
    def __init__(self, path, use_cache=True):
        self.path = Path(path)
        self.name = self.path.name
        self.manifest = json.loads((self.path/'subset_manifest.json').read_text())
        self.pairs = self.manifest['pairs']
        self.features=[]
        cache=self.path/'pilot_features_v1.npz'
        if use_cache and cache.is_file():
            with np.load(cache,allow_pickle=False) as arrays:
                for i,row in enumerate(self.pairs):
                    prefix=f'f{i}_'
                    self.features.append(Features(row['timestamp'],arrays[prefix+'pixels'],arrays[prefix+'descriptors'],
                        arrays[prefix+'points'],arrays[prefix+'depth_valid'],float(arrays[prefix+'seconds'])))
        else:
            extractor=cv2.ORB_create(nfeatures=1800, fastThreshold=15)
            saved={}
            for i,row in enumerate(self.pairs):
                start=time.perf_counter()
                gray=cv2.imread(str(self.path/row['rgb']),cv2.IMREAD_GRAYSCALE)
                depth=cv2.imread(str(self.path/row['depth']),cv2.IMREAD_UNCHANGED)
                if gray is None or depth is None:
                    raise RuntimeError('Missing extracted RGB-D image')
                keypoints,descriptors=extractor.detectAndCompute(gray,None)
                pixels=np.asarray([k.pt for k in keypoints],dtype=np.float64).reshape(-1,2)
                if descriptors is None: descriptors=np.empty((0,32),dtype=np.uint8)
                coords=np.rint(pixels).astype(int)
                z=depth[np.clip(coords[:,1],0,479),np.clip(coords[:,0],0,639)].astype(float)/5000.
                valid=(z>.2)&(z<6.)
                points=np.column_stack(((pixels[:,0]-K[0,2])*z/K[0,0],(pixels[:,1]-K[1,2])*z/K[1,1],z))
                seconds=time.perf_counter()-start
                feature=Features(row['timestamp'],pixels,descriptors,points,valid,seconds)
                self.features.append(feature)
                prefix=f'f{i}_'
                for key,value in [('pixels',pixels),('descriptors',descriptors),('points',points),('depth_valid',valid),('seconds',seconds)]:
                    saved[prefix+key]=value
            np.savez_compressed(cache,**saved)
        self.match_cache={}
        self.pose_cache={}

    def matches(self,reference,current):
        key=(reference,current)
        if key not in self.match_cache:
            a,b=self.features[reference],self.features[current]
            matcher=cv2.BFMatcher(cv2.NORM_HAMMING)
            if len(a.descriptors)<2 or len(b.descriptors)<2:
                keep=[]
            else:
                pairs=matcher.knnMatch(a.descriptors,b.descriptors,k=2)
                proposed=[x[0] for x in pairs if len(x)==2 and x[0].distance<.75*x[1].distance and a.depth_valid[x[0].queryIdx]]
                proposed.sort(key=lambda m:(m.distance,m.queryIdx,m.trainIdx))
                seen=set();keep=[]
                for m in proposed:
                    if m.trainIdx not in seen: keep.append(m);seen.add(m.trainIdx)
            ia=np.asarray([m.queryIdx for m in keep],dtype=int)
            ib=np.asarray([m.trainIdx for m in keep],dtype=int)
            self.match_cache[key]=Matches(a.points[ia],b.pixels[ib],np.asarray([m.distance for m in keep]),a.pixels[ia])
        return self.match_cache[key]

    def registration(self,reference,current):
        key=(reference,current)
        if key not in self.pose_cache:
            m=self.matches(reference,current)
            self.pose_cache[key]=estimate_pose(m.points,m.pixels,seed=reference*100003+current)
        return self.pose_cache[key]


def estimate_pose(points,pixels,seed=0):
    start=time.perf_counter()
    details={'matches':len(points),'valid':False,'inliers':0,'inlier_fraction':0.,'reprojection_rmse_px':None}
    if len(points)<8:
        details['seconds']=time.perf_counter()-start
        return None,np.zeros(len(points),dtype=bool),details
    cv2.setRNGSeed(int(seed) % 2147483647)
    ok,rvec,tvec,indices=cv2.solvePnPRansac(np.ascontiguousarray(points),np.ascontiguousarray(pixels),K,None,
        iterationsCount=120,reprojectionError=3.,confidence=.999,flags=cv2.SOLVEPNP_EPNP)
    mask=np.zeros(len(points),dtype=bool)
    if ok and indices is not None and len(indices)>=8:
        mask[indices.ravel()]=True
        rvec,tvec=cv2.solvePnPRefineLM(points[mask],pixels[mask],K,None,rvec,tvec)
        camera_reference=np.eye(4)
        camera_reference[:3,:3]=cv2.Rodrigues(rvec)[0]
        camera_reference[:3,3]=tvec.ravel()
        pose=invert_pose(camera_reference)
        residual=pixels-project(points,pose)
        details.update(valid=bool(np.isfinite(pose).all()),inliers=int(mask.sum()),inlier_fraction=float(mask.mean()),
                       reprojection_rmse_px=float(np.sqrt(np.mean(np.sum(residual[mask]**2,axis=1)))))
        if not details['valid'] or not np.isfinite(details['reprojection_rmse_px']):
            pose=None
            details['valid']=False
            details['failure_reason']='nonfinite_pose_or_reprojection'
    else:
        pose=None
    details['seconds']=time.perf_counter()-start
    return pose,mask,details


def reference_poses(path,timestamps):
    """Offline evaluation only; never called by matching or pose estimation."""
    values=np.loadtxt(Path(path)/'groundtruth.txt')
    times=values[:,0]
    rotations=Rotation.from_quat(values[:,4:8])
    interpolator=Slerp(times,rotations)
    result=[]
    for timestamp in timestamps:
        if timestamp<times[0] or timestamp>times[-1]:
            result.append(None);continue
        pose=np.eye(4)
        pose[:3,3]=[np.interp(timestamp,times,values[:,j]) for j in (1,2,3)]
        pose[:3,:3]=interpolator([timestamp]).as_matrix()[0]
        result.append(pose)
    return result


def recovery_problem(matches,contamination=0.,seed=0):
    """ROI exclusion and residual-group recovery mechanism, without GT inputs.

The ROI is a fixed synthetic exclusion mask, not a semantic motion detector.
Four fixed spatial groups yield eight count-normalized residual coordinates.
This scaling alone does not whiten correlated measurement noise.
"""
    pixels=matches.pixels.copy()
    roi=(np.abs(pixels[:,0]-319.5)<160)&(np.abs(pixels[:,1]-239.5)<130)
    if contamination:
        rng=np.random.default_rng(seed)
        group=((pixels[:,0]>319.5).astype(int)+2*(pixels[:,1]>239.5).astype(int))
        shifts=rng.normal(0,contamination,size=(4,2))
        pixels[roi]+=shifts[group[roi]]
    trusted=~roi
    baseline, inliers, details=estimate_pose(matches.points[trusted],pixels[trusted],seed)
    full, _, full_details=estimate_pose(matches.points,pixels,seed)
    if baseline is None:
        return None,details,full,full_details
    base_points=matches.points[trusted][inliers]
    base_jac=projection_jacobian(base_points,baseline).reshape(-1,6)
    candidate_points=matches.points[roi]
    candidate_pixels=pixels[roi]
    pred=project(candidate_points,baseline)
    jac=projection_jacobian(candidate_points,baseline)
    groups=((candidate_pixels[:,0]>319.5).astype(int)+2*(candidate_pixels[:,1]>239.5).astype(int))
    z=np.zeros(8);j=np.zeros((8,6));counts=[]
    for group_id in range(4):
        mask=(groups==group_id)
        counts.append(int(mask.sum()))
        if mask.any():
            scale=np.sqrt(mask.sum())
            z[2*group_id:2*group_id+2]=(candidate_pixels[mask]-pred[mask]).mean(axis=0)*scale
            j[2*group_id:2*group_id+2]=jac[mask].mean(axis=0)*scale
    hessian=base_jac.T@base_jac+j.T@j
    damping=max(np.trace(hessian)/6*1e-6,1e-6)
    gain=np.linalg.solve(hessian+damping*np.eye(6),j.T)
    context=int(np.linalg.norm(z)/np.sqrt(max(sum(counts),1))>3.)
    return {'baseline':baseline,'z':z,'g':gain,'context':context,'counts':counts,
            'candidate_count':sum(counts),'trusted_count':int(trusted.sum())},details,full,full_details


@dataclass
class TrackerState:
    index: int=0
    keyframe: int=0
    keyframe_pose: np.ndarray=field(default_factory=lambda:np.eye(4))
    pose: np.ndarray=field(default_factory=lambda:np.eye(4))
    valid: bool=True
    history: list=field(default_factory=list)
    extra_requests: int=0
    keyframe_count: int=1

    def clone(self): return copy.deepcopy(self)


class KeyframeTracker:
    """Deterministic image-geometry pilot. Keyframe changes apply immediately.

    Native insertions occur at age 8 or <40 inliers. Additional requests need
    age>=2. Queues and simulated processing delays live in b_policy.py, not here.
    """
    def __init__(self,sequence,state=None):
        self.sequence=sequence
        self.state=TrackerState() if state is None else state.clone()

    def step(self,index,policy=None,forced=None):
        state=self.state
        if index<=state.index: raise ValueError('Frames must advance')
        relative,mask,details=self.sequence.registration(state.keyframe,index)
        age=index-state.keyframe
        valid=(relative is not None and bool(details.get('valid', False))
               and bool(np.isfinite(relative).all()))
        if valid: state.pose=state.keyframe_pose@relative
        state.valid=valid;state.index=index
        rmse=details['reprojection_rmse_px']
        rmse_feature=10. if rmse is None or not np.isfinite(rmse) else np.clip(rmse,0.,10.)
        feature=np.array([age/8,details['matches']/500,details['inliers']/500,
            details['inlier_fraction'],rmse_feature/5,
            float(np.mean([h['valid'] for h in state.history[-3:]])) if state.history else 1.])
        native=valid and (age>=8 or details['inliers']<40)
        legal=valid and age>=2 and not native
        extra=bool(forced) if forced is not None else bool(policy(feature)) if policy is not None and legal else False
        extra=extra and legal
        event={'index':index,'timestamp':self.sequence.features[index].timestamp,'pose':state.pose.copy(),
            'valid':valid,'features':feature,'native_keyframe':native,'extra_keyframe':extra,
            'legal':legal,'keyframe_before':state.keyframe,'registration_seconds':details['seconds'],
            'inliers':details['inliers'],'matches':details['matches']}
        if native or extra:
            state.keyframe=index;state.keyframe_pose=state.pose.copy();state.keyframe_count+=1
            state.extra_requests+=int(extra)
        state.history.append({k:v for k,v in event.items() if k not in ('pose','features')})
        return event

    def insert_current(self):
        if not self.state.valid or self.state.index-self.state.keyframe<2: return False
        self.state.keyframe=self.state.index
        self.state.keyframe_pose=self.state.pose.copy()
        self.state.extra_requests+=1;self.state.keyframe_count+=1
        return True
