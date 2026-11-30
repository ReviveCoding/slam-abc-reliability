"""Verify the exact administrative changes used to publish the v11 checkpoint."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
import tomllib

FROZEN_TAG = "v0.10.0-alpha.1"
FROZEN_COMMIT = "7ddbc1d8b0fb96c6739591c1ffdd60dcb78168d5"
PREPARATION_PARENT = "acd8693c4925bb2584985db0ff2fb978f673a9b4"
RELEASE_VERSION = "0.11.0-alpha.1"
PACKAGE_VERSION = "0.11.0a1"
PUBLICATION_MANIFEST = "release/v0.11.0-alpha.1/PUBLICATION_CHANGES.json"
PUBLICATION_MANIFEST_SHA256 = "2f0c439fc9f5873213028583c64cec4b911ac32f414b7aa26ae471b51a314f8a"
PUBLICATION_PATHS = frozenset({
    "VERSION",
    "pyproject.toml",
    "CITATION.cff",
    "README.md",
    ".github/workflows/ci.yml",
    "scripts/private_release_audit.py",
    "slam_reliability/__init__.py",
})


def require(condition, message):
    if not condition:
        raise ValueError(message)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def metadata_semantics(name, before, after):
    """Keep package identity updates separate from dependencies and implementation."""
    if name == "VERSION":
        require(after == (RELEASE_VERSION + "\n").encode(), "release version differs")
    elif name == "pyproject.toml":
        baseline = tomllib.loads(before.decode("utf-8"))
        current = tomllib.loads(after.decode("utf-8"))
        project = current.get("project", {})
        require(project.get("version") == PACKAGE_VERSION, "package version differs")
        description = project.get("description")
        require(isinstance(description, str) and bool(description.strip()), "missing package description")
        baseline["project"].update(version=PACKAGE_VERSION, description=description)
        require(current == baseline, "non-publication package field changed")
    elif name == "slam_reliability/__init__.py":
        old = b'__version__ = "0.10.0a1"'
        new = b'__version__ = "0.11.0a1"'
        require(before.count(old) == 1 and after == before.replace(old, new),
                "package initializer changed beyond version")
    elif name == "CITATION.cff":
        fields = ("version:", "date-released:", "repository-code:")
        old_lines = before.decode("utf-8").splitlines()
        new_lines = after.decode("utf-8").splitlines()
        require([line for line in old_lines if not line.startswith(fields)] ==
                [line for line in new_lines if not line.startswith(fields)],
                "citation changed beyond release identity")
        expected = {
            "version:": RELEASE_VERSION,
            "date-released:": "2026-11-30",
            "repository-code:": "https://github.com/ReviveCoding/slam-abc-reliability",
        }
        for field, value in expected.items():
            lines = [line[len(field):].strip().strip('"').strip("'")
                     for line in new_lines if line.startswith(field)]
            require(lines == [value], "citation release field differs: " + field)


def verify_publication(root: Path, read_git, *, include_maintenance=False):
    """Require the reviewed manifest and exact baseline, parent and published bytes."""
    maintenance = None
    if include_maintenance:
        from .maintenance import MAINTENANCE_PATHS, PUBLISHED_COMMIT, verify_maintenance
        maintenance = verify_maintenance(root, read_git)
    raw = (root / PUBLICATION_MANIFEST).read_bytes()
    manifest_digest = digest(raw)
    require(manifest_digest == PUBLICATION_MANIFEST_SHA256, "publication manifest digest differs")
    manifest = json.loads(raw)
    require(set(manifest) == {
        "schema", "release", "baseline_tag", "baseline_commit", "preparation_parent", "changes"
    }, "publication manifest fields differ")
    require(manifest["schema"] == "slam-abc-v11-publication-changes-1"
            and manifest["release"] == "v" + RELEASE_VERSION
            and manifest["baseline_tag"] == FROZEN_TAG
            and manifest["baseline_commit"] == FROZEN_COMMIT
            and manifest["preparation_parent"] == PREPARATION_PARENT,
            "publication lineage differs")
    changes = manifest["changes"]
    require(isinstance(changes, dict) and set(changes) == PUBLICATION_PATHS,
            "publication path scope differs")
    checked = {}
    for name in sorted(PUBLICATION_PATHS):
        item = changes[name]
        require(isinstance(item, dict) and set(item) == {
            "baseline_sha256", "parent_sha256", "published_sha256", "purpose"
        }, "publication entry fields differ: " + name)
        require(isinstance(item["purpose"], str) and bool(item["purpose"].strip()),
                "publication purpose missing: " + name)
        baseline = read_git("show", FROZEN_TAG + ":" + name)
        parent = read_git("show", PREPARATION_PARENT + ":" + name)
        current = (read_git("show", PUBLISHED_COMMIT + ":" + name)
                   if include_maintenance and name in MAINTENANCE_PATHS
                   else (root / name).read_bytes())
        require(digest(baseline) == item["baseline_sha256"],
                "publication baseline hash differs: " + name)
        require(digest(parent) == item["parent_sha256"],
                "publication parent hash differs: " + name)
        require(digest(current) == item["published_sha256"],
                "publication current hash differs: " + name)
        metadata_semantics(name, baseline, current)
        checked[name] = item
    result = dict(manifest=PUBLICATION_MANIFEST, sha256=manifest_digest,
                baseline_tag=FROZEN_TAG, baseline_commit=FROZEN_COMMIT,
                preparation_parent=PREPARATION_PARENT, release="v" + RELEASE_VERSION,
                changes=checked)
    if maintenance is not None:
        result["maintenance"] = maintenance
    return result
