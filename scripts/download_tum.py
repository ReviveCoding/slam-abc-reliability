#!/usr/bin/env python3
"""Download official TUM RGB-D archives and extract a fixed pilot subset.

Raw third-party data are kept outside the deliverable archive. Recorded SHA256
is a content identity, not an independently published upstream authenticity hash.
"""
from __future__ import annotations
import argparse
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
from pathlib import Path
import tarfile
import time
import urllib.request

ROOT = Path(__file__).resolve().parents[1]
SEQUENCES = ['xyz', 'rpy', 'desk']
BASE = 'https://cvg.cit.tum.de/rgbd/dataset/freiburg1/'


def prepare(name: str, data_root: Path, max_frames=240, stride=3):
    full = 'rgbd_dataset_freiburg1_' + name
    url = BASE + full + '.tgz'
    archive = data_root / (full + '.tgz')
    data_root.mkdir(parents=True, exist_ok=True)
    t0 = time.perf_counter()
    if not archive.is_file():
        temporary = archive.with_suffix('.part')
        with urllib.request.urlopen(url, timeout=60) as response, temporary.open('wb') as out:
            expected = int(response.headers.get('Content-Length', '0'))
            size = 0
            while True:
                chunk = response.read(1024 * 1024)
                if not chunk:
                    break
                out.write(chunk)
                size += len(chunk)
                if size > 750 * 1024 * 1024:
                    raise RuntimeError('Archive exceeded per-sequence 750 MiB cap')
            if expected and size != expected:
                raise RuntimeError('Incomplete download')
        temporary.replace(archive)
    digest = hashlib.file_digest(archive.open('rb'), 'sha256').hexdigest()
    selected_files = []
    with tarfile.open(archive, 'r:gz') as tar:
        members = tar.getmembers()
        metadata = {}
        for filename in ['rgb.txt', 'depth.txt', 'groundtruth.txt']:
            member = next(m for m in members if m.name == full + '/' + filename)
            content = tar.extractfile(member).read()
            metadata[filename] = content.decode()
            destination = data_root / full / filename
            destination.parent.mkdir(parents=True, exist_ok=True)
            destination.write_bytes(content)
        def entries(text):
            return [(float(p[0]), p[1]) for line in text.splitlines()
                    if line.strip() and not line.startswith('#')
                    for p in [line.split()]]
        rgb = entries(metadata['rgb.txt'])[::stride][:max_frames]
        depths = entries(metadata['depth.txt'])
        pairs = []
        for timestamp, path in rgb:
            depth_time, depth_path = min(depths, key=lambda row: abs(row[0]-timestamp))
            if abs(depth_time-timestamp) <= 0.02:
                pairs.append({'timestamp':timestamp, 'rgb':path,
                              'depth_timestamp':depth_time, 'depth':depth_path})
        wanted = {full + '/' + row[key] for row in pairs for key in ['rgb','depth']}
        for member in members:
            if member.name not in wanted:
                continue
            target = (data_root / member.name).resolve()
            if not target.is_relative_to(data_root.resolve()) or not member.isfile():
                raise RuntimeError('Unsafe selected archive member')
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(tar.extractfile(member).read())
            selected_files.append({'path':str(target.relative_to(data_root)),
                                   'sha256':hashlib.sha256(target.read_bytes()).hexdigest()})
    manifest = {
        'sequence':full, 'url':url, 'archive_sha256':digest,
        'archive_bytes':archive.stat().st_size,
        'provenance':'Official real Kinect RGB-D recording, TUM benchmark',
        'max_frames':max_frames, 'rgb_stride':stride,
        'association_tolerance_seconds':0.02,
        'pairs':pairs, 'selected_files':selected_files,
        'download_and_prepare_seconds':time.perf_counter()-t0,
        'upstream_documentation':'https://cvg.cit.tum.de/data/datasets/rgbd-dataset/file_formats',
    }
    (data_root/full/'subset_manifest.json').write_text(json.dumps(manifest, indent=2))
    print(json.dumps({'sequence':full,'pairs':len(pairs),'archive_bytes':archive.stat().st_size,
                      'sha256':digest,'seconds':round(time.perf_counter()-t0,2)}),flush=True)
    return manifest


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--data-root',type=Path,default=ROOT/'data')
    parser.add_argument('--max-frames',type=int,default=240)
    args=parser.parse_args()
    with ThreadPoolExecutor(max_workers=3) as pool:
        list(pool.map(lambda x:prepare(x,args.data_root,args.max_frames),SEQUENCES))


if __name__=='__main__': main()
