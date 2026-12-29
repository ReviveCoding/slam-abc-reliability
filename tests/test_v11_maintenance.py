"""Mutation checks for post-release documentation and immutable release lineage."""
import json
from types import SimpleNamespace

import pytest

from slam_reliability.v11 import maintenance


@pytest.fixture
def maintenance_example(tmp_path, monkeypatch):
    published = {
        "README.md": (
            b"# Research checkpoint\n\nDevelopment promotion: No-go.\n\n"
            b"## Start here\n\nOld setup.\n\n"
            b"## Earlier research checkpoints\n\nHistorical findings.\n"
        ),
        "CHANGELOG.md": b"# Changelog\n\n## Previous release\n\nFrozen negative results.\n",
    }
    current = {
        "README.md": published["README.md"].replace(b"Old setup.", b"Verified portable setup."),
        "CHANGELOG.md": published["CHANGELOG.md"].replace(
            b"# Changelog\n\n", b"# Changelog\n\n## Current release\n\nNew documentation.\n\n", 1
        ),
    }
    for name, data in current.items():
        (tmp_path / name).write_bytes(data)
    document = {
        "schema": "slam-abc-v11-documentation-maintenance-1",
        "published_tag": maintenance.PUBLISHED_TAG,
        "published_commit": maintenance.PUBLISHED_COMMIT,
        "published_tag_object": maintenance.PUBLISHED_TAG_OBJECT,
        "changes": {
            name: {
                "published_sha256": maintenance.digest(published[name]),
                "current_sha256": maintenance.digest(data),
                "purpose": "Document setup and release history.",
            }
            for name, data in current.items()
        },
    }
    refs = {
        maintenance.PUBLISHED_TAG: maintenance.PUBLISHED_TAG_OBJECT,
        maintenance.PUBLISHED_TAG + "^{}": maintenance.PUBLISHED_COMMIT,
    }

    def read_git(*args):
        if args[0] == "rev-parse":
            return (refs[args[1]] + "\n").encode()
        assert args[0] == "show"
        commit, name = args[1].split(":", 1)
        assert commit == maintenance.PUBLISHED_COMMIT
        return published[name]

    def seal():
        raw = (json.dumps(document, sort_keys=True, indent=2) + "\n").encode()
        path = tmp_path / maintenance.MAINTENANCE_MANIFEST
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(raw)
        monkeypatch.setattr(maintenance, "MAINTENANCE_MANIFEST_SHA256", maintenance.digest(raw))

    def reseal_current(name, data):
        (tmp_path / name).write_bytes(data)
        document["changes"][name]["current_sha256"] = maintenance.digest(data)
        seal()

    seal()
    return SimpleNamespace(root=tmp_path, document=document, published=published, refs=refs,
                           read_git=read_git, seal=seal, reseal_current=reseal_current)


def verify(example):
    return maintenance.verify_maintenance(example.root, example.read_git)


def test_two_reviewed_documents_keep_published_lineage(maintenance_example):
    result = verify(maintenance_example)
    assert set(result["changes"]) == {"README.md", "CHANGELOG.md"}
    assert result["published_commit"] == maintenance.PUBLISHED_COMMIT


def test_maintenance_manifest_cannot_change_after_pin(maintenance_example):
    path = maintenance_example.root / maintenance.MAINTENANCE_MANIFEST
    path.write_bytes(path.read_bytes() + b" ")
    with pytest.raises(ValueError, match="manifest digest"):
        verify(maintenance_example)


def test_maintenance_scope_cannot_include_scientific_code(maintenance_example):
    maintenance_example.document["changes"]["slam_reliability/v11/risk_heads.py"] = {}
    maintenance_example.seal()
    with pytest.raises(ValueError, match="path scope"):
        verify(maintenance_example)


def test_maintenance_requires_both_reviewed_documents(maintenance_example):
    del maintenance_example.document["changes"]["CHANGELOG.md"]
    maintenance_example.seal()
    with pytest.raises(ValueError, match="path scope"):
        verify(maintenance_example)


@pytest.mark.parametrize("name", ["README.md", "CHANGELOG.md"])
def test_current_document_cannot_change_after_review(maintenance_example, name):
    path = maintenance_example.root / name
    path.write_bytes(path.read_bytes() + b"\n")
    with pytest.raises(ValueError, match="current hash"):
        verify(maintenance_example)


def test_published_document_hash_is_verified(maintenance_example):
    maintenance_example.document["changes"]["README.md"]["published_sha256"] = "0" * 64
    maintenance_example.seal()
    with pytest.raises(ValueError, match="published hash"):
        verify(maintenance_example)


def test_maintenance_commit_cannot_change(maintenance_example):
    maintenance_example.document["published_commit"] = "0" * 40
    maintenance_example.seal()
    with pytest.raises(ValueError, match="lineage"):
        verify(maintenance_example)


@pytest.mark.parametrize("ref,reason", [
    (maintenance.PUBLISHED_TAG, "tag object"),
    (maintenance.PUBLISHED_TAG + "^{}", "tag commit"),
])
def test_published_tag_cannot_move(maintenance_example, ref, reason):
    maintenance_example.refs[ref] = "0" * 40
    with pytest.raises(ValueError, match=reason):
        verify(maintenance_example)


@pytest.mark.parametrize("old,new,reason", [
    (b"No-go", b"Go", "research evidence"),
    (b"Historical findings.", b"Revised findings.", "historical evidence"),
])
def test_resealed_readme_cannot_change_scientific_sections(maintenance_example, old, new, reason):
    path = maintenance_example.root / "README.md"
    maintenance_example.reseal_current("README.md", path.read_bytes().replace(old, new))
    with pytest.raises(ValueError, match=reason):
        verify(maintenance_example)


def test_resealed_changelog_cannot_rewrite_historical_entries(maintenance_example):
    path = maintenance_example.root / "CHANGELOG.md"
    maintenance_example.reseal_current(
        "CHANGELOG.md", path.read_bytes().replace(b"negative results", b"positive results")
    )
    with pytest.raises(ValueError, match="previous changelog"):
        verify(maintenance_example)


def test_resealed_changelog_cannot_change_heading(maintenance_example):
    path = maintenance_example.root / "CHANGELOG.md"
    maintenance_example.reseal_current(
        "CHANGELOG.md", path.read_bytes().replace(b"# Changelog", b"# History", 1)
    )
    with pytest.raises(ValueError, match="heading"):
        verify(maintenance_example)


def test_public_header_preserves_the_release_decision_and_evidence():
    status = b"Status: research prerelease. Development promotion: No-go.\n"
    evidence = (
        b"\n## Current v11 evidence\n\nMean pair loss 0.03697713.\n\n"
        b"## Start here\n\nSetup.\n\n## Earlier research checkpoints\n\nHistory.\n"
    )
    published = b"# Release\n\nVisibility: Private. " + status + evidence
    current = b"# Release\n\n" + status + evidence
    maintenance.documentation_semantics("README.md", published, current)
    for old, new in ((b"No-go", b"Go"), (b"prerelease", b"release"),
                     (b"0.03697713", b"0.00000000")):
        with pytest.raises(ValueError, match="research evidence"):
            maintenance.documentation_semantics("README.md", published, current.replace(old, new))
