#!/usr/bin/env python3
"""Build a verified source and derived-results release from one committed checkpoint."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path, PurePosixPath
import shutil
import subprocess
import tarfile
import zipfile

from restore_v11_evidence import ROOT, REPOSITORY, github_cli, sha256

TAG = "v0.11.0-alpha.1"
PREFIX = "slam-abc-reliability-" + TAG + "/"
ASSET = "SLAM_ABC_" + TAG
COPIES = {
    "SLAM_ABC_v11_Analysis_KO.md": ASSET + "_Analysis_KO.md",
    "SLAM_ABC_v11_Reproduction_README.md": ASSET + "_Reproduction.md",
    "docs/V11_NEXT_EXPERIMENT_PROTOCOL.md": ASSET + "_Next_Study.md",
}


def git(*args):
    return subprocess.check_output(["git", *args], cwd=ROOT)


def read_json(commit, name):
    return json.loads(git("show", commit + ":" + name))


def check_name(name):
    path = PurePosixPath(name)
    if (path.is_absolute() or ".." in path.parts or "\\" in name
            or any(":" in part for part in path.parts)):
        raise ValueError("Unsafe archive member: " + name)


def add_file(archive, name, incoming, inventory, mode=0o644):
    check_name(name)
    if name in inventory:
        raise ValueError("Duplicate archive member: " + name)
    info = zipfile.ZipInfo(PREFIX + name, date_time=(2026, 11, 30, 0, 0, 0))
    info.create_system = 3
    info.external_attr = (0o100000 | mode) << 16
    info.compress_type = zipfile.ZIP_STORED if name.endswith((".gz", ".zip", ".npz", ".png", ".jpg")) else zipfile.ZIP_DEFLATED
    digest = hashlib.sha256()
    size = 0
    with archive.open(info, "w", force_zip64=True) as target:
        while chunk := incoming.read(1024 * 1024):
            target.write(chunk)
            digest.update(chunk)
            size += len(chunk)
    inventory[name] = dict(bytes=size, sha256=digest.hexdigest())


def verify_zip(path, inventory):
    with zipfile.ZipFile(path) as archive:
        names = archive.namelist()
        if len(names) != len(set(names)) or set(names) != {PREFIX + name for name in inventory}:
            raise ValueError("Archive member inventory differs: " + path.name)
        bad = archive.testzip()
        if bad:
            raise ValueError("Archive CRC error: " + bad)
        for name, item in inventory.items():
            with archive.open(PREFIX + name) as stream:
                if hashlib.file_digest(stream, "sha256").hexdigest() != item["sha256"]:
                    raise ValueError("Archived file hash differs: " + name)


def build(output, commit, ci_run_id):
    commit = git("rev-parse", commit + "^{commit}").decode().strip()
    if git("show", commit + ":VERSION").decode().strip() != TAG[1:]:
        raise ValueError("Source version does not match the release.")
    ci = json.loads(subprocess.check_output(
        [github_cli(), "api", f"repos/{REPOSITORY}/actions/runs/{ci_run_id}"], cwd=ROOT))
    if ci["head_sha"] != commit or ci["status"] != "completed" or ci["conclusion"] != "success":
        raise ValueError("A successful CI run for the exact source commit is required.")
    test = read_json(commit, "results/v11_validity_risk_value/audit/FULL_TEST_RECEIPT.json")
    audit = read_json(commit, "results/v11_validity_risk_value/audit/FINAL_AUDIT.json")
    if (test["status"] != "passed" or test["exit_code"] != 0
            or audit["status"] != "verified" or audit["development_decision"] != "No-go"
            or test["independent_audit_signature"] != audit["sha256"]):
        raise ValueError("Completed verification evidence is inconsistent.")
    historical = ROOT / "release/assets/SLAM_ABC_v0.10.0-alpha.1_Full_Results.zip"
    expected = "ba15b1d6ea5b591cec4ddd286d3c8526d7d30bf976ad7b582f7b347f2ffb248c"
    if sha256(historical) != expected:
        raise ValueError("Historical derived-results archive differs.")
    output.mkdir(parents=True, exist_ok=False)
    source_path = output / (ASSET + "_Source.zip")
    results_path = output / (ASSET + "_Results.zip")
    source_inventory, result_inventory = {}, {}
    print("Building source and result archives from " + commit, flush=True)
    with zipfile.ZipFile(source_path, "w", compresslevel=9) as sources, zipfile.ZipFile(results_path, "w", compresslevel=9) as results:
        process = subprocess.Popen(["git", "archive", "--format=tar", commit], cwd=ROOT,
                                   stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        with tarfile.open(fileobj=process.stdout, mode="r|") as snapshot:
            for member in snapshot:
                if member.isdir():
                    continue
                if not member.isfile():
                    raise ValueError("Non-regular Git archive entry: " + member.name)
                check_name(member.name)
                incoming = snapshot.extractfile(member)
                if member.name.startswith("results/"):
                    add_file(results, member.name, incoming, result_inventory, member.mode)
                else:
                    add_file(sources, member.name, incoming, source_inventory, member.mode)
        error = process.stderr.read()
        if process.wait() != 0:
            raise RuntimeError(error.decode("utf-8", errors="replace"))
        with zipfile.ZipFile(historical) as original:
            for member in original.infolist():
                if member.is_dir() or not member.filename.startswith("results/v10_baselines/"):
                    continue
                check_name(member.filename)
                if member.filename in result_inventory:
                    with original.open(member) as incoming:
                        digest = hashlib.file_digest(incoming, "sha256").hexdigest()
                    if digest != result_inventory[member.filename]["sha256"]:
                        raise ValueError("Committed historical result differs: " + member.filename)
                else:
                    with original.open(member) as incoming:
                        add_file(results, member.filename, incoming, result_inventory)
    print("Checking archive inventories, CRCs and member hashes", flush=True)
    verify_zip(source_path, source_inventory)
    verify_zip(results_path, result_inventory)
    assets = [source_path, results_path]
    for original, name in COPIES.items():
        path = output / name
        path.write_bytes(git("show", commit + ":" + original))
        assets.append(path)
    manifest = dict(
        schema="slam-abc-v11-release-1", tag=TAG, source_commit=commit,
        visibility="private", prerelease=True, evidence_role="development_only",
        development_decision=audit["development_decision"],
        independent_audit_signature=audit["sha256"], full_test_counts=test["junit_counts"],
        ci=dict(run_id=ci_run_id, url=ci["html_url"], conclusion=ci["conclusion"], head_sha=ci["head_sha"]),
        reproduction_requirement="A full authenticated Git clone and original tags are required for frozen-history audits.",
        original_sensor_recordings_included=False,
        historical_results_archive_sha256=expected,
        assets={path.name: dict(bytes=path.stat().st_size, sha256=sha256(path)) for path in assets},
        archive_members={source_path.name: source_inventory, results_path.name: result_inventory},
    )
    manifest_path = output / (ASSET + "_MANIFEST.json")
    manifest_path.write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8", newline="\n")
    assets.append(manifest_path)
    checksums = output / (ASSET + "_SHA256.txt")
    checksums.write_text("".join(sha256(path) + "  " + path.name + "\n" for path in sorted(assets)),
                         encoding="utf-8", newline="\n")
    print(json.dumps(dict(status="verified", source_commit=commit, output=str(output),
          source_files=len(source_inventory), result_files=len(result_inventory),
          assets=[dict(name=path.name, bytes=path.stat().st_size, sha256=sha256(path))
                  for path in [*assets, checksums]]), indent=2), flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--commit", default="HEAD")
    parser.add_argument("--ci-run-id", type=int, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    build(args.output.resolve(), args.commit, args.ci_run_id)


if __name__ == "__main__":
    main()
