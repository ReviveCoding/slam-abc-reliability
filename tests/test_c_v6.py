import numpy as np

from slam_reliability.c_v6 import (
    adaptive_thresholds,
    robust_component_scale,
    exponential_smooth,
    soft_hysteresis_weights,
    threshold_crossing_stats,
)


def test_robust_scale_and_thresholds():
    r=np.array([[1.,-1.],[.5,-.5],[1.5,-1.5],[1.,-1.]])
    s=robust_component_scale(r,floor=.1,ceiling=3.)
    assert .5 < s < 2.
    ti,to=adaptive_thresholds(s,2.,3.)
    assert 0 < ti <= to <= 6.


def test_exponential_smooth_contract():
    assert exponential_smooth(2.,None,.8)==2.
    assert np.isclose(exponential_smooth(2.,1.,.8),1.2)


def test_soft_hysteresis_weights_monotone():
    # Pose identity, points project to known pixels under default camera.
    from slam_reliability.rgbd_backend import K
    points=np.array([[0.,0.,1.],[.01,0.,1.],[.02,0.,1.]])
    pix=np.column_stack([points[:,0]*K[0,0]+K[0,2],np.full(3,K[1,2])])
    shifted=pix+np.array([[0.,0.],[2.,0.],[5.,0.]])
    pose=np.eye(4); mask=np.array([True,True,False])
    w,n=soft_hysteresis_weights(points,shifted,pose,mask,tau_in=2.5,tau_out=3.5,temperature=.25)
    assert w[0] > w[1] > w[2]
    assert np.all((w>0)&(w<=1))


def test_crossing_stats_zero_correction():
    from slam_reliability.rgbd_backend import K
    points=np.array([[0.,0.,1.],[.01,0.,1.],[.02,0.,1.]])
    pix=np.column_stack([points[:,0]*K[0,0]+K[0,2],np.full(3,K[1,2])])
    pose=np.eye(4)
    d=threshold_crossing_stats(points,pix,pix,pose)
    assert d['hard_crossings']==0
    assert d['hard_crossing_fraction']==0
