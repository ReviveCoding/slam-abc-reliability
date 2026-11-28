#!/usr/bin/env python3
from __future__ import annotations
import hashlib, json
from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from slam_reliability.c_v9 import frozen_receipt, assert_frozen_profiles


def sha(p:Path):return hashlib.sha256(p.read_bytes()).hexdigest()

def main():
 out=ROOT/'results/v9_protocol';out.mkdir(parents=True,exist_ok=True)
 assert_frozen_profiles()
 files=[ROOT/'protocol_v9.json',ROOT/'slam_reliability/c_v9.py',ROOT/'slam_reliability/dataset_v9.py',ROOT/'slam_reliability/local_ba_v9.py']
 payload={'protocol_sha256':sha(ROOT/'protocol_v9.json'),'frozen_profiles':frozen_receipt(),'source_sha256':{str(p.relative_to(ROOT)):sha(p) for p in files},'blind_results_seen':False,'thresholds_mutable_after_freeze':False}
 (out/'frozen_policy_receipt.json').write_text(json.dumps(payload,indent=2)+'\n')
 (out/'source_sha256.txt').write_text('\n'.join(f'{v}  {k}' for k,v in payload['source_sha256'].items())+'\n')
 print(json.dumps(payload,indent=2))
if __name__=='__main__':main()
