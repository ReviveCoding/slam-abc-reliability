#!/usr/bin/env python3
"""Create a portable v11 environment and verify its historical evidence."""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import platform
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
EXPECTED_VERSION = "3.11.9"
THREADS = (
    "OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS", "MKL_NUM_THREADS",
    "BLIS_NUM_THREADS", "VECLIB_MAXIMUM_THREADS", "NUMEXPR_NUM_THREADS",
    "GOTO_NUM_THREADS",
)
HISTORICAL_COMMIT = "acd8693c4925bb2584985db0ff2fb978f673a9b4"
OFFLINE_ARCHIVES = (
    "SLAM_ABC_v0.9.0-alpha.2_Reproducibility_Bundle.zip",
    "SLAM_ABC_v0.10.0-alpha.1_Full_Results.zip",
)
PROBE = (
    "import json,platform,sys; "
    "print(json.dumps(dict(implementation=platform.python_implementation(),"
    "version=platform.python_version(),prefix=sys.prefix,"
    "base_prefix=sys.base_prefix,executable=sys.executable)))"
)


def require_interpreter():
    if platform.python_implementation() != "CPython" or platform.python_version() != EXPECTED_VERSION:
        raise RuntimeError("Run this script with CPython 3.11.9 before creating the environment.")


def validate_venv_identity(observed, environment, base):
    if observed.get("implementation") != "CPython" or observed.get("version") != EXPECTED_VERSION:
        raise RuntimeError("Existing environment does not use CPython 3.11.9.")
    prefix = Path(observed["prefix"]).resolve()
    base_prefix = Path(observed["base_prefix"]).resolve()
    executable = Path(observed["executable"]).resolve()
    if (prefix != environment.resolve() or prefix.name != ".venv-v10"
            or prefix == base_prefix or not executable.is_relative_to(prefix)):
        raise RuntimeError("Existing environment has an incompatible location or identity.")
    if base_prefix != base.resolve():
        raise RuntimeError(
            "Existing environment refers to a different base interpreter. "
            "Preserve it separately and recreate .venv-v10 with the intended interpreter."
        )


def workspace_git_environment(environment, root):
    """Trust only the selected workspace in this process tree, not global Git."""
    scoped = dict(environment)
    raw_count = scoped.get("GIT_CONFIG_COUNT", "0")
    try:
        count = int(raw_count)
    except (TypeError, ValueError) as error:
        raise RuntimeError("Invalid inherited Git configuration count.") from error
    if count < 0 or str(count) != raw_count:
        raise RuntimeError("Invalid inherited Git configuration count.")
    for index in range(count):
        if (f"GIT_CONFIG_KEY_{index}" not in scoped
                or f"GIT_CONFIG_VALUE_{index}" not in scoped):
            raise RuntimeError("Incomplete inherited Git process configuration.")
    scoped[f"GIT_CONFIG_KEY_{count}"] = "safe.directory"
    scoped[f"GIT_CONFIG_VALUE_{count}"] = Path(root).resolve().as_posix()
    scoped["GIT_CONFIG_COUNT"] = str(count + 1)
    return scoped


def command(arguments, root, environment, *, capture=False):
    return subprocess.run(
        [str(value) for value in arguments], cwd=root, env=environment,
        check=True, text=True, encoding="utf-8", capture_output=capture,
    )


def setup(root=ROOT, wheelhouse=None):
    require_interpreter()
    root = Path(root).resolve(strict=True)
    if not (root / ".git").exists():
        raise RuntimeError("A full Git checkout is required; a source ZIP is insufficient.")
    required = (
        "requirements-v10-lock.txt", "scripts/restore_v11_evidence.py",
        "scripts/check_v10_environment.py",
    )
    if any(not (root / name).is_file() for name in required):
        raise RuntimeError("Workspace is missing required setup inputs.")
    environment = workspace_git_environment(os.environ, root)
    environment.update({name: "1" for name in THREADS})
    environment.update(PYTHONDONTWRITEBYTECODE="1", PYTHONUTF8="1",
                       PIP_DISABLE_PIP_VERSION_CHECK="1")
    shallow = command(["git", "rev-parse", "--is-shallow-repository"], root,
                      environment, capture=True).stdout.strip()
    if shallow != "false":
        raise RuntimeError("Fetch the complete Git history before setup.")
    command(["git", "cat-file", "-e", HISTORICAL_COMMIT + "^{commit}"],
            root, environment, capture=True)
    offline = wheelhouse is not None
    if offline:
        wheelhouse = Path(wheelhouse).resolve(strict=True)
        if not wheelhouse.is_dir() or not any(wheelhouse.glob("*.whl")):
            raise RuntimeError("Offline wheelhouse is missing or empty.")
        if any(not (root / "release/assets" / name).is_file() for name in OFFLINE_ARCHIVES):
            raise RuntimeError("Offline setup requires the original alpha.2 and v10 release archives.")
    venv = root / ".venv-v10"
    python = venv / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
    if venv.exists():
        if (venv.is_symlink() or venv.resolve().parent != root
                or not venv.is_dir() or not python.is_file()):
            raise RuntimeError("Existing .venv-v10 is incomplete; preserve it before recreating it.")
    else:
        command([sys.executable, "-m", "venv", venv], root, environment)
    observed = json.loads(command([python, "-I", "-c", PROBE], root,
                                  environment, capture=True).stdout)
    validate_venv_identity(observed, venv, Path(sys.base_prefix))
    install = [python, "-m", "pip", "install", "--no-input", "--only-binary=:all:"]
    if offline:
        install.extend(["--no-index", "--find-links", wheelhouse])
    install.extend(["-r", root / "requirements-v10-lock.txt"])
    command(install, root, environment)
    command([python, root / "scripts/restore_v11_evidence.py"], root, environment)
    command([python, root / "scripts/check_v10_environment.py"], root, environment)
    return {
        "status": "verified", "root": str(root), "python": str(python),
        "python_version": EXPECTED_VERSION, "offline_install": offline,
        "performance_experiments_executed": False,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=ROOT)
    parser.add_argument("--wheelhouse", type=Path,
                        help="Install offline from this wheel directory.")
    args = parser.parse_args()
    print(json.dumps(setup(args.root, args.wheelhouse), indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
