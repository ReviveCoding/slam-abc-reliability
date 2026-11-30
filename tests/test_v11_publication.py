"""Mutation checks for the exact publication scope and protected package semantics."""
import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from slam_reliability.v11 import publication


@pytest.fixture
def publication_example(tmp_path, monkeypatch):
    baseline = {
        "VERSION": b"0.10.0-alpha.1\n",
        "pyproject.toml": (
            b'[project]\nname = "slam-abc-reliability"\nversion = "0.10.0a1"\n'
            b'description = "Old description"\ndependencies = ["numpy==2.2.6"]\n'
        ),
        "CITATION.cff": (
            b'cff-version: 1.2.0\nversion: "0.10.0-alpha.1"\ndate-released: 2026-11-28\n'
            b'repository-code: "https://github.com/ReviveCoding/slam-abc-reliability"\n'
            b'authors:\n  - family-names: Bae\n'
        ),
        "README.md": b"# Previous research checkpoint\n",
        ".github/workflows/ci.yml": b"name: legacy-ci\n",
        "scripts/private_release_audit.py": b'PRIVATE_RULE = "restricted-file-link"\n',
        "slam_reliability/__init__.py": b'"""Research components."""\n__version__ = "0.10.0a1"\n',
    }
    parent = dict(baseline)
    parent["README.md"] += b"\nPrevious development evidence.\n"
    current = dict(baseline)
    current["VERSION"] = b"0.11.0-alpha.1\n"
    current["pyproject.toml"] = baseline["pyproject.toml"].replace(b"0.10.0a1", b"0.11.0a1")
    current["CITATION.cff"] = baseline["CITATION.cff"].replace(
        b"0.10.0-alpha.1", b"0.11.0-alpha.1"
    ).replace(b"2026-11-28", b"2026-11-30")
    current["README.md"] = b"# Current research checkpoint\n"
    current["slam_reliability/__init__.py"] = baseline["slam_reliability/__init__.py"].replace(
        b"0.10.0a1", b"0.11.0a1"
    )
    document = {
        "schema": "slam-abc-v11-publication-changes-1",
        "release": "v0.11.0-alpha.1",
        "baseline_tag": publication.FROZEN_TAG,
        "baseline_commit": publication.FROZEN_COMMIT,
        "preparation_parent": publication.PREPARATION_PARENT,
        "changes": {},
    }
    for name, data in current.items():
        path = tmp_path / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        document["changes"][name] = {
            "baseline_sha256": publication.digest(baseline[name]),
            "parent_sha256": publication.digest(parent[name]),
            "published_sha256": publication.digest(data),
            "purpose": "Publication identity or presentation update.",
        }

    def seal():
        raw = (json.dumps(document, indent=2, sort_keys=True) + "\n").encode()
        path = tmp_path / publication.PUBLICATION_MANIFEST
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(raw)
        monkeypatch.setattr(publication, "PUBLICATION_MANIFEST_SHA256", publication.digest(raw))

    def read_git(*args):
        assert args[0] == "show"
        revision, name = args[1].split(":", 1)
        return {publication.FROZEN_TAG: baseline, publication.PREPARATION_PARENT: parent}[revision][name]

    def reseal_current(name, data):
        (tmp_path / name).write_bytes(data)
        document["changes"][name]["published_sha256"] = publication.digest(data)
        seal()

    seal()
    return SimpleNamespace(root=tmp_path, document=document, seal=seal,
                           read_git=read_git, reseal_current=reseal_current)


def verify(example):
    return publication.verify_publication(example.root, example.read_git)


def test_exact_publication_scope_keeps_baseline_and_parent_provenance(publication_example):
    result = verify(publication_example)
    assert result["release"] == "v0.11.0-alpha.1"
    assert set(result["changes"]) == publication.PUBLICATION_PATHS
    assert result["changes"]["README.md"]["baseline_sha256"] != result["changes"]["README.md"]["parent_sha256"]


def test_publication_manifest_cannot_change_after_pin(publication_example):
    path = publication_example.root / publication.PUBLICATION_MANIFEST
    path.write_bytes(path.read_bytes() + b" ")
    with pytest.raises(ValueError, match="manifest digest"):
        verify(publication_example)


def test_publication_file_cannot_change_after_review(publication_example):
    (publication_example.root / "README.md").write_bytes(b"# Different contents\n")
    with pytest.raises(ValueError, match="current hash"):
        verify(publication_example)


@pytest.mark.parametrize("field", ["baseline_sha256", "parent_sha256"])
def test_publication_lineage_hashes_are_verified(publication_example, field):
    publication_example.document["changes"]["README.md"][field] = "0" * 64
    publication_example.seal()
    with pytest.raises(ValueError, match="hash differs"):
        verify(publication_example)


def test_scientific_source_cannot_join_publication_scope(publication_example):
    publication_example.document["changes"]["slam_reliability/v11/risk_heads.py"] = {}
    publication_example.seal()
    with pytest.raises(ValueError, match="path scope"):
        verify(publication_example)


def test_publication_scope_requires_every_reviewed_file(publication_example):
    del publication_example.document["changes"]["VERSION"]
    publication_example.seal()
    with pytest.raises(ValueError, match="path scope"):
        verify(publication_example)


def test_publication_baseline_identity_cannot_change(publication_example):
    publication_example.document["baseline_commit"] = "0" * 40
    publication_example.seal()
    with pytest.raises(ValueError, match="lineage"):
        verify(publication_example)


@pytest.mark.parametrize("name,old,new,reason", [
    ("VERSION", b"0.11.0-alpha.1", b"0.12.0-alpha.1", "release version"),
    ("pyproject.toml", b"numpy==2.2.6", b"numpy==2.3.0", "non-publication package"),
    ("pyproject.toml", b"0.11.0a1", b"0.12.0a1", "package version"),
    ("slam_reliability/__init__.py", b"Research components.", b"Different behavior.", "initializer"),
    ("CITATION.cff", b"family-names: Bae", b"family-names: Another", "citation changed"),
])
def test_hash_approval_cannot_expand_metadata_semantics(publication_example, name, old, new, reason):
    data = (publication_example.root / name).read_bytes().replace(old, new)
    publication_example.reseal_current(name, data)
    with pytest.raises(ValueError, match=reason):
        verify(publication_example)
