"""B v2: preventive keyframe control with history and policy-consistent targets.

The RGB-D tracker is unchanged.  Decisions occur after registration and before
the next frame; inserting a keyframe copies the current estimated pose.  No
operation here resets accumulated error, performs BA, or simulates real latency.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from copy import deepcopy
from types import SimpleNamespace
import time
import numpy as np
from scipy.spatial.transform import Rotation

from .rgbd_backend import KeyframeTracker, TrackerState, Matches, invert_pose, project


BASE_NAMES = ["keyframe_age", "match_count", "inlier_count", "inlier_fraction",
              "reprojection_rmse", "past_validity", "remaining_20_frame_fraction"]
HISTORY_NAMES = BASE_NAMES + ["remaining_episode_fraction", "extra_budget_used",
    "last_translation", "last_rotation", "cumulative_translation", "cumulative_rotation",
    "recent_inlier_fraction_mean", "recent_inlier_fraction_trend",
    "recent_rmse_mean", "recent_rmse_trend", "keyframe_rate",
    "depth_mean", "depth_cv", "point_geometry_min_eigen_fraction", "image_spread"]


@dataclass
class History:
    last_pose: np.ndarray = field(default_factory=lambda: np.eye(4))
    distance: float = 0.0
    rotation: float = 0.0
    count: int = 0
    raw: list = field(default_factory=list)

    def clone(self):
        return deepcopy(self)

    def motion(self, pose):
        dp = float(np.linalg.norm(pose[:3, 3] - self.last_pose[:3, 3]))
        dr = float(np.linalg.norm(Rotation.from_matrix(self.last_pose[:3, :3].T @ pose[:3, :3]).as_rotvec()))
        return dp, dr

    def update(self, event):
        if event["valid"]:
            dp, dr = self.motion(event["pose"])
            self.distance += dp
            self.rotation += dr
            self.last_pose = event["pose"].copy()
        self.count += 1
        self.raw.append(np.asarray(event["features"], float).copy())
        self.raw = self.raw[-6:]


def online_features(sequence, tracker, history, event, max_extra, mode="history"):
    """Features use only current registration and past estimates, never GT."""
    n = len(sequence.features)
    index = event["index"]
    raw = np.asarray(event["features"], float)
    base = np.r_[raw, min(20, n - index - 1) / 20]
    if mode == "base":
        return base
    if mode != "history":
        raise ValueError(mode)
    dp, dr = history.motion(event["pose"])
    window = np.array(history.raw[-5:] + [raw])
    fraction = window[:, 3]
    residual = window[:, 4]
    matches = sequence.matches(event["keyframe_before"], index)
    points = np.asarray(matches.points)
    pixels = np.asarray(matches.pixels)
    if len(points) >= 3:
        depth = points[:, 2]
        eig = np.maximum(np.linalg.eigvalsh(np.cov(points.T)), 0)
        geometry = [float(np.mean(depth)) / 4,
                    float(np.std(depth) / max(np.mean(depth), 1e-6)),
                    float(eig[0] / max(eig.sum(), 1e-12)),
                    float(np.sqrt(np.var(pixels[:, 0]) + np.var(pixels[:, 1])) / 400)]
    else:
        geometry = [0., 0., 0., 0.]
    extra = [(n-index-1)/max(n-1, 1), tracker.state.extra_requests/max(max_extra, 1),
             dp/0.1, dr/0.1, (history.distance+dp)/5, (history.rotation+dr)/3,
             fraction.mean(), fraction[-1]-fraction[0], residual.mean(),
             residual[-1]-residual[0], tracker.state.keyframe_count/max(index+1, 1)]
    return np.r_[base, extra, geometry]


def expand_features(x, degree):
    x = np.asarray(x, float)
    one = x.ndim == 1
    if one:
        x = x[None]
    parts = [np.ones((len(x), 1)), x]
    if degree == 2:
        i, j = np.triu_indices(x.shape[1])
        parts.append(x[:, i]*x[:, j])
    elif degree != 1:
        raise ValueError("degree must be 1 or 2")
    out = np.column_stack(parts)
    return out[0] if one else out


@dataclass
class RidgeValue:
    mean: np.ndarray
    scale: np.ndarray
    coefficient: np.ndarray
    degree: int = 1

    @classmethod
    def fit(cls, x, y, penalty=10.0, degree=1):
        x, y = np.asarray(x, float), np.asarray(y, float)
        if len(x) < 2:
            raise ValueError("at least two training checkpoints required")
        mean, scale = x.mean(0), x.std(0)
        scale = np.where(scale > 1e-6, scale, 1.)
        design = expand_features((x-mean)/scale, degree)
        regularizer = penalty*np.eye(design.shape[1])
        regularizer[0, 0] = 1e-8
        coefficient = np.linalg.solve(design.T@design+regularizer, design.T@y)
        return cls(mean, scale, coefficient, degree)

    def predict(self, x):
        return expand_features((np.asarray(x)-self.mean)/self.scale, self.degree)@self.coefficient


@dataclass
class Controller:
    name: str
    kind: str = "native"
    model: RidgeValue | None = None
    mode: str = "base"
    margin: float = 0.
    fallback: str = "native"

    @staticmethod
    def fixed(kind, x):
        if kind == "native": return False
        if kind == "aggressive": return True
        if kind == "age4": return bool(x[0] >= .5)
        if kind == "age6": return bool(x[0] >= .75)
        if kind == "risk": return bool(x[2] < .12 or x[3] < .65 or x[4] > .36)
        raise ValueError(kind)

    def decide(self, x):
        if self.kind != "learned":
            return self.fixed(self.kind, x), {"prediction": None, "fallback": False}
        pred = float(self.model.predict(x))
        if pred > self.margin:
            return True, {"prediction": pred, "fallback": False}
        if pred < -self.margin:
            return False, {"prediction": pred, "fallback": False}
        return self.fixed(self.fallback, x), {"prediction": pred, "fallback": True}


@dataclass
class Checkpoint:
    state: TrackerState
    history_before: History
    event: dict
    base_x: np.ndarray
    history_x: np.ndarray


def insert_at_event(tracker, event):
    if not tracker.insert_current():
        raise RuntimeError("eligible keyframe was not accepted")
    event["extra_keyframe"] = True
    tracker.state.history[-1]["extra_keyframe"] = True


def advance(sequence, tracker, history, index, controller, max_extra, capture=False):
    event = tracker.step(index, forced=False)
    event["budget_eligible"] = bool(event["legal"] and tracker.state.extra_requests < max_extra)
    started = time.perf_counter()
    x = online_features(sequence, tracker, history, event, max_extra, controller.mode)
    checkpoint = None
    if capture and event["budget_eligible"]:
        bx = x if controller.mode == "base" else online_features(sequence, tracker, history, event, max_extra, "base")
        hx = x if controller.mode == "history" else online_features(sequence, tracker, history, event, max_extra, "history")
        checkpoint = Checkpoint(tracker.state.clone(), history.clone(), deepcopy(event), bx.copy(), hx.copy())
    action, info = controller.decide(x) if event["budget_eligible"] else (False, {"prediction":None,"fallback":False})
    event["policy_seconds"] = time.perf_counter()-started
    event.update(info)
    if action:
        insert_at_event(tracker, event)
    history.update(event)
    return event, checkpoint


def run(sequence, initial_index, controller, *, max_extra, capture_stride=0):
    tracker = KeyframeTracker(sequence, TrackerState(index=initial_index, keyframe=initial_index))
    history = History()
    events, checkpoints = [], []
    eligible = 0
    for index in range(initial_index+1, len(sequence.features)):
        event, checkpoint = advance(sequence, tracker, history, index, controller, max_extra,
                                    capture=capture_stride > 0)
        if checkpoint is not None:
            if eligible % capture_stride == 0 and index < len(sequence.features)-1:
                checkpoints.append(checkpoint)
            eligible += 1
        events.append(event)
    return tracker, events, checkpoints


def branch(sequence, checkpoint, first_action, continuation, max_extra):
    tracker = KeyframeTracker(sequence, checkpoint.state)
    history = checkpoint.history_before.clone()
    event = deepcopy(checkpoint.event)
    if first_action:
        if tracker.state.extra_requests >= max_extra:
            raise ValueError("forced intervention exceeds shared budget")
        insert_at_event(tracker, event)
    history.update(event)
    events = []
    for index in range(checkpoint.state.index+1, len(sequence.features)):
        e, _ = advance(sequence, tracker, history, index, continuation, max_extra)
        events.append(e)
    return tracker, events


def score(sequence, events, references, *, pos_threshold=.05, rot_threshold=np.deg2rad(5)):
    from .rgbd_backend import pose_error
    rows=[]
    for event in events:
        index=event["index"]
        dt=float(sequence.features[index].timestamp-sequence.features[index-1].timestamp)
        ref=references[index]
        known=ref is not None
        if known:
            e=pose_error(event["pose"],ref)
            p=float(np.linalg.norm(e[:3]));r=float(np.linalg.norm(e[3:]))
        else: p=r=float("nan")
        qualified=bool(event["valid"] and known and p <= pos_threshold and r <= rot_threshold)
        rows.append({"index":index,"duration":dt,"qualified":qualified,"valid":bool(event["valid"]),
            "known":known,"position_error":p,"rotation_error":r,
            "extra":bool(event["extra_keyframe"]),"native":bool(event["native_keyframe"]),
            "legal":bool(event["legal"]),"budget_eligible":bool(event.get("budget_eligible",False)),
            "fallback":bool(event.get("fallback",False)),"prediction":event.get("prediction"),
            "policy_seconds":float(event.get("policy_seconds",0.)),
            "registration_seconds":float(event["registration_seconds"])})
    valid=[r for r in rows if r["valid"] and r["known"]]
    errors=np.array([r["position_error"] for r in valid])
    summary={"qualified_seconds":float(sum(r["duration"]*r["qualified"] for r in rows)),
             "duration_seconds":float(sum(r["duration"] for r in rows)),
             "unknown_reference_seconds":float(sum(r["duration"] for r in rows if not r["known"])),
             "valid_frames":len(valid),"failure_frames":sum(not r["valid"] for r in rows),
             "position_rmse_m":float(np.sqrt(np.mean(errors**2))) if len(errors) else None,
             "position_p95_m":float(np.quantile(errors,.95)) if len(errors) else None,
             "rotation_rmse_deg":float(np.rad2deg(np.sqrt(np.mean([r["rotation_error"]**2 for r in valid])))) if valid else None,
             "extra_keyframes":sum(r["extra"] for r in rows),
             "native_keyframes":sum(r["native"] for r in rows),
             "total_keyframes":1+sum(r["extra"] or r["native"] for r in rows),
             "eligible_decisions":sum(r["budget_eligible"] for r in rows),
             "fallback_decisions":sum(r["fallback"] for r in rows),
             "policy_feature_seconds":float(sum(r["policy_seconds"] for r in rows)),
             "registration_recorded_seconds":float(sum(r["registration_seconds"] for r in rows))}
    return summary, rows


def paired_data(sequences, continuation, *, stride=6, budget_fraction=.2, horizons=(20,60,-1)):
    """All horizons are read from the same full paired continuation trajectories."""
    xs={"base":[],"history":[]};ys={h:[] for h in horizons};rows=[]
    for sequence,initial,references in sequences:
        budget=int(np.floor(budget_fraction*(len(sequence.features)-initial-1)))
        _,_,cps=run(sequence,initial,continuation,max_extra=budget,capture_stride=stride)
        for cp in cps:
            _,zero=branch(sequence,cp,0,continuation,budget)
            _,one=branch(sequence,cp,1,continuation,budget)
            _,r0=score(sequence,zero,references);_,r1=score(sequence,one,references)
            assert [r["index"] for r in r0]==[r["index"] for r in r1]
            for mode in xs:xs[mode].append(getattr(cp,mode+"_x"))
            for h in horizons:
                upto=len(r0) if h<0 else min(h,len(r0))
                a,b=r0[:upto],r1[:upto]
                u0=sum(r["qualified"]*r["duration"] for r in a)
                u1=sum(r["qualified"]*r["duration"] for r in b)
                ys[h].append(u1-u0)
                rows.append({"route":sequence.name,"checkpoint":cp.state.index,
                    "endpoint":a[-1]["index"] if a else cp.state.index,"horizon":h,
                    "continuation":continuation.name,"budget":budget,
                    "qualified0":u0,"qualified1":u1,"delta":u1-u0,
                    "future_extra0":sum(r["extra"] for r in a),
                    "future_extra1":1+sum(r["extra"] for r in b),
                    "both_zero":abs(u0)<1e-12 and abs(u1)<1e-12})
    return {"x":{k:np.asarray(v) for k,v in xs.items()},
            "y":{k:np.asarray(v) for k,v in ys.items()},"rows":rows}


def paired_bootstrap(delta, seed=901, draws=4000):
    x=np.asarray(delta,float)
    if len(x)<2:return [None,None]
    rng=np.random.default_rng(seed)
    return np.quantile(x[rng.integers(0,len(x),(draws,len(x)))].mean(1),[.025,.975]).tolist()


def bounded_route_lower(delta_fraction, candidate_count, alpha=.05):
    """Hoeffding+union bound for independent routes, fixed candidates, D in [-1,1]."""
    x=np.asarray(delta_fraction,float)
    if not len(x) or np.any(abs(x)>1+1e-9):raise ValueError("bounded route gain required")
    return float(x.mean()-np.sqrt(2*np.log(candidate_count/alpha)/len(x)))


class PreventiveSequence:
    """Synthetic observation-level fixture, not images or a calibrated SLAM model.

    Relative registration error increases with keyframe age but each new anchor
    copies its estimated pose and introduces its own correlated registration
    noise.  Therefore extra keyframes prevent future local error; they never
    multiply down or reset existing global drift.
    """
    def __init__(self,seed,name,n=200,shift=False):
        rng=np.random.default_rng(seed)
        self.name=name; self.seed=int(seed);self.features=[SimpleNamespace(timestamp=i*.1) for i in range(n)]
        self.texture=np.clip(.78+.12*np.sin(np.arange(n)/19+rng.uniform(0,6))+rng.normal(0,.025,n),.2,.98)
        self.motion=np.clip(.45+.2*np.sin(np.arange(n)/13+rng.uniform(0,6)),.1,.95)
        for _ in range(3):
            lo=int(rng.integers(10,n-25)); self.texture[lo:lo+20]*=rng.uniform(.35,.7)
        if shift:self.texture*=.8;self.motion=np.minimum(1,self.motion*1.2)
        self.bias=rng.normal(0,.0009,(n,3))+rng.normal(0,.00020,(1,3))
        self.anchor_noise=rng.normal(0,.0025,(n,3))
        self.curvature=rng.normal(0,1,(n,3))
        self.curvature=np.cumsum(self.curvature,0)
        self.curvature/=np.maximum(np.linalg.norm(self.curvature,axis=1,keepdims=True),1e-9)
        self.references=[]
        for i in range(n):
            t=np.eye(4);t[:3,3]=[.007*i,.15*np.sin(i/24),.07*np.sin(i/38)]
            t[:3,:3]=Rotation.from_euler("xyz",[.025*np.sin(i/31),.04*np.sin(i/27),.002*i]).as_matrix()
            self.references.append(t)
        self.points=np.c_[rng.uniform(-1.2,1.2,100),rng.uniform(-.9,.9,100),rng.uniform(1.7,4.2,100)]
        self.match_cache={};self.pose_cache={}

    def matches(self,reference,current):
        key=(reference,current)
        if key not in self.match_cache:
            t=invert_pose(self.references[reference])@self.references[current]
            pixels=project(self.points,t)
            self.match_cache[key]=Matches(self.points,pixels,np.zeros(len(pixels)),pixels.copy())
        return self.match_cache[key]

    def registration(self,reference,current):
        key=(reference,current)
        if key not in self.pose_cache:
            age=current-reference
            relative=invert_pose(self.references[reference])@self.references[current]
            texture=self.texture[current];motion=self.motion[current]
            relative[:3,3]+=self.bias[reference+1:current+1].sum(0)+self.anchor_noise[reference]
            relative[:3,3]+=.00019*age**2*(.5+motion)*(1.4-texture)*self.curvature[current]
            error_rot=np.array([0.,.000025*age**2*(1-texture),.00004*age**2*motion])
            relative[:3,:3]=relative[:3,:3]@Rotation.from_rotvec(error_rot).as_matrix()
            matches=int(100+350*texture)
            fraction=float(np.clip(.55+.4*texture-.012*age,0,1))
            inliers=int(matches*fraction)
            details={"matches":matches,"valid":True,"inliers":inliers,"inlier_fraction":fraction,
                "reprojection_rmse_px":float(.65+.13*age*(1-texture)+.25*motion),"seconds":0.}
            self.pose_cache[key]=(relative,np.ones(100,bool),details)
        return self.pose_cache[key]
