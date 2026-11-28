from __future__ import annotations
import concurrent.futures, json, os, shutil, sys, time
from pathlib import Path

REPO=Path(__file__).resolve().parents[1]
MANIFEST=REPO/'results'/'v10_baselines'/'split'/'manifest.json'
TMP=Path.home()/'Project11_External_Staging'/'SLAM_ABC_v10'/'calibration_parts'
for k in ('OPENBLAS_NUM_THREADS','OMP_NUM_THREADS','MKL_NUM_THREADS'):
    os.environ[k]='1'
sys.path.insert(0,str(REPO))
from slam_reliability.contracts.environment import assert_v10_environment


def worker(record):
    import os,sys,time
    from pathlib import Path
    for k in ('OPENBLAS_NUM_THREADS','OMP_NUM_THREADS','MKL_NUM_THREADS'): os.environ[k]='1'
    sys.path.insert(0,str(REPO))
    from slam_reliability.evaluation.calibration import grid
    from slam_reliability.evaluation.matrix import sparse_matrix
    start=time.time(); key=record['canonical_id']
    raw=sparse_matrix([record],grid(),controls=False)
    path=TMP/(key+'.pkl'); raw.to_pickle(path)
    return {'canonical_id':key,'rows':len(raw),'path':str(path),'seconds':time.time()-start}

if __name__=='__main__':
    assert_v10_environment()
    import pandas as pd
    from slam_reliability.contracts.dataset import read_split
    from slam_reliability.evaluation.artifacts import bundle,manifest,write_json
    from slam_reliability.evaluation.calibration import grid,registry,score
    from slam_reliability.evaluation.metrics import aggregate
    if TMP.exists(): shutil.rmtree(TMP)
    TMP.mkdir(parents=True)
    split,records=read_split(MANIFEST,'calibration')
    start=time.time(); receipts=[]
    with concurrent.futures.ProcessPoolExecutor(max_workers=4) as ex:
        futures={ex.submit(worker,r):r['canonical_id'] for r in records}
        for fut in concurrent.futures.as_completed(futures):
            row=fut.result(); receipts.append(row); print(json.dumps(row),flush=True)
    raw=pd.concat([pd.read_pickle(r['path']) for r in sorted(receipts,key=lambda x:x['canonical_id'])],ignore_index=True)
    candidates=grid()
    _,record,_=aggregate(raw)
    folder=REPO/'results'/'v10_baselines'/'calibration'
    if folder.exists(): shutil.rmtree(folder)
    with bundle(folder) as stage:
        raw.to_csv(stage/'pair_rows.csv',index=False,lineterminator='\n')
        score(record,candidates).to_csv(stage/'CALIBRATION_RESULTS.csv',index=False,lineterminator='\n')
        write_json(stage/'BASELINE_REGISTRY.json',registry())
        write_json(stage/'calibration.json',manifest(stage,split_sha256=split,role='calibration',records=sorted(r['canonical_id'] for r in records),parallel_workers=4,grid_candidates=len(candidates),worker_receipts=sorted(receipts,key=lambda x:x['canonical_id'])))
    (REPO/'results'/'v10_baselines'/'data'/'CALIBRATION_EXECUTION_RECEIPT.json').write_text(json.dumps({'split_sha256':split,'grid_candidates':len(candidates),'records':sorted(receipts,key=lambda x:x['canonical_id']),'elapsed_seconds':time.time()-start},indent=2)+'\n',encoding='utf-8')
    print(json.dumps({'split_sha256':split,'records':len(records),'grid_candidates':len(candidates),'raw_rows':len(raw),'elapsed_seconds':time.time()-start,'folder':str(folder)},indent=2))
