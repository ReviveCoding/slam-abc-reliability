"""One additional keyframe over a fixed risk baseline, with causal wait targets.

The baseline's own extra insertions and the single learned insertion share one
budget. After the learned insertion, the same baseline continues on its changed
state. This module never reads reference poses when deciding an action.

The backend has deterministic per-pair registrations. It has no mutable sampler
state to fork: the fixed image features / synthetic exogenous stream, pair IDs,
and unchanged backend determine the registration. Cached timings are diagnostics,
not a model of deployment latency or asynchronous map processing.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from copy import deepcopy
import hashlib
import json
import time
import numpy as np
from scipy.optimize import minimize

from .b_v2 import Controller, History, HISTORY_NAMES, online_features, RidgeValue
from .rgbd_backend import KeyframeTracker, TrackerState, pose_error


FEATURE_NAMES = HISTORY_NAMES + ["current_failure_seconds_over_2", "max_failure_seconds_over_2"]
TARGET_NAMES = ["qualified_seconds", "quality_seconds", "failure_seconds",
                "longest_failure_seconds", "registration_recorded_seconds"]


@dataclass
class FailureState:
    current: float = 0.0
    longest: float = 0.0

    def update(self, valid: bool, duration: float):
        if duration < 0 or not np.isfinite(duration):
            raise ValueError("finite nonnegative duration required")
        previous = self.longest
        self.current = 0.0 if valid else self.current + duration
        self.longest = max(self.longest, self.current)
        return self.longest - previous

    def clone(self):
        return FailureState(self.current, self.longest)


@dataclass
class RobustValue:
    """Affine ridge/Huber regression with one shared feature normalization.

    Huber thresholds use outcome units, not per-head response standardization.
    This matters when comparing a direct difference with two separately fit
    values. Ridge with identical features/penalty is exactly linear in targets,
    so its direct and separate-value formulations are an equivalence control.
    """
    mean: np.ndarray
    scale: np.ndarray
    coefficient: np.ndarray
    loss: str
    penalty: float
    delta: float
    optimizer: list = field(default_factory=list)

    @classmethod
    def fit(cls, x, y, *, penalty=10.0, loss="huber", delta=.1):
        x, y = np.asarray(x, float), np.asarray(y, float)
        if x.ndim != 2 or len(x) < 2 or not np.isfinite(x).all():
            raise ValueError("at least two finite feature rows required")
        if y.ndim == 1:
            y = y[:, None]
        if len(y) != len(x) or not np.isfinite(y).all():
            raise ValueError("finite aligned targets required")
        if penalty <= 0 or delta <= 0 or loss not in ("ridge", "huber"):
            raise ValueError("positive penalty and Huber delta required")
        mean, scale = x.mean(0), x.std(0)
        scale = np.where(scale > 1e-6, scale, 1.)
        design = np.column_stack((np.ones(len(x)), (x-mean)/scale))
        regularizer = np.eye(design.shape[1])*penalty
        regularizer[0, 0] = 1e-8
        initial = np.linalg.solve(design.T@design + regularizer, design.T@y)
        if loss == "ridge":
            return cls(mean, scale, initial, loss, penalty, delta,
                       [{"success": True, "solver": "linear_solve"} for _ in range(y.shape[1])])
        coefficients, infos = [], []
        for j in range(y.shape[1]):
            def objective(b):
                residual = design@b-y[:, j]
                absolute = np.abs(residual)
                value = np.where(absolute <= delta, .5*residual**2,
                                 delta*(absolute-.5*delta)).sum() + .5*b@regularizer@b
                gradient = design.T@np.clip(residual, -delta, delta) + regularizer@b
                return float(value), gradient
            result = minimize(objective, initial[:, j], jac=True, method="L-BFGS-B",
                              options={"maxiter": 600, "ftol": 1e-13, "gtol": 1e-8,
                                       "maxls": 40})
            if not np.isfinite(result.x).all():
                raise RuntimeError("nonfinite Huber regression")
            coefficients.append(result.x)
            infos.append({"success": bool(result.success), "iterations": int(result.nit),
                          "objective": float(result.fun), "message": str(result.message),
                          "gradient_inf": float(np.max(np.abs(result.jac)))})
        return cls(mean, scale, np.column_stack(coefficients), loss, penalty, delta, infos)

    def predict(self, x):
        x = np.asarray(x, float)
        if x.ndim == 1:
            return np.r_[1., (x-self.mean)/self.scale]@self.coefficient
        return np.column_stack((np.ones(len(x)), (x-self.mean)/self.scale))@self.coefficient

    def supported(self, x, limit=5.):
        return bool(np.max(np.abs((np.asarray(x)-self.mean)/self.scale)) <= limit)

    def serializable(self):
        return {"mean": self.mean.tolist(), "scale": self.scale.tolist(),
                "coefficient": self.coefficient.tolist(), "loss": self.loss,
                "penalty": self.penalty, "delta": self.delta, "optimizer": self.optimizer}

    @classmethod
    def from_dict(cls, value):
        return cls(np.array(value["mean"]), np.array(value["scale"]),
                   np.array(value["coefficient"]), value["loss"], value["penalty"],
                   value["delta"], value.get("optimizer", []))


@dataclass
class StopPolicy:
    name: str
    kind: str = "baseline"
    now: RobustValue | None = None
    wait: RobustValue | None = None
    difference: RobustValue | None = None
    margin: float = 0.
    failure_tolerance: float = 0.
    longest_tolerance: float = 0.
    support_limit: float = 5.
    teacher_age: int = 4

    def decide(self, x, raw):
        info = {"prediction_now": None, "prediction_wait": None, "prediction_difference": None,
                "prediction_failure": None, "prediction_longest": None,
                "support_rejected": False, "risk_rejected": False,
                "baseline_gain_rejected": False, "wait_gain_rejected": False}
        if self.kind == "baseline":
            return False, info
        if self.kind == "teacher":
            return bool(raw[0]*8 >= self.teacher_age), info
        if self.kind not in ("first_positive", "two_value", "direct"):
            raise ValueError(self.kind)
        prediction = np.asarray(self.now.predict(x))
        now = float(prediction[0])
        failure, longest = float(prediction[2]), float(prediction[3])
        info.update(prediction_now=now, prediction_failure=failure, prediction_longest=longest)
        if self.kind == "two_value":
            wait = float(np.asarray(self.wait.predict(x))[0])
            difference = now-wait
            info.update(prediction_wait=wait, prediction_difference=difference)
        elif self.kind == "direct":
            difference = float(np.asarray(self.difference.predict(x))[0])
            info.update(prediction_wait=now-difference, prediction_difference=difference)
        else:
            difference = np.inf
        info["support_rejected"] = not self.now.supported(x, self.support_limit)
        info["risk_rejected"] = (failure > self.failure_tolerance+1e-9 or
                                 longest > self.longest_tolerance+1e-9)
        info["baseline_gain_rejected"] = now <= self.margin
        info["wait_gain_rejected"] = difference <= self.margin
        action = not any(info[k] for k in ("support_rejected", "risk_rejected",
                                          "baseline_gain_rejected", "wait_gain_rejected"))
        return bool(action), info

    def serializable(self):
        return {"name": self.name, "kind": self.kind, "margin": self.margin,
                "failure_tolerance": self.failure_tolerance, "longest_tolerance": self.longest_tolerance,
                "support_limit": self.support_limit, "teacher_age": self.teacher_age,
                "now": None if self.now is None else self.now.serializable(),
                "wait": None if self.wait is None else self.wait.serializable(),
                "difference": None if self.difference is None else self.difference.serializable()}

    @classmethod
    def from_dict(cls, d):
        fields = dict(d)
        for key in ("now", "wait", "difference"):
            if fields.get(key) is not None:
                fields[key] = RobustValue.from_dict(fields[key])
        return cls(**fields)


@dataclass
class StopCheckpoint:
    state: TrackerState
    history_after: History
    failure_after: FailureState
    event: dict
    feature: np.ndarray
    initial_index: int
    max_extra: int
    baseline_kind: str
    state_digest: str


def state_digest(tracker, history, failure):
    state = tracker.state
    payload = {"index": state.index, "keyframe": state.keyframe,
               "pose": state.pose.tolist(), "keyframe_pose": state.keyframe_pose.tolist(),
               "valid": bool(state.valid), "extra_requests": state.extra_requests,
               "keyframe_count": state.keyframe_count,
               "past_validity": [bool(x["valid"]) for x in state.history[-3:]],
               "distance": history.distance, "rotation": history.rotation,
               "last_pose": history.last_pose.tolist(), "history_count": history.count,
               "history_raw": [x.tolist() for x in history.raw],
               "failure_current": failure.current, "failure_longest": failure.longest}
    return hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()


def mark_insert(tracker, event, *, learned=False):
    if not event["legal"] or not tracker.insert_current():
        raise RuntimeError("requested an illegal keyframe")
    event["extra_keyframe"] = True
    event["learned_keyframe"] = bool(learned)
    event["baseline_extra_keyframe"] = not learned
    tracker.state.history[-1]["extra_keyframe"] = True


def step(sequence, tracker, history, failure, index, *, initial_index, max_extra,
         policy, used=False, grid=3, baseline_kind="risk", capture=False):
    registration_start = time.perf_counter()
    event = tracker.step(index, forced=False)
    event["registration_wall_seconds"] = time.perf_counter()-registration_start
    started = time.perf_counter()
    event["learned_keyframe"] = False
    event["baseline_extra_keyframe"] = False
    budget_before = tracker.state.extra_requests
    raw = np.asarray(event["features"])
    eligible_budget = bool(event["legal"] and budget_before < max_extra)
    base_action = eligible_budget and Controller.fixed(baseline_kind, raw)
    grid_eligible = ((index-initial_index) % grid == 0 and index < len(sequence.features)-1)
    eligible = bool(eligible_budget and not base_action and grid_eligible and not used)
    dt = float(sequence.features[index].timestamp-sequence.features[index-1].timestamp)
    max_increment = failure.update(event["valid"], dt)
    feature = None
    if capture or policy.kind in ("first_positive", "two_value", "direct"):
        # Compute every frame for a deployed learned policy, including after the
        # one intervention. This records its actual inference/feature overhead.
        feature = np.r_[online_features(sequence, tracker, history, event, max_extra, "history"),
                        failure.current/2, failure.longest/2]
    if base_action:
        mark_insert(tracker, event)
    info = {"prediction_now": None, "prediction_wait": None, "prediction_difference": None,
            "prediction_failure": None, "prediction_longest": None,
            "support_rejected": False, "risk_rejected": False,
            "baseline_gain_rejected": False, "wait_gain_rejected": False}
    if policy.kind in ("first_positive", "two_value", "direct"):
        proposed, info = policy.decide(feature, raw)
    elif eligible:
        proposed, info = policy.decide(feature, raw)
    else:
        proposed = False
    if eligible and proposed:
        mark_insert(tracker, event, learned=True)
        used = True
    history.update(event)
    event.update(info)
    event.update(decision_eligible=eligible, baseline_would_insert=bool(base_action),
                 budget_before=budget_before, budget_after=tracker.state.extra_requests,
                 budget_limit=max_extra, learned_used=bool(used),
                 current_failure_seconds=failure.current, max_failure_seconds=failure.longest,
                 max_failure_increment=max_increment)
    event["policy_feature_seconds"] = time.perf_counter()-started
    cp = None
    if capture and eligible:
        cp = StopCheckpoint(tracker.state.clone(), history.clone(), failure.clone(),
                            deepcopy(event), feature.copy(), initial_index, max_extra,
                            baseline_kind, state_digest(tracker, history, failure))
    return event, used, cp


def run(sequence, initial_index, policy, *, max_extra, grid=3, baseline_kind="risk", capture=False):
    if grid < 1 or max_extra < 0:
        raise ValueError("positive decision grid and nonnegative budget required")
    tracker = KeyframeTracker(sequence, TrackerState(index=initial_index, keyframe=initial_index))
    history, failure = History(), FailureState()
    events, checkpoints, used = [], [], False
    for index in range(initial_index+1, len(sequence.features)):
        event, used, cp = step(sequence, tracker, history, failure, index,
                              initial_index=initial_index, max_extra=max_extra, policy=policy,
                              used=used, grid=grid, baseline_kind=baseline_kind, capture=capture)
        events.append(event)
        if cp is not None:
            checkpoints.append(cp)
    if sum(x["learned_keyframe"] for x in events) > 1 or tracker.state.extra_requests > max_extra:
        raise AssertionError("intervention/budget contract violated")
    return tracker, events, checkpoints


def branch(sequence, checkpoint, first_action, *, grid=3):
    cp = checkpoint
    tracker = KeyframeTracker(sequence, cp.state)
    history, failure = cp.history_after.clone(), cp.failure_after.clone()
    if state_digest(tracker, history, failure) != cp.state_digest:
        raise AssertionError("counterfactual state mismatch")
    if first_action:
        event = deepcopy(cp.event)
        if tracker.state.extra_requests >= cp.max_extra:
            raise ValueError("counterfactual action exceeds budget")
        mark_insert(tracker, event, learned=True)
    policy = StopPolicy("risk")
    events = []
    for index in range(cp.state.index+1, len(sequence.features)):
        event, _, _ = step(sequence, tracker, history, failure, index,
                           initial_index=cp.initial_index, max_extra=cp.max_extra,
                           policy=policy, used=bool(first_action), grid=grid,
                           baseline_kind=cp.baseline_kind)
        events.append(event)
    if tracker.state.extra_requests > cp.max_extra:
        raise AssertionError("continuation overspent budget")
    return tracker, events


def score(sequence, events, references, *, initial_failure=None, pos_threshold=.05,
          rot_threshold=np.deg2rad(5)):
    failure = FailureState() if initial_failure is None else initial_failure.clone()
    rows = []
    for event in events:
        index = int(event["index"])
        dt = float(sequence.features[index].timestamp-sequence.features[index-1].timestamp)
        reference = references[index]
        known = reference is not None
        if known:
            error = pose_error(event["pose"], reference)
            ep = float(np.linalg.norm(error[:3]))
            er = float(np.linalg.norm(error[3:]))
        else:
            ep, er = np.nan, np.nan
        valid = bool(event["valid"])
        qualified = bool(valid and known and ep <= pos_threshold and er <= rot_threshold)
        quality = 1/(1+max(ep/pos_threshold, er/rot_threshold)**2) if valid and known else 0.
        increment = failure.update(valid, dt)
        row = {"index": index, "duration": dt, "valid": valid, "reference_known": known,
               "qualified": qualified, "quality": quality, "position_error_m": ep,
               "rotation_error_rad": er, "native_keyframe": bool(event["native_keyframe"]),
               "extra_keyframe": bool(event["extra_keyframe"]),
               "learned_keyframe": bool(event.get("learned_keyframe", False)),
               "baseline_extra_keyframe": bool(event.get("baseline_extra_keyframe", False)),
               "decision_eligible": bool(event.get("decision_eligible", False)),
               "max_failure_increment": increment, "failure_run_seconds": failure.current,
               "max_failure_seconds": failure.longest,
               "registration_recorded_seconds": float(event["registration_seconds"]),
               "registration_wall_seconds": float(event.get("registration_wall_seconds", 0)),
               "policy_feature_seconds": float(event.get("policy_feature_seconds", 0)),
               "budget_before": int(event.get("budget_before", 0)),
               "budget_after": int(event.get("budget_after", 0)),
               "budget_limit": int(event.get("budget_limit", 0)),
               "keyframe_before": int(event["keyframe_before"])}
        for key in ("prediction_now", "prediction_wait", "prediction_difference",
                    "prediction_failure", "prediction_longest", "support_rejected",
                    "risk_rejected", "baseline_gain_rejected", "wait_gain_rejected"):
            row[key] = event.get(key)
        rows.append(row)
    observed = [r for r in rows if r["valid"] and r["reference_known"]]
    summary = {"qualified_seconds": sum(r["duration"]*r["qualified"] for r in rows),
               "quality_seconds": sum(r["duration"]*r["quality"] for r in rows),
               "failure_seconds": sum(r["duration"] for r in rows if not r["valid"]),
               "longest_failure_seconds": failure.longest,
               "registration_recorded_seconds": sum(r["registration_recorded_seconds"] for r in rows),
               "registration_wall_seconds": sum(r["registration_wall_seconds"] for r in rows),
               "policy_feature_seconds": sum(r["policy_feature_seconds"] for r in rows),
               "duration_seconds": sum(r["duration"] for r in rows),
               "unknown_reference_seconds": sum(r["duration"] for r in rows if not r["reference_known"]),
               "failure_frames": sum(not r["valid"] for r in rows),
               "known_valid_frames": len(observed), "evaluation_frames": len(rows),
               "native_keyframes": sum(r["native_keyframe"] for r in rows),
               "extra_keyframes": sum(r["extra_keyframe"] for r in rows),
               "learned_keyframes": sum(r["learned_keyframe"] for r in rows),
               "baseline_extra_keyframes": sum(r["baseline_extra_keyframe"] for r in rows),
               "total_keyframes": 1+sum(r["native_keyframe"] or r["extra_keyframe"] for r in rows),
               "eligible_decisions": sum(r["decision_eligible"] for r in rows),
               "intervention_frame": next((r["index"] for r in rows if r["learned_keyframe"]), None),
               "position_rmse_m": float(np.sqrt(np.mean([r["position_error_m"]**2 for r in observed]))) if observed else None,
               "position_p95_m": float(np.quantile([r["position_error_m"] for r in observed], .95)) if observed else None,
               "rotation_rmse_deg": float(np.rad2deg(np.sqrt(np.mean([r["rotation_error_rad"]**2 for r in observed])))) if observed else None,
               "max_failure_increment_sum": sum(r["max_failure_increment"] for r in rows)}
    return summary, rows


def vector(summary):
    return np.array([summary[key] for key in TARGET_NAMES], float)


def causal_wait_indices(indices, teacher_eligible):
    """First eligible teacher decision strictly after each current checkpoint."""
    indices = np.asarray(indices, int)
    teacher_eligible = np.asarray(teacher_eligible, bool)
    if len(indices) != len(teacher_eligible) or np.any(np.diff(indices) <= 0):
        raise ValueError("strictly increasing checkpoints required")
    result = np.full(len(indices), -1, int)
    nxt = -1
    for i in range(len(indices)-1, -1, -1):
        result[i] = nxt
        if teacher_eligible[i]:
            nxt = i
    return result


def paired_table(sequence, initial_index, references, *, budget_fraction=.2, grid=3,
                 teacher_age=4):
    budget = int(np.floor(budget_fraction*(len(sequence.features)-initial_index-1)))
    _, baseline, checkpoints = run(sequence, initial_index, StopPolicy("risk"),
                                  max_extra=budget, grid=grid, capture=True)
    rows, features, outcomes, baseline_outcomes, checks = [], [], [], [], []
    lookup = {e["index"]: e for e in baseline}
    for cp in checkpoints:
        immutable_digest = cp.state_digest
        zero_tracker, zero = branch(sequence, cp, False, grid=grid)
        one_tracker, one = branch(sequence, cp, True, grid=grid)
        if [x["index"] for x in zero] != [x["index"] for x in one]:
            raise AssertionError("counterfactual endpoints differ")
        zero_exact = all(np.array_equal(e["pose"], lookup[e["index"]]["pose"]) and
                         (e["valid"], e["extra_keyframe"], e["native_keyframe"]) ==
                         (lookup[e["index"]]["valid"], lookup[e["index"]]["extra_keyframe"],
                          lookup[e["index"]]["native_keyframe"]) for e in zero)
        if not zero_exact or immutable_digest != cp.state_digest:
            raise AssertionError("baseline continuation or checkpoint mutated")
        s0, _ = score(sequence, zero, references, initial_failure=cp.failure_after)
        s1, _ = score(sequence, one, references, initial_failure=cp.failure_after)
        delta = vector(s1)-vector(s0)
        row = {"route": sequence.name, "checkpoint": cp.state.index,
               "endpoint": len(sequence.features)-1, "baseline": "risk",
               "budget": budget, "budget_used_at_checkpoint": cp.state.extra_requests,
               "budget_after_immediate_action": cp.state.extra_requests+1,
               "future_total_extra_zero": zero_tracker.state.extra_requests,
               "future_total_extra_one": one_tracker.state.extra_requests,
               "state_sha256": cp.state_digest,
               "prefix_failure_current": cp.failure_after.current,
               "prefix_failure_longest": cp.failure_after.longest,
               "teacher_eligible": bool(cp.event["features"][0]*8 >= teacher_age),
               "baseline_replayed_exactly": zero_exact}
        for j, key in enumerate(TARGET_NAMES):
            row["zero_"+key] = float(vector(s0)[j])
            row["one_"+key] = float(vector(s1)[j])
            row["delta_"+key] = float(delta[j])
        rows.append(row)
        features.append(cp.feature)
        outcomes.append(delta)
        baseline_outcomes.append(vector(s0))
        checks.append(zero_exact)
    x = np.asarray(features, float).reshape(-1, len(FEATURE_NAMES))
    now = np.asarray(outcomes, float).reshape(-1, len(TARGET_NAMES))
    waits = causal_wait_indices([r["checkpoint"] for r in rows], [r["teacher_eligible"] for r in rows])
    wait = np.zeros_like(now)
    for i, w in enumerate(waits):
        if w >= 0:
            wait[i] = now[w]
        rows[i]["wait_checkpoint"] = None if w < 0 else rows[w]["checkpoint"]
        for j, key in enumerate(TARGET_NAMES):
            rows[i]["wait_"+key] = float(wait[i, j])
            rows[i]["direct_"+key] = float(now[i, j]-wait[i, j])
    return {"x": x, "now": now, "wait": wait, "direct": now-wait,
            "rows": rows, "baseline_events": baseline,
            "checks": {"checkpoints": len(rows), "zero_branch_exact": sum(checks),
                       "baseline_kind": "risk", "grid": grid, "teacher_age": teacher_age,
                       "no_mutable_sampler_state": True}}


def merge_tables(tables):
    return {key: np.concatenate([t[key] for t in tables], axis=0)
            for key in ("x", "now", "wait", "direct")}


def fit_heads(table, penalty, *, loss="huber", delta=None):
    if delta is None:
        y = table["now"][:, 0]
        delta = max(.05, 1.4826*float(np.median(np.abs(y-np.median(y)))))
    args = {"penalty": penalty, "loss": loss, "delta": delta}
    now = RobustValue.fit(table["x"], table["now"], **args)
    wait = RobustValue.fit(table["x"], table["wait"][:, 0], **args)
    direct = RobustValue.fit(table["x"], table["direct"][:, 0], **args)
    return now, wait, direct


def make_policies(now, wait, direct, *, margin=.0, prefix="huber", teacher_age=4):
    return [StopPolicy(prefix+"_first_positive", "first_positive", now=now, margin=margin),
            StopPolicy(prefix+"_two_value", "two_value", now=now, wait=wait, margin=margin),
            StopPolicy(prefix+"_direct", "direct", now=now, difference=direct, margin=margin)]
