import json
from pathlib import Path
import pandas as pd
ROOT=Path(__file__).resolve().parents[1]

def test_v7_trajectory_complete_and_unique():
 c=json.loads((ROOT/'results/v7_trajectory/completion.json').read_text())
 assert c['trajectory_run_groups']==c['expected_run_groups']==216
 assert c['duplicate_frame_rows']==0
 assert c['sequence_count']==6

def test_v7_teacher_contract():
 c=json.loads((ROOT/'results/v7_teacher/completion.json').read_text())
 assert c['canonical_seed']==11 and c['canonical_sampler']==101
 assert c['horizons']==[3,5,10]
 d=pd.read_csv(ROOT/'results/v7_teacher/all_teacher.csv')
 assert set(d.horizon)=={3,5,10}
 assert (d.teacher_modes.str.len()==d.horizon).all()
 assert set(d.teacher_first)<= {'H','F'}

def test_v7_b_removes_future_episode_fraction():
 c=json.loads((ROOT/'results/v7_b/completion.json').read_text())
 assert c['removed_future_feature']=='x_remaining_episode_fraction'
 assert 'x_remaining_episode_fraction' not in c['features']

def test_v7_pregate_no_reference_features():
 c=json.loads((ROOT/'results/v7_pregate/completion.json').read_text())
 banned=('reference','groundtruth','remaining_episode')
 assert not any(any(b in f for b in banned) for f in c['features'])

def test_v7_pair_cache_expected_records():
 c=json.loads((ROOT/'results/v7_pair_cache/completion.json').read_text())
 assert len(c['records'])==6
 assert c['methods']==['baseline','half','full']
