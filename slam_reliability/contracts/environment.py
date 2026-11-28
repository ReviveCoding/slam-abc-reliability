"""Fail-closed runtime contract for frozen SLAM-ABC v10 evidence."""
from __future__ import annotations

import hashlib
import json
import os
import platform
import sys
from importlib import metadata
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
LOCK_FILE = ROOT / "requirements-v10-lock.txt"
EXPECTED_PYTHON = "3.11.9"
THREAD_VARIABLES = ("OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS", "MKL_NUM_THREADS")


def _lock_versions() -> dict[str, str]:
    versions: dict[str, str] = {}
    for line in LOCK_FILE.read_text(encoding="utf-8").splitlines():
        value = line.strip()
        if not value or value.startswith("#"):
            continue
        name, version = value.split("==", 1)
        versions[name.lower()] = version
    return versions


def _installed_versions() -> dict[str, str]:
    values = {
        "numpy": metadata.version("numpy"),
        "scipy": metadata.version("scipy"),
        "opencv-contrib-python": metadata.version("opencv-contrib-python"),
        "pandas": metadata.version("pandas"),
        "scikit-learn": metadata.version("scikit-learn"),
        "matplotlib": metadata.version("matplotlib"),
        "open3d": metadata.version("open3d"),
        "pytest": metadata.version("pytest"),
    }
    return values


def _canonical_hash(payload: dict) -> str:
    canonical = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()
    return hashlib.sha256(canonical).hexdigest()


def environment_receipt() -> dict:
    import cv2

    lock_bytes = LOCK_FILE.read_bytes()
    payload = {
        "schema": "slam-abc-v10-environment-1",
        "python_executable": str(Path(sys.executable).resolve()),
        "python_version": platform.python_version(),
        "python_implementation": platform.python_implementation(),
        "packages": _installed_versions(),
        "opencv_runtime_version": cv2.__version__,
        "lock_sha256": hashlib.sha256(lock_bytes).hexdigest(),
        "thread_variables": {name: os.environ.get(name) for name in THREAD_VARIABLES},
        "virtual_environment": sys.prefix != sys.base_prefix,
        "virtual_environment_name": Path(sys.prefix).name,
        "platform": platform.platform(),
    }
    payload["sha256"] = _canonical_hash(payload)
    return payload


def assert_v10_environment(*, require_virtualenv: bool = True, require_threads: bool = True) -> dict:
    receipt = environment_receipt()
    errors: list[str] = []
    if receipt["python_implementation"] != "CPython":
        errors.append(f"python implementation {receipt['python_implementation']} != CPython")
    if receipt["python_version"] != EXPECTED_PYTHON:
        errors.append(f"python {receipt['python_version']} != {EXPECTED_PYTHON}")
    expected = _lock_versions()
    for name, version in expected.items():
        actual = receipt["packages"].get(name)
        if actual != version:
            errors.append(f"{name} {actual} != {version}")
    if require_virtualenv:
        if not receipt["virtual_environment"]:
            errors.append("v10 execution requires an isolated virtual environment")
        elif receipt["virtual_environment_name"] != ".venv-v10":
            errors.append(
                f"virtual environment {receipt['virtual_environment_name']} != .venv-v10"
            )
    if require_threads:
        for name, value in receipt["thread_variables"].items():
            if value != "1":
                errors.append(f"{name} must equal 1, got {value!r}")
    if errors:
        raise RuntimeError("v10 environment mismatch: " + "; ".join(errors))
    return receipt
