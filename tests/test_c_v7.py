import numpy as np
from scipy.spatial.transform import Rotation

from slam_reliability.c_v7 import (
    DualModeConfig, DualModeState, TeacherConfig, beam_teacher,
    disagreement_stats, dual_mode_step, exact_teacher, pose_difference,
    run_dual_mode, sequence_objective,
)


def pose(tx=0., ry=0.):
    t=np.eye(4);t[:3,:3]=Rotation.from_rotvec([0.,ry,0.]).as_matrix();t[0,3]=tx;return t


def test_pose_difference_identity():
    d=pose_difference(pose(),pose())
    assert np.allclose(d,0.)


def test_dual_mode_temporal_hysteresis():
    cfg=DualModeConfig('x',.01,np.deg2rad(.5),0.,enter_full_frames=2,leave_full_frames=2)
    h=[pose() for _ in range(5)]
    f=[pose(.001,.001) for _ in range(3)]+[pose(.1,.1) for _ in range(2)]
    _,m,_,s=run_dual_mode(h,f,cfg)
    assert m[:2]==['H','F']
    assert m[2]=='F'
    assert m[3]=='F'
    assert m[4]=='H'
    assert s.switches==2


def test_exact_teacher_prefers_better_full():
    refs=[pose(.01),pose(.01),pose(.01)]
    base=[pose() for _ in refs]
    half=[pose(.005) for _ in refs]
    full=[pose(.01) for _ in refs]
    cfg=TeacherConfig(3,severe_pair_delta=1.)
    obj,modes,details=exact_teacher(half,full,base,refs,cfg)
    assert modes==('F','F','F')
    assert details['valid']


def test_teacher_rejects_severe_harm():
    refs=[pose() for _ in range(3)]
    base=[pose() for _ in refs]
    half=[pose() for _ in refs]
    full=[pose(.1) for _ in refs]
    cfg=TeacherConfig(3,severe_pair_delta=.001)
    obj,modes,details=exact_teacher(half,full,base,refs,cfg)
    assert modes==('H','H','H')


def test_beam_matches_exact_small_horizon():
    refs=[pose(.01*i) for i in (1,1,1)]
    base=[pose() for _ in refs]
    half=[pose(.005) for _ in refs]
    full=[pose(.01) for _ in refs]
    cfg=TeacherConfig(3,severe_pair_delta=1.,beam_width=8)
    e=exact_teacher(half,full,base,refs,cfg)
    b=beam_teacher(half,full,base,refs,cfg)
    assert e[1]==b[1]
    assert np.isclose(e[0],b[0])
