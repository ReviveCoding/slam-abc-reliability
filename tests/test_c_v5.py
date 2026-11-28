import numpy as np
from slam_reliability.c_v3 import subset_schedule, scheduled_pnp
from slam_reliability.c_v5 import baseline_pnp, inlier_jaccard, choose_crossing_strength


def synthetic_scene(seed=1, n=80):
    rng=np.random.default_rng(seed)
    pts=rng.uniform([-1,-.7,1.5],[1,.7,4.],(n,3))
    fx=fy=525.; cx=319.5; cy=239.5
    pix=pts[:,:2]/pts[:,2,None]*np.array([fx,fy])+np.array([cx,cy])
    pix+=rng.normal(0,.2,pix.shape)
    return pts,pix


def test_baseline_matches_v3_scheduled_pnp():
    pts,pix=synthetic_scene()
    ids=np.arange(len(pts))
    sched=subset_schedule(ids,17,hypotheses=24,sample_size=6)
    p0,m0,i0=scheduled_pnp(pts,pix,sched,correspondence_ids=ids)
    p1,m1,i1,_=baseline_pnp(pts,pix,sched,correspondence_ids=ids)
    assert p0 is not None and p1 is not None
    assert np.max(np.abs(p0-p1)) < 1e-9
    assert np.array_equal(m0,m1)
    assert i0['selected_hypothesis']==i1['selected_hypothesis']


def test_crossing_zero_is_safe_fallback():
    pts,pix=synthetic_scene()
    ids=np.arange(len(pts)); sched=subset_schedule(ids,19,hypotheses=24,sample_size=6)
    pose,mask,_,_=baseline_pnp(pts,pix,sched,correspondence_ids=ids)
    corrected={1.:pix+50, .5:pix+25, .25:pix+12.5, 0.:pix.copy()}
    alpha,diag=choose_crossing_strength(pts,pix,corrected,pose,mask,max_hard_crossings=0)
    assert alpha==0.
    assert '0.0' in diag


def test_jaccard():
    assert inlier_jaccard([1,0,1],[1,1,0]) == 1/3
