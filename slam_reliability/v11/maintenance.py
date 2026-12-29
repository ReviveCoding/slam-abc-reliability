"""Verify the two documentation changes made after the v11 release."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

PUBLISHED_TAG = "v0.11.0-alpha.1"
PUBLISHED_COMMIT = "f1ceb0d38db01d1b342a8fe56ef578de1a9a5521"
PUBLISHED_TAG_OBJECT = "a8ab261b9521c33f82fd92867146f92ee51823b4"
MAINTENANCE_MANIFEST = "release/v0.11.0-alpha.1/MAINTENANCE_CHANGES.json"
MAINTENANCE_MANIFEST_SHA256 = "8932208c44381ce354999eaf0d450ee396fba6c9c5ae9b869b7bb88693c2e934"
MAINTENANCE_PATHS = frozenset({"README.md", "CHANGELOG.md"})


def require(condition, message):
    if not condition:
        raise ValueError(message)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def documentation_semantics(name, before, after):
    """Permit setup/navigation edits and new release entries, preserving prior claims."""
    if name == "README.md":
        start = b"## Start here\n"
        end = b"## Earlier research checkpoints\n"
        for data in (before, after):
            require(data.count(start) == data.count(end) == 1
                    and data.index(start) < data.index(end),
                    "README protected section markers differ")
        # The published v11 header records a historical GitHub visibility setting.
        # Require the exact same status, decision and evidence without that label.
        status = b"Status: research prerelease. Development promotion: No-go.\n"
        expected = before[:before.index(start)].replace(
            b"\nVisibility: Private. " + status, b"\n" + status, 1
        )
        require(expected == after[:after.index(start)],
                "README research evidence changed")
        require(before[before.index(end):] == after[after.index(end):],
                "README historical evidence or limitations changed")
    elif name == "CHANGELOG.md":
        heading = b"# Changelog\n\n"
        require(before.startswith(heading) and after.startswith(heading),
                "changelog heading changed")
        prior = before[len(heading):]
        require(bool(prior) and after.endswith(prior) and len(after) > len(before),
                "previous changelog entries changed")
        inserted = after[len(heading):-len(prior)]
        require(inserted.startswith(b"## ") and inserted.endswith(b"\n\n"),
                "new changelog entry format differs")
    else:
        raise ValueError("unsupported maintenance path: " + name)


def verify_maintenance(root: Path, read_git):
    """Bind exact reviewed documents to the unchanged published commit and tag."""
    raw = (root / MAINTENANCE_MANIFEST).read_bytes()
    manifest_digest = digest(raw)
    require(manifest_digest == MAINTENANCE_MANIFEST_SHA256,
            "maintenance manifest digest differs")
    manifest = json.loads(raw)
    require(isinstance(manifest, dict) and set(manifest) == {
        "schema", "published_tag", "published_commit", "published_tag_object", "changes"
    }, "maintenance manifest fields differ")
    require(manifest["schema"] == "slam-abc-v11-documentation-maintenance-1"
            and manifest["published_tag"] == PUBLISHED_TAG
            and manifest["published_commit"] == PUBLISHED_COMMIT
            and manifest["published_tag_object"] == PUBLISHED_TAG_OBJECT,
            "maintenance lineage differs")
    require(read_git("rev-parse", PUBLISHED_TAG).decode().strip() == PUBLISHED_TAG_OBJECT,
            "published tag object changed")
    require(read_git("rev-parse", PUBLISHED_TAG + "^{}").decode().strip() == PUBLISHED_COMMIT,
            "published tag commit changed")
    changes = manifest["changes"]
    require(isinstance(changes, dict) and set(changes) == MAINTENANCE_PATHS,
            "maintenance path scope differs")
    checked = {}
    for name in sorted(MAINTENANCE_PATHS):
        item = changes[name]
        require(isinstance(item, dict) and set(item) == {
            "published_sha256", "current_sha256", "purpose"
        }, "maintenance entry fields differ: " + name)
        require(isinstance(item["purpose"], str) and bool(item["purpose"].strip()),
                "maintenance purpose missing: " + name)
        published = read_git("show", PUBLISHED_COMMIT + ":" + name)
        current = (root / name).read_bytes()
        require(digest(published) == item["published_sha256"],
                "maintenance published hash differs: " + name)
        require(digest(current) == item["current_sha256"],
                "maintenance current hash differs: " + name)
        documentation_semantics(name, published, current)
        checked[name] = item
    return dict(manifest=MAINTENANCE_MANIFEST, sha256=manifest_digest,
                published_tag=PUBLISHED_TAG, published_commit=PUBLISHED_COMMIT,
                published_tag_object=PUBLISHED_TAG_OBJECT, changes=checked)
