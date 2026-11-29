"""Pair and composed-endpoint objectives for offline development diagnostics."""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np

ACTIONS = ("N", "M", "H", "F")
METHODS = (*ACTIONS, "Balanced", "Gain")
ROLE = "development_diagnostic_only"
FAILURE_LOSS = 1.0
SEVERE_DELTA = 0.001


def endpoint_loss(poses, reference):
    """Squared metres plus 0.1 times squared principal SO(3) angle in radians.

    Supports broadcasting. The skew norm and trace give sin(theta) and
    cos(theta), including near identity where acos(trace) loses precision.
    """
    delta = poses[..., :3, 3] - reference[..., :3, 3]
    relative = poses[..., :3, :3].swapaxes(-2, -1) @ reference[..., :3, :3]
    skew = relative - relative.swapaxes(-2, -1)
    sine_twice = np.sqrt(skew[..., 0, 1]**2 + skew[..., 0, 2]**2 + skew[..., 1, 2]**2)
    cosine_twice = np.trace(relative, axis1=-2, axis2=-1) - 1.0
    angle = np.arctan2(sine_twice, cosine_twice)
    return (delta * delta).sum(axis=-1) + 0.1 * angle**2


def pair_losses(poses, references):
    """Absent transforms are all-NaN internally. v10 stores 1.0 for either absence."""
    scores = endpoint_loss(poses, references)
    return np.where(np.isnan(scores), FAILURE_LOSS, scores)


def pair_oracle(losses):
    """Return the N/M/H/F index. NumPy takes the first exact minimum."""
    if losses.shape[-1] != len(ACTIONS) or not np.isfinite(losses).all():
        raise ValueError("pair oracle requires four finite action losses")
    return np.argmin(losses, axis=-1)


def severe(loss, baseline):
    return loss > baseline + SEVERE_DELTA


@dataclass(frozen=True)
class SequenceResult:
    path: str
    loss: float
    status: str


def sequence_oracle(poses, references, allowed, *, beam_width=None):
    """Search one reference-covered window, optionally pruning at every prefix.

    poses[step, action] contains current-to-reference transforms. allowed is
    an additional per-step legality mask. Never compose a failed pose.
    """
    horizon = len(references)
    if not horizon or poses.shape != (horizon, 4, 4, 4) or allowed.shape != (horizon, 4):
        raise ValueError("expected one reference and four actions per step")
    if references.shape != (horizon, 4, 4) or not np.isfinite(references).all():
        raise ValueError("sequence oracle requires complete references")
    if beam_width is not None and beam_width < 1:
        raise ValueError("beam width must be positive")
    eligible = allowed & np.isfinite(poses).all(axis=(-2, -1))
    if not eligible.any(axis=1).all():
        return SequenceResult("", FAILURE_LOSS, "no_feasible_path")

    prefixes = np.eye(4)[None, ...]
    codes = np.zeros(1, dtype=np.int64)
    truth = np.eye(4)
    for step, ref in enumerate(references):
        actions = np.flatnonzero(eligible[step])
        prefixes = (prefixes[:, None] @ poses[step, actions]).reshape(-1, 4, 4)
        codes = (4 * codes[:, None] + actions).ravel()
        truth = truth @ ref
        last = step + 1 == horizon
        if last or (beam_width is not None and len(codes) > beam_width):
            scores = endpoint_loss(prefixes, truth)
            # At fixed depth, base-four numeric order is N/M/H/F lexical order.
            order = np.lexsort((codes, scores))
            if last:
                best = order[0]
                code = int(codes[best])
                path = [ACTIONS[(code // 4**i) % 4] for i in reversed(range(horizon))]
                return SequenceResult("".join(path), float(scores[best]), "feasible")
            keep = order[:beam_width]
            prefixes, codes = prefixes[keep], codes[keep]
    raise AssertionError("empty search")


def fixed_path_losses(poses, references):
    """Score multiple prescribed paths together on the same covered window."""
    endpoints = np.broadcast_to(np.eye(4), poses.shape[1:])
    truth = np.eye(4)
    for candidates, reference in zip(poses, references, strict=True):
        endpoints = endpoints @ candidates
        truth = truth @ reference
    return pair_losses(endpoints, truth)
