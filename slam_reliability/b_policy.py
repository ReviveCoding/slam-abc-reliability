"""B pilot: finite-horizon intervention policies and reference-aware utility.

The simulator in this module is a CONTROLLED SYNTHETIC SOFTWARE-SYSTEM
SURROGATE.  It is not an implementation or performance model of ORB-SLAM3.
Its purpose is to make request timing, delayed effects, refusal, repeat
interactions, reference error, and policy-dependent counterfactuals executable.
The utility functions are independently usable with actual tracker logs.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
from copy import deepcopy
from typing import Callable, Protocol
import math
import numpy as np
from numpy.typing import ArrayLike, NDArray


def usable_time_bounds(
    reference_position_errors: ArrayLike,
    position_threshold: float,
    reference_position_bounds: ArrayLike | float,
    *,
    valid: ArrayLike | None = None,
    on_time: ArrayLike | None = None,
    dt: ArrayLike | float = 1.0,
    reference_rotation_errors: ArrayLike | None = None,
    rotation_threshold: float | None = None,
    reference_rotation_bounds: ArrayLike | float | None = None,
) -> dict[str, float | NDArray[np.bool_]]:
    """Triangle-inequality bounds, conditional on the supplied pointwise bounds.

    NaN reference errors are unknown, not tracking failure. They contribute
    zero to the lower bound and their full duration to the upper bound when
    valid/on-time are true. ``point_seconds`` excludes their unknown duration;
    callers must also report ``unknown_reference_seconds``. RMS bounds cannot
    be substituted for these pointwise bounds without weakening the claim.
    """
    e = np.asarray(reference_position_errors, dtype=float).reshape(-1)
    eta = np.broadcast_to(np.asarray(reference_position_bounds, float), e.shape)
    durations = np.broadcast_to(np.asarray(dt, float), e.shape)
    if position_threshold < 0 or np.any(eta < 0) or np.any(durations < 0):
        raise ValueError("threshold, bounds, and durations must be nonnegative")
    if not np.all(np.isfinite(eta)) or not np.all(np.isfinite(durations)):
        raise ValueError("finite pointwise bounds and durations are required")
    allowed = np.ones(e.shape, dtype=bool)
    if valid is not None:
        allowed &= np.broadcast_to(np.asarray(valid, bool), e.shape)
    if on_time is not None:
        allowed &= np.broadcast_to(np.asarray(on_time, bool), e.shape)
    observed = np.isfinite(e)
    if np.any(e[observed] < 0):
        raise ValueError("error magnitudes must be nonnegative")
    lower = allowed & observed & (e + eta <= position_threshold)
    upper = allowed & (~observed | (np.maximum(e - eta, 0) <= position_threshold))
    point = allowed & observed & (e <= position_threshold)
    if reference_rotation_errors is not None:
        if rotation_threshold is None or reference_rotation_bounds is None:
            raise ValueError("rotation threshold and pointwise bound are required")
        re = np.broadcast_to(np.asarray(reference_rotation_errors, float), e.shape)
        reta = np.broadcast_to(np.asarray(reference_rotation_bounds, float), e.shape)
        if rotation_threshold < 0 or np.any(reta < 0) or not np.all(np.isfinite(reta)):
            raise ValueError("invalid rotation threshold or bounds")
        robs = np.isfinite(re)
        if np.any(re[robs] < 0):
            raise ValueError("rotation errors must be nonnegative")
        lower &= robs & (re + reta <= rotation_threshold)
        upper &= ~robs | (np.maximum(re - reta, 0) <= rotation_threshold)
        point &= robs & (re <= rotation_threshold)
        observed &= robs
    return {
        "lower_seconds": float(durations @ lower),
        "upper_seconds": float(durations @ upper),
        "point_seconds": float(durations @ point),
        "unknown_reference_seconds": float(durations @ (allowed & ~observed)),
        "uncertain_seconds": float(durations @ (upper & ~lower)),
        "lower_mask": lower,
        "upper_mask": upper,
        "point_mask": point,
    }


def paired_gain_bounds(action: dict, baseline: dict) -> tuple[float, float]:
    return (float(action["lower_seconds"] - baseline["upper_seconds"]),
            float(action["upper_seconds"] - baseline["lower_seconds"]))


EXTRA_TRANSITIONS = {
    "idle": {"queued", "refused"},
    "queued": {"processing", "canceled"},
    "processing": {"reflected", "canceled"},
    "reflected": {"cooldown"},
    "refused": {"cooldown"},
    "canceled": {"cooldown"},
    "cooldown": {"idle"},
}


def masked_transition_probabilities(logits: ArrayLike, mask: ArrayLike) -> NDArray:
    """Normalize over physically permitted transitions, never over absent counts."""
    logits = np.asarray(logits, float)
    mask = np.asarray(mask, bool)
    if logits.shape != mask.shape or not np.all(np.any(mask, axis=-1)):
        raise ValueError("matching mask and at least one legal transition per row required")
    values = np.where(mask, logits, -np.inf)
    values -= np.max(values, axis=-1, keepdims=True)
    p = np.where(mask, np.exp(values), 0.0)
    return p / np.sum(p, axis=-1, keepdims=True)


@dataclass(frozen=True)
class Config:
    dt: float = 0.1
    horizon_steps: int = 120
    decision_steps: int = 2
    cooldown_steps: int = 6
    native_min_steps: int = 11
    max_extra_requests: int = 10
    max_queue_work: float = 11.5
    max_pending_steps: int = 24
    position_threshold: float = 0.15
    deadline_seconds: float = 0.10
    reference_bound: float = 0.025

    def __post_init__(self):
        if self.dt <= 0 or self.horizon_steps < 1 or self.decision_steps < 1:
            raise ValueError("positive time increments and a finite horizon required")
        if self.cooldown_steps < 1 or self.max_extra_requests < 0:
            raise ValueError("positive cooldown and nonnegative budget required")


@dataclass(frozen=True)
class Stream:
    route_id: str
    texture: NDArray
    motion: NDArray
    external_load: NDArray
    signed_noise: NDArray
    diagnostic_noise: NDArray
    reference_error: NDArray


def generate_stream(seed: int, route_id: str, config: Config = Config(), *, shift: bool = False) -> Stream:
    """Generate one independent original route; no policy affects these arrivals."""
    rng = np.random.default_rng(seed)
    n = config.horizon_steps
    texture = np.full(n, rng.uniform(0.62, 0.95))
    motion = np.full(n, rng.uniform(0.17, 0.45))
    load = np.full(n, rng.uniform(0.12, 0.55))
    # Independent stress intervals, chosen before any intervention.
    for _ in range(4):
        start = int(rng.integers(5, max(6, n - 12)))
        stop = min(n, start + int(rng.integers(7, 25)))
        kind = int(rng.integers(3))
        if kind == 0:
            texture[start:stop] *= rng.uniform(0.16, 0.64)
            motion[start:stop] += rng.uniform(0.12, 0.35)
        elif kind == 1:
            load[start:stop] += rng.uniform(0.20, 0.55)
        else:
            motion[start:stop] += rng.uniform(0.25, 0.55)
    texture += rng.normal(0, 0.025, n)
    motion += rng.normal(0, 0.025, n)
    load += rng.normal(0, 0.018, n)
    if shift:
        texture *= 0.8
        load += 0.12
    reference = rng.uniform(-0.015, 0.015) + 0.007 * np.sin(np.arange(n) / 11 + rng.uniform(0, 6))
    return Stream(route_id, np.clip(texture, 0.025, 1), np.clip(motion, 0.01, 0.98),
                  np.clip(load, 0.02, 0.96), rng.normal(0, 0.0015, n),
                  rng.normal(0, 0.012, n), np.clip(reference, -config.reference_bound, config.reference_bound))


@dataclass
class Job:
    kind: str
    remaining: float
    quality: float
    diversity: float
    requested_tick: int


@dataclass
class State:
    tick: int = 0
    drift: float = 0.035
    queue: list[Job] = field(default_factory=list)
    next_decision_tick: int = 0
    cooldown_until: int = 0
    extra_phase: str = "idle"
    last_native_tick: int = -11
    last_reflection_tick: int = -5
    last_extra_reflection_tick: int = -100
    requests: int = 0
    accepted: int = 0
    refused: int = 0
    canceled: int = 0
    reflected: int = 0
    native_reflected: int = 0
    valid: bool = True
    last_latency: float = 0.025
    last_residual: float = 0.035
    bad_duration: int = 0
    event_log: list[tuple[int, str, str]] = field(default_factory=list)

    def clone(self) -> "State":
        return deepcopy(self)


def _transition(state: State, new: str):
    old = state.extra_phase
    if new not in EXTRA_TRANSITIONS[old]:
        raise RuntimeError(f"illegal execution transition: {old} -> {new}")
    state.event_log.append((state.tick, old, new))
    state.extra_phase = new


def _advance_lifecycle(state: State):
    if state.extra_phase in {"reflected", "refused", "canceled"}:
        _transition(state, "cooldown")
    if state.extra_phase == "cooldown" and state.tick >= state.cooldown_until:
        _transition(state, "idle")


def decision_eligible(state: State, config: Config) -> bool:
    return (state.tick < config.horizon_steps and state.tick >= state.next_decision_tick
            and state.extra_phase == "idle" and state.requests < config.max_extra_requests)


def queue_work(state: State) -> float:
    return sum(j.remaining for j in state.queue)


def cancel_extra(state: State, config: Config) -> bool:
    """Cancel stale pending work; keep its already elapsed time in the outcome."""
    pending = [j for j in state.queue if j.kind == "extra"]
    if not pending:
        return False
    if state.extra_phase not in {"queued", "processing"}:
        raise RuntimeError("pending extra work has an inconsistent execution phase")
    state.queue = [j for j in state.queue if j.kind != "extra"]
    state.canceled += 1
    _transition(state, "canceled")
    state.cooldown_until = state.tick + config.cooldown_steps
    state.next_decision_tick = max(state.next_decision_tick, state.cooldown_until)
    return True


def features(state: State, stream: Stream, config: Config) -> NDArray:
    """Only current/past online diagnostics; no reference or future stream access."""
    i = min(state.tick, config.horizon_steps - 1)
    return np.array([
        np.clip(state.last_residual / 0.25, 0, 3),
        stream.texture[i], stream.motion[i], stream.external_load[i],
        min((state.tick - state.last_reflection_tick) * config.dt / 2, 2),
        min((state.tick - state.last_extra_reflection_tick) * config.dt / 2, 2),
        queue_work(state) / config.max_queue_work,
        state.last_latency / config.deadline_seconds,
        (config.horizon_steps - state.tick) / config.horizon_steps,
        state.requests / max(1, config.max_extra_requests),
        float(state.valid),
    ], dtype=float)


class Policy(Protocol):
    name: str
    def action(self, state: State, stream: Stream, config: Config) -> int: ...


@dataclass
class FixedPolicy:
    name: str
    risk_threshold: float = 0.105

    def action(self, state: State, stream: Stream, config: Config) -> int:
        i = min(state.tick, config.horizon_steps - 1)
        if self.name == "native":
            return 0
        if self.name == "always_request":
            return 1
        risk = state.last_residual > self.risk_threshold or not state.valid
        if self.name == "risk_threshold":
            return int(risk)
        if self.name == "delay_aware":
            quality = stream.texture[i] * (1 - 0.55 * stream.motion[i])
            age = (state.tick - state.last_reflection_tick) * config.dt
            return int(risk and quality > 0.32 and stream.external_load[i] < 0.72
                       and age > 0.7 and queue_work(state) < 4.0)
        raise ValueError(f"unknown fixed policy: {self.name}")


def _poly(x: NDArray) -> NDArray:
    x = np.asarray(x, float)
    if x.ndim == 1:
        a, b = np.triu_indices(x.size)
        return np.concatenate(([1.0], x, x[a] * x[b]))
    a, b = np.triu_indices(x.shape[1])
    return np.column_stack((np.ones(x.shape[0]), x, x[:, a] * x[:, b]))


@dataclass
class QuadraticRegressor:
    coefficient: NDArray

    @classmethod
    def fit(cls, x: NDArray, y: NDArray, penalty: float = 2.0) -> "QuadraticRegressor":
        design = _poly(x)
        scale = np.eye(design.shape[1]) * penalty
        scale[0, 0] = 1e-8
        coefficient = np.linalg.solve(design.T @ design + scale, design.T @ y)
        return cls(coefficient)

    def predict(self, x: NDArray) -> NDArray:
        return _poly(x) @ self.coefficient


@dataclass
class DirectValuePolicy:
    model: QuadraticRegressor
    threshold: float = 0.0
    fallback: Policy = field(default_factory=lambda: FixedPolicy("native"))
    use_lower: bool = False
    name: str = "direct_value"

    def action(self, state: State, stream: Stream, config: Config) -> int:
        pred = np.asarray(self.model.predict(features(state, stream, config)))
        # columns: observed-reference mean effect, lower effect, upper effect.
        if self.use_lower:
            lo, hi = min(pred[1], pred[2]), max(pred[1], pred[2])
            if lo > self.threshold:
                return 1
            if hi < -self.threshold:
                return 0
            return self.fallback.action(state, stream, config)
        if pred[0] > self.threshold:
            return 1
        if pred[0] < -self.threshold:
            return 0
        return self.fallback.action(state, stream, config)


N_OCCUPANCY_STATES = 18  # observed quality(3) x execution(3) x external load(2)


def occupancy_code(observed_ok: bool, valid: bool, extra_phase: str, load: float) -> int:
    quality = 0 if observed_ok else (1 if valid else 2)
    execution = 1 if extra_phase in {"queued", "processing"} else (2 if extra_phase != "idle" else 0)
    return quality * 6 + execution * 2 + int(load > 0.6)


@dataclass
class OccupancyValuePolicy:
    models: tuple[QuadraticRegressor, QuadraticRegressor]
    threshold: float = 0.0
    fallback: Policy = field(default_factory=lambda: FixedPolicy("native"))
    name: str = "joint_occupancy"

    def predicted_delta(self, state: State, stream: Stream, config: Config) -> float:
        x = features(state, stream, config)
        remaining = (config.horizon_steps - state.tick) * config.dt
        vals = []
        for model in self.models:
            occupancy = np.maximum(model.predict(x), 0)
            total = float(occupancy.sum())
            occupancy = occupancy / total if total > 1e-12 else np.full(N_OCCUPANCY_STATES, 1 / N_OCCUPANCY_STATES)
            vals.append(remaining * float(occupancy[:6].sum()))
        return vals[1] - vals[0]

    def action(self, state: State, stream: Stream, config: Config) -> int:
        value = self.predicted_delta(state, stream, config)
        if value > self.threshold:
            return 1
        if value < -self.threshold:
            return 0
        return self.fallback.action(state, stream, config)


def step(state: State, stream: Stream, config: Config, action: int | None = None) -> dict:
    """Advance one arrival interval; latency is a declared synthetic queue model."""
    if state.tick >= config.horizon_steps:
        raise ValueError("cannot step after the common horizon")
    _advance_lifecycle(state)
    i = state.tick
    texture, motion, load = stream.texture[i], stream.motion[i], stream.external_load[i]
    if action is not None:
        if action not in (0, 1) or not decision_eligible(state, config):
            raise ValueError("action is not admissible at this state")
        state.next_decision_tick = i + config.decision_steps
        if action == 1:
            state.requests += 1  # intention-to-treat: refusals count as requests.
            if queue_work(state) > config.max_queue_work or texture < 0.10:
                state.refused += 1
                _transition(state, "refused")
                state.cooldown_until = i + config.decision_steps
            else:
                state.accepted += 1
                _transition(state, "queued")
                quality = float(texture * (1 - 0.55 * motion))
                diversity = min(1.0, (i - state.last_reflection_tick) * config.dt / 1.4)
                state.queue.append(Job("extra", 2.8 + 3.5 * motion, quality, diversity, i))
    # Existing native keyframe rule remains active in both branches.
    if (i - state.last_native_tick >= config.native_min_steps and texture > 0.22
            and queue_work(state) < 6.0):
        quality = float(texture * (1 - 0.55 * motion))
        diversity = min(1.0, (i - state.last_reflection_tick) * config.dt / 1.4)
        state.queue.append(Job("native", 2.6 + 3.2 * motion, quality, diversity, i))
        state.last_native_tick = i
    work_at_arrival = queue_work(state)
    latency = 0.025 + 0.038 * load + 0.006 * work_at_arrival
    # Low texture and rapid motion increase drift; signed small errors are exogenous.
    drift_increment = 0.0014 + 0.006 * motion + 0.0075 * (1 - texture)
    state.drift += drift_increment + stream.signed_noise[i]
    capacity = max(0.35, 2.7 - 2.1 * load)
    if any(j.kind == "extra" and i - j.requested_tick >= config.max_pending_steps for j in state.queue):
        cancel_extra(state, config)
    if state.queue:
        job = state.queue[0]
        if job.kind == "extra" and state.extra_phase == "queued":
            _transition(state, "processing")
        job.remaining -= capacity
        if job.remaining <= 0:
            # Once reflected, the same image-quality mechanism applies to both job kinds.
            good = job.quality * job.diversity
            state.drift *= max(0.15, 1 - 0.90 * good)
            state.drift += 0.055 * max(0.0, 0.38 - job.quality)
            state.drift += 0.030 * max(0.0, 0.55 - job.diversity)
            state.last_reflection_tick = i
            if job.kind == "extra":
                state.reflected += 1
                state.last_extra_reflection_tick = i
                _transition(state, "reflected")
                state.cooldown_until = i + config.cooldown_steps
                state.next_decision_tick = max(state.next_decision_tick, state.cooldown_until)
            else:
                state.native_reflected += 1
            state.queue.pop(0)
    valid = bool(texture > 0.07 and abs(state.drift) < 0.45)
    on_time = bool(latency <= config.deadline_seconds)
    true_ok = valid and on_time and abs(state.drift) <= config.position_threshold
    ref_abs = abs(state.drift - stream.reference_error[i])
    observed_ok = valid and on_time and ref_abs <= config.position_threshold
    lower_ok = valid and on_time and ref_abs + config.reference_bound <= config.position_threshold
    upper_ok = valid and on_time and max(0.0, ref_abs - config.reference_bound) <= config.position_threshold
    state.valid = valid
    state.last_latency = float(latency)
    state.last_residual = max(0.0, abs(state.drift) + stream.diagnostic_noise[i])
    state.bad_duration = 0 if true_ok else state.bad_duration + 1
    record = {
        "tick": i, "time_seconds": i * config.dt, "true_ok": true_ok,
        "observed_ok": observed_ok, "lower_ok": lower_ok, "upper_ok": upper_ok,
        "valid": valid, "on_time": on_time, "true_error": abs(state.drift),
        "reference_error_magnitude": ref_abs, "latency_seconds": float(latency),
        "queue_work": float(work_at_arrival), "extra_phase": state.extra_phase,
        "occupancy_code": occupancy_code(observed_ok, valid and on_time, state.extra_phase, load),
    }
    state.tick += 1
    return record


@dataclass
class Rollout:
    final_state: State
    records: list[dict]
    checkpoints: list[State]
    config: Config

    def paired_summary(self) -> dict:
        def seconds(key):
            return float(sum(row[key] for row in self.records) * self.config.dt)
        return {
            "true_seconds": seconds("true_ok"), "point_seconds": seconds("observed_ok"),
            "lower_seconds": seconds("lower_ok"), "upper_seconds": seconds("upper_ok"),
            "requests": self.final_state.requests, "refused": self.final_state.refused,
        }

    def summary(self) -> dict:
        records = self.records
        def total(key):
            return float(sum(r[key] for r in records) * self.config.dt)
        ok = [bool(r["true_ok"]) for r in records]
        failure_onsets = sum((not good) and (j == 0 or ok[j - 1]) for j, good in enumerate(ok))
        recoveries = sum(good and j > 0 and not ok[j - 1] for j, good in enumerate(ok))
        return {
            "true_seconds": total("true_ok"), "point_seconds": total("observed_ok"),
            "lower_seconds": total("lower_ok"), "upper_seconds": total("upper_ok"),
            "valid_seconds": total("valid"), "on_time_seconds": total("on_time"),
            "failure_onsets": int(failure_onsets), "recoveries": int(recoveries),
            "requests": self.final_state.requests, "accepted": self.final_state.accepted,
            "refused": self.final_state.refused, "canceled": self.final_state.canceled,
            "reflected": self.final_state.reflected, "native_reflected": self.final_state.native_reflected,
            "pending_at_horizon": sum(j.kind == "extra" for j in self.final_state.queue),
            "latency_mean_seconds": float(np.mean([r["latency_seconds"] for r in records])) if records else 0.0,
            "latency_p95_seconds": float(np.quantile([r["latency_seconds"] for r in records], 0.95)) if records else 0.0,
            "position_error_p95": float(np.quantile([r["true_error"] for r in records], 0.95)) if records else 0.0,
        }

    def occupancy(self) -> NDArray:
        out = np.bincount([r["occupancy_code"] for r in self.records], minlength=N_OCCUPANCY_STATES).astype(float)
        return out / max(1, len(self.records))


def rollout(stream: Stream, policy: Policy, config: Config = Config(), *,
            initial: State | None = None, first_action: int | None = None,
            checkpoint_stride: int = 4) -> Rollout:
    state = initial.clone() if initial is not None else State(last_native_tick=-config.native_min_steps)
    records, checkpoints = [], []
    eligibility_count = 0
    while state.tick < config.horizon_steps:
        _advance_lifecycle(state)
        action = None
        if decision_eligible(state, config):
            if checkpoint_stride > 0 and eligibility_count % checkpoint_stride == 0:
                checkpoints.append(state.clone())
            eligibility_count += 1
            if first_action is not None:
                action, first_action = first_action, None
            else:
                action = policy.action(state, stream, config)
        records.append(step(state, stream, config, action))
    if first_action is not None:
        raise ValueError("forced initial action was never admissible")
    return Rollout(state, records, checkpoints, config)


def paired_rollout(state: State, stream: Stream, continuation: Policy,
                   config: Config) -> tuple[Rollout, Rollout]:
    """Return 0->pi and 1->pi. The input state and stream are not modified."""
    if not decision_eligible(state, config):
        raise ValueError("counterfactual checkpoint must be eligible")
    zero = rollout(stream, continuation, config, initial=state, first_action=0, checkpoint_stride=0)
    one = rollout(stream, continuation, config, initial=state, first_action=1, checkpoint_stride=0)
    return zero, one


def collect_pairs(streams: list[Stream], continuation: Policy, config: Config,
                  checkpoint_stride: int = 4, add_request_branch: bool = False) -> dict:
    xs, targets, occupancy0, occupancy1, rows = [], [], [], [], []
    for stream in streams:
        base = rollout(stream, continuation, config, checkpoint_stride=checkpoint_stride)
        checkpoints = list(base.checkpoints)
        if add_request_branch:
            for initial in base.checkpoints[::3]:
                branch = rollout(stream, continuation, config, initial=initial, first_action=1,
                                 checkpoint_stride=checkpoint_stride * 2)
                checkpoints.extend(cp for cp in branch.checkpoints[1:2])
        seen = set()
        for state in checkpoints:
            key = (state.tick, round(state.drift, 8), state.requests, state.reflected,
                   tuple((j.kind, round(j.remaining, 6)) for j in state.queue))
            if key in seen:
                continue
            seen.add(key)
            zero, one = paired_rollout(state, stream, continuation, config)
            s0, s1 = zero.paired_summary(), one.paired_summary()
            lower, upper = paired_gain_bounds(s1, s0)
            xs.append(features(state, stream, config))
            targets.append([s1["point_seconds"] - s0["point_seconds"], lower, upper])
            occupancy0.append(zero.occupancy())
            occupancy1.append(one.occupancy())
            rows.append({"route_id": stream.route_id, "continuation_policy": continuation.name,
                         "tick": state.tick, "remaining_seconds": (config.horizon_steps - state.tick) * config.dt,
                         "delta_reference": targets[-1][0], "delta_true": s1["true_seconds"] - s0["true_seconds"],
                         "delta_lower": lower, "delta_upper": upper,
                         "requests0": s0["requests"], "requests1": s1["requests"],
                         "refused0": s0["refused"], "refused1": s1["refused"],
                         "point0": s0["point_seconds"], "point1": s1["point_seconds"],
                         "true0": s0["true_seconds"], "true1": s1["true_seconds"]})
    return {"x": np.asarray(xs), "targets": np.asarray(targets),
            "occupancy0": np.asarray(occupancy0), "occupancy1": np.asarray(occupancy1), "rows": rows}


def repeated_intervention_counterexample() -> dict:
    """Exact two-epoch example; not fitted to or used to tune the simulator."""
    def reward(recent, action):
        return (0.1 if recent else 0.9) if action else 0.8
    def value(continuation, initial_action):
        return reward(False, initial_action) + reward(bool(initial_action), continuation(bool(initial_action)))
    policies = {"wait": lambda recent: 0, "request_if_fresh": lambda recent: int(not recent),
                "always_request": lambda recent: 1}
    effects = {name: value(pi, 1) - value(pi, 0) for name, pi in policies.items()}
    # Performance difference for pi=wait and pi'=always request under new visitation.
    first_advantage = 0.1
    second_advantage_at_recent = -0.7
    return {"always_wait": 1.6, "first_only": 1.7, "last_only": 1.7,
            "always_request": 1.0, "request_if_fresh": 1.7,
            "continuation_effects": effects,
            "performance_difference": 1.0 - 1.6,
            "sum_advantages_under_new_policy": first_advantage + second_advantage_at_recent}
