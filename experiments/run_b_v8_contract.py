#!/usr/bin/env python3
"""Audit the deployable-feature and whole-route contracts for B v8."""
from __future__ import annotations
import argparse,json,re
from pathlib import Path
import pandas as pd
ROOT=Path(__file__).resolve().parents[1]
FORBIDDEN=['remaining_episode_fraction','future termination','reference pose','future loss','future mode']

def main():
 ap=argparse.ArgumentParser();ap.add_argument('--output',type=Path,default=ROOT/'results/v8_b');args=ap.parse_args();args.output.mkdir(parents=True,exist_ok=True)
 source=(ROOT/'experiments/run_b_v7_policy_eval.py').read_text();completion=json.loads((ROOT/'results/v7_b/completion.json').read_text());rows=pd.read_csv(ROOT/'results/v7_b/whole_route_loro.csv');summary=pd.read_csv(ROOT/'results/v7_b/whole_route_summary.csv')
 checks=[]
 def ck(name,ok,detail=''):checks.append({'check':name,'passed':bool(ok),'detail':str(detail)})
 features=completion.get('features',[]);ck('future_episode_feature_removed','x_remaining_episode_fraction' not in features,features);ck('source_model_features_exclude_future','x_remaining_episode_fraction' not in re.search(r"FEATURES=\[(.*?)\]\n",source,re.S).group(1));ck('six_record_loro',rows.heldout.nunique()==6,rows.heldout.nunique());ck('no_failure_increase',bool((rows.delta_failure_seconds<=1e-9).all()),float(rows.delta_failure_seconds.max()));ck('hurdle_nonnegative_records',int((rows[rows.policy=='hurdle_gain'].delta_qualified_seconds<-.05).sum())==0);ck('wait_redundancy_detected',rows[rows.policy=='hurdle_gain'].checkpoint.fillna(-1).reset_index(drop=True).equals(rows[rows.policy=='hurdle_wait'].checkpoint.fillna(-1).reset_index(drop=True)),'current wait head is behaviorally redundant on the six development records')
 hurdle=rows[rows.policy=='hurdle_gain'];total=float(hurdle.delta_qualified_seconds.sum());teddy=float(hurdle[hurdle.heldout=='fr1_teddy'].delta_qualified_seconds.sum());contribution=0 if abs(total)<1e-12 else teddy/total
 diagnostics={'hurdle_total_gain_seconds':total,'teddy_gain_seconds':teddy,'teddy_fraction_of_total':contribution,'hurdle_positive_records':int((hurdle.delta_qualified_seconds>.05).sum()),'hurdle_negative_records':int((hurdle.delta_qualified_seconds<-.05).sum()),'wait_policy_identical_to_gain':bool(rows[rows.policy=='hurdle_gain'].checkpoint.fillna(-1).reset_index(drop=True).equals(rows[rows.policy=='hurdle_wait'].checkpoint.fillna(-1).reset_index(drop=True))),'fr2_truncated_contract':True,'independent_generalization':False}
 pd.DataFrame(checks).to_csv(args.output/'checks.csv',index=False);summary.to_csv(args.output/'source_summary.csv',index=False);(args.output/'diagnostics.json').write_text(json.dumps(diagnostics,indent=2)+'\n');payload={'checks':len(checks),'passed':sum(x['passed'] for x in checks),'failed':sum(not x['passed'] for x in checks),'diagnostics':diagnostics,'decision':'data-collection/audit layer only; learned keyframe scheduler not promoted'};(args.output/'summary.json').write_text(json.dumps(payload,indent=2)+'\n');print(json.dumps(payload,indent=2))
if __name__=='__main__':main()
