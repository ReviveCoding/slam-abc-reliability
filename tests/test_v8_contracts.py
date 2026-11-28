import json
from pathlib import Path
import numpy as np
import pandas as pd
import pytest

ROOT=Path(__file__).resolve().parents[1]
from slam_reliability.c_v8 import PROFILES,PRIMARY_PROFILE,frozen_receipt
from slam_reliability.native_v8 import apply_correction_once,ba_measurement,CorrectedObservation,NativeReadiness


def test_v8_profiles_are_frozen_and_primary_balanced():
    assert PRIMARY_PROFILE=='balanced'
    assert set(PROFILES)=={'conservative','balanced','gain'}
    assert PROFILES['balanced'].sha256()=='ab1de8c992a2748bc733fece89f6fb260873729ed1a7fe6b0ef614ca4b12368f'


def test_v8_profile_units():
    c=PROFILES['balanced'].config()
    assert c.translation_threshold_m==pytest.approx(.007)
    assert np.rad2deg(c.rotation_threshold_rad)==pytest.approx(.262)
    assert c.enter_full_frames==3 and c.leave_full_frames==2


def test_one_shot_correction_and_ba_measurement():
    x=apply_correction_once([10.,20.],[2.,-4.],.5,'H')
    assert np.allclose(x.corrected_uv,[9.,22.])
    assert np.allclose(ba_measurement(x),[9.,22.])


def test_no_correction_identity():
    x=apply_correction_once([10.,20.],[2.,-4.],1.,'N')
    assert x.strength==0 and np.allclose(x.corrected_uv,x.raw_uv)


def test_native_contract_rejects_double_or_inconsistent_correction():
    with pytest.raises(ValueError):
        CorrectedObservation(np.array([1.,2.]),np.array([0.,0.]),np.array([1.,1.]),.5,'H',1.)


def test_native_readiness_requires_all_gates():
    assert not NativeReadiness(False,False,.9).local_ba_go
    assert not NativeReadiness(True,True,.49).local_ba_go
    assert NativeReadiness(True,True,.50).local_ba_go


def test_protocol_forbids_future_features():
    p=json.loads((ROOT/'protocol_v8.json').read_text())
    assert 'remaining_episode_fraction' in p['prohibited_features']
    assert p['development_records_must_not_be_blind'] is True
    assert p['primary']=='balanced'


def test_external_data_failure_does_not_relabel_old_records():
    p=json.loads((ROOT/'results/v8_data/external_data_attempt.json').read_text())
    assert not p['blind_test_ready']
    assert p['downloaded']==0
    assert 'must not be relabeled' in p['no_substitution_contract']


def test_profile_audit_has_six_records_and_all_profiles():
    d=pd.read_csv(ROOT/'results/v8_profiles/profile_summary.csv')
    q=d[d.evaluation_group=='all']
    assert set(q.method)=={'no_correction','half','full','dual_conservative','dual_balanced','dual_gain'}
    assert (q.records==6).all()


def test_balanced_stochastic_holdout_is_not_called_blind():
    p=json.loads((ROOT/'results/v8_profiles/completion.json').read_text())
    assert p['blind_test'] is False
    assert p['holdout_conditions']==5


def test_pregate_nested_no_go_is_preserved():
    p=json.loads((ROOT/'results/v8_pregate/summary.json').read_text())
    assert p['outer_records']==6
    assert p['blind_test'] is False
    assert not p['compute_target_met']
    assert not p['pair_target_met']
    assert p['severe_target_met']


def test_pregate_features_are_deployable():
    p=json.loads((ROOT/'results/v8_pregate/summary.json').read_text())
    joined=' '.join(p['features'])
    assert 'remaining_episode' not in joined
    assert 'reference' not in joined
    assert 'future' not in joined


def test_teacher_audit_passed():
    p=json.loads((ROOT/'results/v8_teacher_audit/summary.json').read_text())
    assert p['failed']==0 and p['mismatches']==0
    assert p['teacher_rows']==9233


def test_b_contract_passed_and_wait_redundancy_recorded():
    p=json.loads((ROOT/'results/v8_b/summary.json').read_text())
    assert p['failed']==0
    assert p['diagnostics']['wait_policy_identical_to_gain'] is True
    assert p['decision'].startswith('data-collection')


def test_native_readiness_is_no_go_for_stated_reasons():
    p=json.loads((ROOT/'results/v8_native/readiness.json').read_text())
    assert p['local_ba_go'] is False
    assert len(p['reasons'])==3
