"""A v2: geometry-conditioned candidates and validation of final actions.

The existing PSD-contraction solver is reused unchanged.  Regression candidates
have a different feasible class and share only the physical increment caps.
Calibration operates on complete, already-capped policies and independent route
summaries.  Its finite-sample claims require the declared bounded reference error
and iid calibration routes, and never constitute a per-frame safety claim.
"""
from __future__ import annotations

from dataclasses import dataclass
from types import FunctionType
import hashlib
import json
from pathlib import Path
import numpy as np

from .a_recovery import product_pose_loss, solve_recovery

W = np.diag([1., 1., 1., .1, .1, .1])


def exact_capped_simplex(values, budget):
    """Same capped-simplex projection, solving its piecewise-linear root.

    This removes the fixed 75-step scalar bisection from the original solver.
    No constraint, objective, iteration budget, or stopping condition changes.
    """
    v=np.asarray(values,float)
    if budget<0 or not np.isfinite(budget):
        raise ValueError('budget must be finite and nonnegative')
    if budget==0:return np.zeros_like(v)
    clipped=np.clip(v,0.,1.)
    if clipped.sum()<=budget:return clipped
    breaks=np.unique(np.r_[v-1.,v])
    sums=np.clip(v[None,:]-breaks[:,None],0.,1.).sum(axis=1)
    k=int(np.flatnonzero(sums<=budget)[0])
    if sums[k]==budget:return np.clip(v-breaks[k],0.,1.)
    lo,hi=breaks[k-1],breaks[k]
    middle=(lo+hi)/2
    active=(v-middle>0)&(v-middle<1)
    ones=np.sum(v-middle>=1)
    threshold=(v[active].sum()+ones-budget)/active.sum()
    return np.clip(v-threshold,0.,1.)


def _exact_project_q(q,budget):
    symmetric=(q+q.T)/2
    values,vectors=np.linalg.eigh(symmetric)
    result=(vectors*exact_capped_simplex(values,budget))@vectors.T
    return (result+result.T)/2


# Reuse the audited solver bytecode with private globals. The existing module,
# original function and all of its callers remain unchanged. Only its two
# mathematically equivalent projection functions differ in this callable.
_private_solver_globals=solve_recovery.__globals__.copy()
_private_solver_globals['project_capped_simplex']=exact_capped_simplex
_private_solver_globals['project_q']=_exact_project_q
solve_recovery_fast=FunctionType(solve_recovery.__code__,_private_solver_globals,
    name='solve_recovery_fast',argdefs=solve_recovery.__defaults__,closure=solve_recovery.__closure__)
solve_recovery_fast.__module__=__name__
solve_recovery_fast.__doc__='Original recovery solver with exact piecewise-linear capped-simplex projection.'


def cap_increments(increments, translation_cap=.03, rotation_cap=.05):
    d = np.asarray(increments, float)
    if d.ndim != 2 or d.shape[1] != 6 or not np.isfinite(d).all():
        raise ValueError('increments must be a finite n by 6 matrix')
    alpha = np.minimum(1., np.minimum(
        translation_cap / np.maximum(np.linalg.norm(d[:, :3], axis=1), 1e-30),
        rotation_cap / np.maximum(np.linalg.norm(d[:, 3:], axis=1), 1e-30)))
    return d * alpha[:, None], alpha


@dataclass
class RidgeCorrection:
    mean: np.ndarray
    scale: np.ndarray
    coef: np.ndarray

    @classmethod
    def fit(cls, x, error, penalty=.01):
        x, error = np.asarray(x, float), np.asarray(error, float)
        if len(x) != len(error) or error.shape[1] != 6:
            raise ValueError('dimension mismatch')
        mean, scale = x.mean(axis=0), x.std(axis=0)
        scale = np.maximum(scale, 1e-10)
        a = np.c_[np.ones(len(x)), (x - mean) / scale]
        regularizer = np.eye(a.shape[1]) * penalty
        regularizer[0, 0] = 0.
        coef = np.linalg.solve(a.T @ a / len(a) + regularizer, -a.T @ error / len(a))
        return cls(mean, scale, coef)

    def predict(self, x):
        x = np.asarray(x, float)
        return np.c_[np.ones(len(x)), (x-self.mean)/self.scale] @ self.coef

    def serializable(self):
        return {'mean': self.mean.tolist(), 'scale': self.scale.tolist(),
                'coef': self.coef.tolist()}


def pose_features(z, g):
    return np.einsum('nim,nm->ni', np.asarray(g), np.asarray(z))


def continuous_geometry_features(z, g, j):
    """Online-only small regression baseline; preserves all raw residuals.

    Singular values describe geometry quality; Gz and the normalized J.T z
    expose orientation. This is a declared feature baseline, not a sufficient
    statistic or an information-preserving reduction of arbitrary G,z.
    """
    z, g, j = np.asarray(z), np.asarray(g), np.asarray(j)
    sv = np.linalg.svd(j, compute_uv=False)
    norms = np.maximum(np.linalg.norm(j, axis=1), 1e-8)
    jtz = np.einsum('nmi,nm->ni', j, z) / norms
    return np.c_[z, pose_features(z, g), jtz, np.log1p(sv)]


@dataclass
class JointGeometryMoments:
    joint: np.ndarray

    @classmethod
    def fit(cls, errors, innovations, jacobians):
        e, z, j = map(np.asarray, (errors, innovations, jacobians))
        if j.shape != (len(e), z.shape[1], 6):
            raise ValueError('Jacobian shape mismatch')
        nu = z + np.einsum('nmi,ni->nm', j, e)
        observations = np.c_[e, nu]
        # Raw Gram moments preserve nonzero means and shared-error terms.
        return cls(observations.T @ observations / len(observations))

    def moments(self, j):
        j = np.asarray(j)
        p, r, v = self.joint[:6, :6], self.joint[6:, :6], self.joint[6:, 6:]
        c = -j @ p + r
        m = j @ p @ j.T - j @ r.T - r @ j.T + v
        return c, (m+m.T)/2

    def serializable(self):
        return {'joint_raw_second_moment': self.joint.tolist()}


def quadratic_gain_lower(reference_errors, increments, reference_radius=0.):
    """Pointwise lower bound for physical gain under the product-chart model.

    ||e_true-e_reference||_W <= reference_radius is a required supplied bound.
    Baseline physical loss equals ||e_true||_W^2 within its rotation chart and
    updated physical loss is at most ||e_true+d||_W^2.  The existing isotropic
    rotation majorization is retained. No probabilistic bound is invented.
    """
    e, d = np.asarray(reference_errors), np.asarray(increments)
    dn = np.sqrt(np.einsum('ni,ij,nj->n', d, W, d))
    return (-2*np.einsum('ni,ij,nj->n', e, W, d)
            - np.einsum('ni,ij,nj->n', d, W, d)
            - 2*np.asarray(reference_radius)*dn)


def empirical_bernstein_radius(values, value_range, delta):
    """One-sided empirical Bernstein radius for independent bounded samples.

    Uses sample variance and sqrt(2 V log(2/delta)/n) +
    7 range log(2/delta)/(3(n-1)). Callers handle simultaneous comparisons.
    """
    x = np.asarray(values, float)
    if x.ndim != 1 or len(x) < 2 or not np.isfinite(x).all():
        raise ValueError('at least two finite independent-route observations required')
    if not 0 < delta < 1 or value_range <= 0:
        raise ValueError('invalid confidence settings')
    logterm = np.log(2/delta)
    return float(np.sqrt(2*np.var(x, ddof=1)*logterm/len(x))
                 + 7*value_range*logterm/(3*(len(x)-1)))


def certify_candidates(route_gain_lowers, route_harm_upper, gain_bound,
                       family_delta=.05, harm_limit=.15):
    """Simultaneously validate a finite family of frozen complete policies.

    Gains must lie in [-gain_bound,+gain_bound]; route_harm_upper must lie in
    [0,1] and upper-bound the within-route fraction of severe physical harms.
    Two one-sided bounds per candidate receive a Bonferroni allocation.
    Select the greatest gain lower confidence bound among eligible policies.
    Abstention is the exact zero-action fallback, not a fitted candidate.
    """
    names = sorted(route_gain_lowers)
    if not names:
        return 'none', []
    delta = family_delta / (2*len(names))
    results = []
    for name in names:
        gain = np.asarray(route_gain_lowers[name], float)
        harm = np.asarray(route_harm_upper[name], float)
        if len(gain) != len(harm) or np.max(np.abs(gain)) > gain_bound + 1e-10:
            raise ValueError('declared bounded-gain contract violated')
        if np.min(harm) < 0 or np.max(harm) > 1:
            raise ValueError('harm fraction outside [0,1]')
        lower = gain.mean()-empirical_bernstein_radius(gain, 2*gain_bound, delta)
        upper = min(1., harm.mean()+empirical_bernstein_radius(harm, 1., delta))
        results.append({'method': name, 'routes': len(gain), 'gain_mean_lower_proxy': float(gain.mean()),
                        'gain_lcb': float(lower), 'harm_ucb': float(upper),
                        'eligible': bool(lower > 0 and upper <= harm_limit),
                        'per_bound_delta': delta})
    eligible = [r for r in results if r['eligible']]
    selected = max(eligible, key=lambda r:(r['gain_lcb'], -r['harm_ucb'], r['method']))['method'] if eligible else 'none'
    return selected, results


def physical_losses(errors, increments):
    return product_pose_loss(errors, increments, rotation_weight=.1)


def solve_geometry_policy(moment_model, j, g, method='full', budget=6., max_iter=800):
    c, m = moment_model.moments(j)
    return solve_recovery(c, m, g, W, method=method, budget=budget,
                          max_iter=max_iter, tol=1e-9)


class FrozenRGBDRecovery:
    """Deployment adapter for a frozen RGB-D policy; accepts no reference pose.

    It computes only the selected candidate. Upstream matching and G/J creation
    remain the caller's cost. A returned increment uses the existing product
    chart and must be applied with rgbd_backend.product_update.
    """
    def __init__(self,model,selection,max_iter=2500):
        self.model=model;self.selected=selection;self.max_iter=max_iter

    @classmethod
    def load(cls,directory,max_iter=2500):
        directory=Path(directory);path=directory/'candidate_models.json'
        selection=json.loads((directory/'frozen_selection.json').read_text())
        if hashlib.sha256(path.read_bytes()).hexdigest()!=selection['candidate_model_sha256']:
            raise ValueError('frozen model digest mismatch')
        return cls(json.loads(path.read_text()),selection['selected'],max_iter)

    def predict(self,z,g,j,context,valid=True):
        if not valid:return None,{'valid':False,'selected':self.selected}
        z,g,j=map(lambda x:np.asarray(x,float),(z,g,j))
        if not (np.isfinite(z).all() and np.isfinite(g).all() and np.isfinite(j).all()):
            return None,{'valid':False,'selected':self.selected}
        name=self.selected
        if name=='none':return np.zeros(6),{'valid':True,'selected':name,'active':False,'cap_alpha':1.}
        alpha=1.;diagnostic={'valid':True,'selected':name}
        if name.startswith('ridge_'):
            choice=self.model['chosen_per_family'][name];alpha=choice['alpha']
            key=choice['raw_key'].split('_l')[-1];r=self.model['ridge'][name][key]
            ridge=RidgeCorrection(*(np.asarray(r[k]) for k in ['mean','scale','coef']))
            if name=='ridge_z':x=z[None]
            elif name=='ridge_pose':x=(g@z)[None]
            else:x=continuous_geometry_features(z[None],g[None],j[None])
            d=ridge.predict(x)[0]
        elif name=='fixed_half':d=.5*g@z
        else:
            if name.startswith('geometry_'):
                alpha=self.model['chosen_per_family'][name]['alpha']
                c,m=JointGeometryMoments(np.asarray(self.model['geometry_joint'])).moments(j)
                ea=em=0.
            else:
                head=self.model['legacy'][str(int(context))]
                c,m=np.asarray(head['c']),np.asarray(head['m'])
                ea=head['delta_c']*np.linalg.norm(W@g,2) if name=='legacy_robust_full' else 0.
                em=head['delta_m'] if name=='legacy_robust_full' else 0.
            s=solve_recovery_fast(c,m,g,W,epsilon_a=ea,epsilon_m=em,budget=4.,
                method='diagonal' if 'diagonal' in name else 'full',max_iter=self.max_iter,tol=1e-9)
            d=g@s.q@z
            diagnostic.update({'solver_seconds':s.seconds,'fw_gap':s.fw_gap,'q_feasible':bool(s.diagnostics['feasible'])})
        capped,cap=cap_increments((alpha*d)[None])
        diagnostic.update({'active':bool(np.linalg.norm(capped[0])>1e-12),
                           'cap_alpha':float(cap[0]),'policy_alpha':alpha})
        return capped[0],diagnostic
