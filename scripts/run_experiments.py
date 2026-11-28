#!/usr/bin/env python3
"""Reproduce the implemented experiments into a separate result directory.

No preview, browser, GPU, remote execution, or publication is performed.
The explicit --download option retrieves the official public TUM archives.
"""
from __future__ import annotations
import argparse
import importlib.metadata
import json
import os
from pathlib import Path
import platform
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[1]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--suite', choices=['controlled', 'rgbd', 'all', 'tests'], default='controlled')
    parser.add_argument('--output', type=Path, default=ROOT/'reproduced_results')
    parser.add_argument('--data', type=Path, default=ROOT/'data')
    parser.add_argument('--download', action='store_true')
    args = parser.parse_args()
    output = args.output.resolve()
    output.mkdir(parents=True, exist_ok=True)
    env = dict(os.environ)
    env['PYTHONPATH'] = str(ROOT) + os.pathsep + env.get('PYTHONPATH', '')
    env['OPENBLAS_NUM_THREADS'] = '1'
    env['OMP_NUM_THREADS'] = '1'
    records = []

    def run(label, parameters):
        print(f'Running {label}', flush=True)
        started = time.perf_counter()
        with (output/(label+'_run_log.txt')).open('w') as log:
            result = subprocess.run([sys.executable, *parameters], cwd=ROOT, env=env,
                                    stdout=log, stderr=subprocess.STDOUT, check=False)
        records.append({'label': label, 'arguments': parameters, 'exit_code': result.returncode,
                        'seconds': time.perf_counter()-started})
        (output/'execution_manifest.json').write_text(json.dumps({
            'python': sys.version, 'platform': platform.platform(), 'records': records,
            'dependencies': {name: importlib.metadata.version(name) for name in ['numpy', 'scipy']},
            'scope': 'See README and each frozen protocol; no native ORB-SLAM3 execution',
        }, indent=2)+'\n')
        if result.returncode:
            raise SystemExit(f'{label} failed; read {output/(label+"_run_log.txt")}')

    patterns = ['test_a.py', 'test_b.py', 'test_c.py'] if args.suite == 'controlled' else ['test_*.py']
    for i, pattern in enumerate(patterns):
        run('tests_'+str(i), ['-m', 'unittest', 'discover', '-s', 'tests', '-p', pattern, '-v'])
    if args.suite == 'tests':
        return
    if args.suite in ('controlled', 'all'):
        for direction in ('a', 'b', 'c'):
            run(direction, ['experiments/run_'+direction+'.py', '--output', str(output)])
    if args.suite in ('rgbd', 'all'):
        if args.download:
            run('download_tum', ['scripts/download_tum.py', '--data-root', str(args.data.resolve())])
        required = [args.data/('rgbd_dataset_freiburg1_'+tag)/'subset_manifest.json'
                    for tag in ('xyz', 'rpy', 'desk')]
        if not all(path.is_file() for path in required):
            raise SystemExit('TUM subset missing; rerun with --download or point --data at a prepared data directory')
        for direction in ('a', 'b', 'c'):
            data_option = '--data' if direction == 'b' else '--data-root'
            run('rgbd_'+direction, ['experiments/run_rgbd_'+direction+'.py', '--output', str(output),
                data_option, str(args.data.resolve())])
    print(f'Completed {args.suite}; results: {output}', flush=True)


if __name__ == '__main__':
    main()
