"""Build, verify, and restore the local SLAM-ABC portable workspace."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import shutil
import subprocess
import sys
import tempfile
import time

REPOSITORY = "https://github.com/ReviveCoding/slam-abc-reliability.git"


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def safe_path(root, name):
    path = PurePosixPath(name)
    if (not name or path.is_absolute() or "\\" in name or
            any(part in ("", ".", "..") or ":" in part for part in name.split("/"))):
        raise ValueError("Unsafe manifest path: " + name)
    destination = root.joinpath(*path.parts)
    if not destination.resolve().is_relative_to(root.resolve()):
        raise ValueError("Manifest path escapes workspace: " + name)
    return destination


def trust_repository(environment, repository):
    count = int(environment.get("GIT_CONFIG_COUNT", "0"))
    environment["GIT_CONFIG_KEY_" + str(count)] = "safe.directory"
    environment["GIT_CONFIG_VALUE_" + str(count)] = Path(repository).resolve().as_posix()
    environment["GIT_CONFIG_COUNT"] = str(count + 1)


def runtime(root, extra_repositories=()):
    python = root / "environment/python311/python.exe"
    git = root / "environment/git/cmd/git.exe"
    if not python.is_file() or not git.is_file():
        raise ValueError("Bundled Windows x64 Python and Git are required.")
    environment = dict(os.environ)
    environment.pop("PYTHONHOME", None)
    environment.pop("PYTHONPATH", None)
    environment["PATH"] = str(git.parent) + os.pathsep + str(python.parent) + os.pathsep + environment.get("PATH", "")
    environment.update(PYTHONDONTWRITEBYTECODE="1", PYTHONUTF8="1")
    for name in ("OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS", "MKL_NUM_THREADS",
                 "BLIS_NUM_THREADS", "VECLIB_MAXIMUM_THREADS", "NUMEXPR_NUM_THREADS",
                 "GOTO_NUM_THREADS"):
        environment[name] = "1"
    for repository in (root / "slam-abc-reliability", *extra_repositories):
        trust_repository(environment, repository)
    return python, git, environment


def call(args, environment, **kwargs):
    return subprocess.run([str(x) for x in args], env=environment, check=True, **kwargs)


def manifest_path(root):
    return root / "verification/WORKSPACE_MANIFEST.json"


def build(root):
    """Seal durable source, evidence, original archives, runtimes, and dependencies."""
    repo = root / "slam-abc-reliability"
    python, git, environment = runtime(root)
    head = subprocess.check_output([str(git), "-C", str(repo), "rev-parse", "HEAD"], env=environment, text=True).strip()
    dirty = subprocess.check_output([str(git), "-C", str(repo), "status", "--porcelain"], env=environment, text=True).strip()
    if dirty:
        raise ValueError("Commit or preserve outstanding repository changes before sealing.")
    bundle_heads = subprocess.check_output([str(git), "bundle", "list-heads",
        str(root / "backup/slam-abc-reliability.bundle")], env=environment, text=True)
    bundled = {line.split()[1]: line.split()[0] for line in bundle_heads.splitlines()}
    refs = subprocess.check_output([str(git), "-C", str(repo), "for-each-ref",
        "--format=%(objectname) %(refname)", "refs/heads", "refs/tags"], env=environment, text=True)
    if any(bundled.get(line.split()[1]) != line.split()[0] for line in refs.splitlines()):
        raise ValueError("Git bundle does not preserve the current branch and tag refs.")
    if bundled.get("refs/heads/main") != head:
        raise ValueError("Workspace HEAD must equal the bundled main branch.")
    files = []
    excluded_top = {"verification", "restore-check"}
    excluded_parts = {".git", ".venv", ".venv-v10", ".pytest_cache", "__pycache__", ".tmp"}
    for directory, dirs, names in os.walk(root, followlinks=False):
        here = Path(directory)
        dirs[:] = sorted(n for n in dirs if n not in excluded_parts and not (here == root and n in excluded_top))
        for n in dirs:
            entry = here / n
            if entry.is_symlink() or getattr(entry.lstat(), "st_file_attributes", 0) & 1024:
                raise ValueError("Linked directory in durable workspace: " + str(entry))
        for name in sorted(names):
            path = here / name
            if path.is_symlink():
                raise ValueError("Linked file in durable workspace: " + str(path))
            relative = path.relative_to(root).as_posix()
            files.append({"path": relative, "bytes": path.stat().st_size, "sha256": digest(path)})
    document = {"schema": "slam-abc-portable-workspace-1", "commit": head,
                "created_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                "platform": "Windows x64", "python": "3.11.9",
                "files": files, "excluded_runtime_state": sorted(excluded_parts),
                "excluded_workspace_folders": sorted(excluded_top)}
    manifest_path(root).parent.mkdir(exist_ok=True)
    manifest_path(root).write_text(json.dumps(document, indent=2) + "\n", encoding="utf-8")
    checksums = root / "verification/SHA256SUMS.txt"
    checksums.write_text(digest(manifest_path(root)) + "  verification/WORKSPACE_MANIFEST.json\n",
                        encoding="utf-8", newline="\n")
    return {"status": "sealed", "commit": head, "files": len(files), "bytes": sum(x["bytes"] for x in files),
            "manifest_sha256": digest(manifest_path(root))}


def load_manifest(root):
    checksum = (root / "verification/SHA256SUMS.txt").read_text(encoding="utf-8").strip().split()
    if len(checksum) != 2 or checksum[1] != "verification/WORKSPACE_MANIFEST.json":
        raise ValueError("Invalid workspace checksum record.")
    if digest(manifest_path(root)) != checksum[0]:
        raise ValueError("Workspace manifest checksum differs.")
    manifest = json.loads(manifest_path(root).read_text(encoding="utf-8"))
    if manifest["schema"] != "slam-abc-portable-workspace-1":
        raise ValueError("Unknown workspace manifest schema.")
    seen = set()
    for row in manifest["files"]:
        if row["path"] in seen:
            raise ValueError("Duplicate workspace member.")
        seen.add(row["path"])
        safe_path(root, row["path"])
    return manifest


def verify(root):
    manifest = load_manifest(root)
    total = 0
    last = time.monotonic()
    for index, row in enumerate(manifest["files"], 1):
        path = safe_path(root, row["path"])
        if not path.is_file() or path.stat().st_size != row["bytes"] or digest(path) != row["sha256"]:
            raise ValueError("Workspace file differs: " + row["path"])
        total += row["bytes"]
        if time.monotonic() - last > 20:
            print("Verified", index, "files", flush=True)
            last = time.monotonic()
    _, git, environment = runtime(root)
    repo = root / "slam-abc-reliability"
    head = subprocess.check_output([str(git), "-C", str(repo), "rev-parse", "HEAD"], env=environment, text=True).strip()
    shallow = subprocess.check_output([str(git), "-C", str(repo), "rev-parse", "--is-shallow-repository"], env=environment, text=True).strip()
    if head != manifest["commit"] or shallow != "false":
        raise ValueError("Working repository HEAD or full-history state differs.")
    return {"status": "verified", "commit": manifest["commit"], "files": len(manifest["files"]),
            "bytes": total, "manifest_sha256": digest(manifest_path(root))}


def restore(root, destination, checks):
    """Restore a checkout and retain a separate receipt for every valid attempt."""
    root = root.resolve()
    manifest = load_manifest(root)
    destination = destination.resolve()
    if destination.exists():
        raise ValueError("Restore destination must not already exist.")
    if destination == root or destination in root.parents:
        raise ValueError("Restore destination cannot replace the workspace.")
    runs = root / "verification/restore-runs"
    runs.mkdir(exist_ok=True)
    logdir = Path(tempfile.mkdtemp(
        prefix=time.strftime("%Y%m%dT%H%M%SZ-", time.gmtime()), dir=runs))
    receipt_path = logdir / "receipt.json"
    result = {
        "schema": "slam-abc-restore-run-1", "status": "running",
        "commit": manifest["commit"], "destination": str(destination),
        "checks_requested": checks, "full_tests_and_audits": False,
        "source": "local_git_bundle_and_offline_wheels",
        "data_root": str(root / "data/SLAM_ABC_v10"),
        "started_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "receipt_path": str(receipt_path), "log_directory": str(logdir),
        "stage": "restore-inputs", "completed_steps": [], "logs": {},
    }

    def save_receipt():
        receipt_path.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")

    def run(label, args, **kwargs):
        result["stage"] = label
        log_path = logdir / (label + ".log")
        result["logs"][label] = str(log_path)
        save_receipt()
        print("Running", label, flush=True)
        with log_path.open("x", encoding="utf-8") as log:
            call(args, environment, stdout=log, stderr=subprocess.STDOUT, **kwargs)
        result["completed_steps"].append(label)

    save_receipt()
    print("Recovery receipt:", receipt_path, flush=True)
    try:
        inventory = {row["path"]: row for row in manifest["files"]}
        required = ["backup/slam-abc-reliability.bundle", "environment/python311/python.exe",
                    "environment/git/cmd/git.exe"]
        required += [name for name in inventory if name.startswith((
            "backup/evidence/", "environment/wheelhouse/", "environment/python311/", "environment/git/"))]
        evidence = {name for name in inventory if name.startswith("backup/evidence/")}
        if any(PurePosixPath(name).parent.as_posix() != "backup/evidence" for name in evidence):
            raise ValueError("Nested recovery evidence is not supported.")
        actual_evidence = {path.relative_to(root).as_posix() for path in (root / "backup/evidence").iterdir()}
        if actual_evidence != evidence:
            raise ValueError("Recovery evidence inventory differs.")
        for name in required:
            row = inventory.get(name)
            path = safe_path(root, name)
            if row is None or not path.is_file() or path.stat().st_size != row["bytes"] or digest(path) != row["sha256"]:
                raise ValueError("Restore input differs: " + name)
        python, git, environment = runtime(root, (destination,))
        with tempfile.TemporaryDirectory(prefix="bundle-check-", dir=logdir) as temporary:
            trust_repository(environment, temporary)
            run("git-init", [git, "init", "--bare", temporary])
            run("bundle-verify", [git, "-C", temporary, "bundle", "verify",
                                 root / "backup/slam-abc-reliability.bundle"])
        run("clone", [git, "clone", "--branch", "main",
                      root / "backup/slam-abc-reliability.bundle", destination])
        result["stage"] = "restored-head"
        save_receipt()
        head = subprocess.check_output([str(git), "-C", str(destination), "rev-parse", "HEAD"],
                                       env=environment, text=True).strip()
        if head != manifest["commit"]:
            raise ValueError("Restored HEAD differs from portable manifest.")
        run("remote", [git, "-C", destination, "remote", "set-url", "origin", REPOSITORY])
        result["stage"] = "restore-evidence"
        save_receipt()
        assets = destination / "release/assets"
        for name in sorted(evidence):
            source = safe_path(root, name)
            target = assets / source.name
            if target.exists():
                if digest(target) != digest(source):
                    raise ValueError("Restored evidence conflicts with Git: " + source.name)
            else:
                shutil.copy2(source, target)
        run("setup", [python, destination / "scripts/setup_v11_workspace.py", "--root", destination,
                      "--wheelhouse", root / "environment/wheelhouse"])
        restored_python = destination / ".venv-v10/Scripts/python.exe"
        if checks:
            commands = [
                ("environment", [restored_python, "scripts/check_v10_environment.py"]),
                ("reports", [restored_python, "scripts/verify_report_artifacts.py"]),
                ("tests", [restored_python, "-m", "pytest", "-p", "no:cacheprovider", "-q",
                           "--junitxml=" + str(logdir / "tests.xml")]),
                ("upstream-audit", [restored_python, "scripts/audit_v11_phase2.py"]),
                ("latest-audit", [restored_python, "scripts/audit_v11_heads.py"]),
            ]
            for label, args in commands:
                run(label, args, cwd=destination)
            run("working-tree", [git, "-C", destination, "diff", "--exit-code"])
    except Exception as error:
        result.update(status="failed", error_type=type(error).__name__, error=str(error),
                      completed_utc=time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()))
        save_receipt()
        raise
    result.update(status="restored_and_verified" if checks else "restored",
                  stage="complete", full_tests_and_audits=checks,
                  completed_utc=time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()))
    save_receipt()
    return result


def main():
    filename = Path(__file__).name
    default = "restore" if filename == "RESTORE_WORKSPACE.py" else "verify"
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("build", "verify", "restore"), nargs="?", default=default)
    default_root = Path(__file__).resolve().parent
    if default_root.name == "scripts":
        default_root = default_root.parent.parent
    parser.add_argument("--workspace-root", type=Path, default=default_root)
    parser.add_argument("--destination", type=Path)
    parser.add_argument("--checks", action="store_true", help="Verify report artifacts and run the full suite and both independent audits after restore.")
    args = parser.parse_args()
    root = args.workspace_root.resolve()
    if args.command == "build":
        result = build(root)
    elif args.command == "verify":
        result = verify(root)
    else:
        if args.destination is None:
            parser.error("--destination is required for restore")
        result = restore(root, args.destination, args.checks)
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
