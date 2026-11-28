"""Publish complete bundles in a single rename. Freeze and calibration are write-once."""
from contextlib import contextmanager
import json
import sys
from pathlib import Path
from shutil import rmtree
from uuid import uuid4

from ..contracts.dataset import signed, verified
from ..dataset_v9 import sha256_file

ROOT = Path(__file__).resolve().parents[2]
OUTPUT = ROOT / "results/v10_baselines"


def peak_rss_bytes():
    """Process high-water mark at export, including shared inputs and reporting."""
    if sys.platform != "win32":
        from resource import RUSAGE_SELF, getrusage
        rss = getrusage(RUSAGE_SELF).ru_maxrss
        return int(rss if sys.platform == "darwin" else rss * 1024)
    import ctypes
    from ctypes import wintypes

    class Counters(ctypes.Structure):
        _fields_ = [("cb", wintypes.DWORD), ("faults", wintypes.DWORD),
                    ("peak_working_set", ctypes.c_size_t), ("working_set", ctypes.c_size_t),
                    ("pool_and_pagefile", ctypes.c_size_t * 6)]

    counters = Counters()
    counters.cb = ctypes.sizeof(counters)
    handle = wintypes.HANDLE(-1)  # GetCurrentProcess pseudo-handle.
    if not ctypes.windll.psapi.GetProcessMemoryInfo(handle, ctypes.byref(counters), counters.cb):
        raise ctypes.WinError()
    return counters.peak_working_set


def write_json(path, value):
    path.write_text(json.dumps(value, indent=2, sort_keys=True, allow_nan=False) + "\n",
                    encoding="utf-8", newline="\n")


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


@contextmanager
def staging(parent):
    # Inherit the destination ACL. Windows tempfile creates user-private ACLs
    # that would follow a published file through rename.
    stage = parent / (".stage-" + uuid4().hex)
    stage.mkdir()
    try:
        yield stage
    finally:
        if stage.exists():
            rmtree(stage)


@contextmanager
def bundle(destination):
    destination = Path(destination)
    destination.parent.mkdir(parents=True, exist_ok=True)
    if destination.exists():
        raise FileExistsError(f"bundle already exists: {destination}")
    with staging(destination.parent) as stage:
        yield stage
        stage.rename(destination)


def manifest(folder, **details):
    return signed({**details, "files": {p.name: sha256_file(p) for p in sorted(folder.iterdir()) if p.is_file()}})


def read_receipt(folder, name):
    payload = read_json(folder / name)
    verified(payload)
    for filename, value in payload["files"].items():
        if Path(filename).name != filename or sha256_file(folder / filename) != value:
            raise ValueError(f"artifact hash mismatch: {filename}")
    return payload
