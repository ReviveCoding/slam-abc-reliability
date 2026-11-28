#!/usr/bin/env python3
"""Apply preregistered v8 Go/No-go gates for native/local-BA integration."""
from __future__ import annotations
import argparse,json,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from slam_reliability.native_v8 import NativeReadiness

def main():
 ap=argparse.ArgumentParser();ap.add_argument('--output',type=Path,default=ROOT/'results/v8_native');args=ap.parse_args();args.output.mkdir(parents=True,exist_ok=True)
 data=json.loads((ROOT/'results/v8_data/external_data_attempt.json').read_text());pre=json.loads((ROOT/'results/v8_pregate/summary.json').read_text());blind=bool(data.get('blind_test_ready',False));balanced=False;readiness=NativeReadiness(blind,balanced,float(pre['compute_reduction']),.50)
 payload={'blind_records_available':blind,'balanced_blind_go_passed':balanced,'pregate_compute_reduction':float(pre['compute_reduction']),'pregate_target':.50,'pregate_compute_target_met':bool(pre.get('compute_target_met',False)),'local_ba_go':readiness.local_ba_go,'reasons':readiness.reasons(),'implemented_contracts':['one-shot corrected observation','N/H/F mode metadata','no-double-correction BA measurement','Go/No-go receipt'],'not_implemented_as_per_gate':['native ORB-SLAM3 integration','local BA performance experiment','loop closure','IMU','asynchronous mapping queue']}
 (args.output/'readiness.json').write_text(json.dumps(payload,indent=2)+'\n');print(json.dumps(payload,indent=2))
if __name__=='__main__':main()
