from __future__ import annotations

import platform

import pytest

import slam_reliability.contracts.environment as environment


def test_v10_environment_receipt_matches_lock(monkeypatch):
    assert environment.EXPECTED_PYTHON == "3.11.9"
    monkeypatch.setattr(environment, "EXPECTED_PYTHON", platform.python_version())
    monkeypatch.setattr(environment, "_installed_versions", environment._lock_versions)
    for name in environment.THREAD_VARIABLES:
        monkeypatch.setenv(name, "1")
    receipt = environment.assert_v10_environment(require_virtualenv=False)
    assert receipt["python_version"] == platform.python_version()
    assert receipt["packages"] == environment._lock_versions()
    assert receipt["opencv_runtime_version"] == "4.10.0"
    assert len(receipt["lock_sha256"]) == 64
    assert len(receipt["sha256"]) == 64


def test_v10_environment_rejects_package_mismatch(monkeypatch):
    actual = environment._lock_versions()
    monkeypatch.setattr(
        environment,
        "_installed_versions",
        lambda: {**actual, "opencv-contrib-python": "4.13.0.92"},
    )
    monkeypatch.setattr(environment, "EXPECTED_PYTHON", platform.python_version())
    with pytest.raises(RuntimeError, match="opencv-contrib-python"):
        environment.assert_v10_environment(
            require_virtualenv=False,
            require_threads=False,
        )


def test_v10_environment_rejects_wrong_virtualenv_name(monkeypatch, tmp_path):
    monkeypatch.setattr(environment, "EXPECTED_PYTHON", platform.python_version())
    monkeypatch.setattr(environment, "_installed_versions", environment._lock_versions)
    monkeypatch.setattr(environment.sys, "base_prefix", str(tmp_path / "base"))
    monkeypatch.setattr(environment.sys, "prefix", str(tmp_path / "wrong-env"))
    with pytest.raises(RuntimeError, match="wrong-env"):
        environment.assert_v10_environment(
            require_virtualenv=True,
            require_threads=False,
        )


def test_v10_environment_rejects_unpinned_threads(monkeypatch):
    monkeypatch.setattr(environment, "EXPECTED_PYTHON", platform.python_version())
    monkeypatch.setattr(environment, "_installed_versions", environment._lock_versions)
    for name in environment.THREAD_VARIABLES:
        monkeypatch.delenv(name, raising=False)
    with pytest.raises(RuntimeError, match="OPENBLAS_NUM_THREADS"):
        environment.assert_v10_environment(
            require_virtualenv=False,
            require_threads=True,
        )
