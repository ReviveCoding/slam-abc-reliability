#!/usr/bin/env python3
"""Independent readback audit for v8 artifacts."""
from __future__ import annotations
import hashlib,json,sys
from pathlib import Path
import numpy as np
import pandas as pd
ROOT=Path(__file__).resolve().parents[1]

def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()

def main():
 out=ROOT/'results/v8_audits';out.mkdir(parents=True,exist_ok=True);checks=[]
 def ck(name,ok,detail=''):checks.append({'check':name,'passed':bool(ok),'detail':json.dumps(detail,sort_keys=True,default=str) if not isinstance(detail,str) else detail})
 # protocol
 protocol=json.loads((ROOT/'protocol_v8.json').read_text());ck('protocol_project',protocol['project']=='SLAM_A_B_C_v8');ck('primary_balanced',protocol['primary']=='balanced');ck('old_records_not_blind',protocol['development_records_must_not_be_blind']);ck('min_new_records_10',protocol['data_plan']['minimum_independent_recordings']==10);ck('pregate_target_50pct',protocol['pregate_go_criteria']['full_computation_reduction_min']==.5)
 # acquisition
 data=json.loads((ROOT/'results/v8_data/external_data_attempt.json').read_text());ck('ten_external_attempts',len(data['records'])==10,len(data['records']));ck('no_old_record_substitution','must not be relabeled' in data['no_substitution_contract']);ck('blind_not_ready',not data['blind_test_ready']);ck('download_count_matches',data['downloaded']==sum(bool(r.get('bytes')) for r in data['records']));ck('failures_recorded',all((r['success'] or r.get('error')) for r in data['records']))
 # profile audit
 runs=pd.read_csv(ROOT/'results/v8_profiles/run_metrics.csv');records=pd.read_csv(ROOT/'results/v8_profiles/record_metrics.csv');profiles=pd.read_csv(ROOT/'results/v8_profiles/profile_summary.csv');ck('profile_run_rows_216',len(runs)==216,len(runs));ck('profile_six_records',runs.sequence.nunique()==6);ck('profile_six_methods',runs.method.nunique()==6);ck('profile_six_seed_sampler_groups',runs[['label_seed','sampler_seed']].drop_duplicates().shape[0]==6);ck('profile_no_nan_metrics',np.isfinite(runs[['pair_gain','pair_harm','pair_severe','translation_drift_reduction','rotation_drift_reduction']].to_numpy()).all());ck('profile_all_summary_36',len(profiles)==18,len(profiles));ck('profile_record_rows_108',len(records)==108,len(records));ck('balanced_canonical_present',((profiles.evaluation_group=='canonical')&(profiles.method=='dual_balanced')).any());ck('balanced_holdout_present',((profiles.evaluation_group=='stochastic_holdout')&(profiles.method=='dual_balanced')).any())
 # pregate
 preg=json.loads((ROOT/'results/v8_pregate/summary.json').read_text());outer=pd.read_csv(ROOT/'results/v8_pregate/outer_record_results.csv');sel=pd.read_csv(ROOT/'results/v8_pregate/outer_selected_configs.csv');ck('pregate_six_outer_records',len(outer)==6 and outer.sequence.nunique()==6);ck('pregate_six_selections',len(sel)==6);ck('pregate_no_severe',float(outer.pair_severe.max())==0.);ck('pregate_compute_recomputed',abs(preg['compute_reduction']-float(outer.compute_reduction.mean()))<1e-12);ck('pregate_pair_recomputed',abs(preg['pair_gain']-float(outer.pair_gain.mean()))<1e-12);ck('pregate_no_future_feature',all('remaining_episode' not in x and 'reference' not in x and 'future' not in x for x in preg['features']));ck('pregate_compute_no_go',preg['compute_target_met'] is False);ck('pregate_pair_no_go',preg['pair_target_met'] is False);ck('pregate_translation_no_go',preg['translation_target_met'] is False);ck('pregate_mode_pass',preg['mode_target_met'] is True);ck('pregate_rotation_pass',preg['rotation_target_met'] is True)
 # teacher
 teacher=json.loads((ROOT/'results/v8_teacher_audit/summary.json').read_text());tc=pd.read_csv(ROOT/'results/v8_teacher_audit/checks.csv');ck('teacher_checks_pass',teacher['failed']==0 and tc.passed.all());ck('teacher_rows_9233',teacher['teacher_rows']==9233);ck('teacher_replay_nontrivial',teacher['replayed_windows']>=1000,teacher['replayed_windows']);ck('teacher_zero_mismatch',teacher['mismatches']==0)
 # B
 b=json.loads((ROOT/'results/v8_b/summary.json').read_text());bc=pd.read_csv(ROOT/'results/v8_b/checks.csv');ck('b_contract_pass',b['failed']==0 and bc.passed.all());ck('b_wait_redundant',b['diagnostics']['wait_policy_identical_to_gain']);ck('b_positive_no_negative',b['diagnostics']['hurdle_positive_records']==4 and b['diagnostics']['hurdle_negative_records']==0);ck('b_teddy_concentration_recorded',b['diagnostics']['teddy_fraction_of_total']>.6)
 # native
 n=json.loads((ROOT/'results/v8_native/readiness.json').read_text());ck('native_no_go',not n['local_ba_go']);ck('native_blind_missing',not n['blind_records_available']);ck('native_pregate_below_target',n['pregate_compute_reduction']<n['pregate_target']);ck('native_no_performance_claim','native ORB-SLAM3 integration' in n['not_implemented_as_per_gate'])
 # source hashes
 required=['protocol_v8.json','slam_reliability/c_v8.py','slam_reliability/native_v8.py','scripts/acquire_v8_data.py','experiments/run_v8_profile_audit.py','experiments/run_v8_pregate_nested.py','experiments/audit_v8_teacher.py','experiments/run_b_v8_contract.py','experiments/run_v8_native_readiness.py','tests/test_v8_contracts.py']
 manifest={p:sha(ROOT/p) for p in required};ck('all_v8_sources_present',len(manifest)==len(required));(out/'source_hashes.json').write_text(json.dumps(manifest,indent=2)+'\n')
 df=pd.DataFrame(checks);df.to_csv(out/'audit_checks.csv',index=False);summary={'checks':len(df),'passed':int(df.passed.sum()),'failed':int((~df.passed).sum()),'failed_checks':df.loc[~df.passed,'check'].tolist(),'source_hashes':len(manifest)};(out/'audit_summary.json').write_text(json.dumps(summary,indent=2)+'\n');print(json.dumps(summary,indent=2));sys.exit(1 if summary['failed'] else 0)
if __name__=='__main__':main()
