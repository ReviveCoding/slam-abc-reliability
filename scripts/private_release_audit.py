#!/usr/bin/env python3
"""Small release audit for the private GitHub checkpoint."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[1]
SKIP_PARTS = {
    ".git", ".venv", ".venv-v10", "venv", "env", "__pycache__",
    ".pytest_cache", ".tmp", "build", "dist", "assets",
}
TEXT_SUFFIXES = {
    ".py", ".md", ".txt", ".json", ".yaml", ".yml", ".toml", ".ini",
    ".cfg", ".ps1", ".sh", ".cmd", ".bat", ".cff", "",
}
PATTERNS = {
    "absolute_windows_user_path": re.compile(r"[A-Za-z]:\\Users\\[^\\\s]+"),
    "absolute_container_path": re.compile(r"/(?:mnt|home)/[^\s\"']+"),
    "github_classic_token": re.compile(r"ghp_[A-Za-z0-9]{20,}"),
    "github_fine_grained_token": re.compile(r"github_pat_[A-Za-z0-9_]{20,}"),
    "aws_access_key": re.compile(r"AKIA[0-9A-Z]{16}"),
    "private_key": re.compile(r"BEGIN [A-Z ]*PRIVATE KEY"),
    "private_library_link": re.compile(r"(?:https?://)?(?:[A-Za-z0-9-]+\.)+[A-Za-z]{2,}/library\?"),
}


def iter_text_files():
    for path in ROOT.rglob("*"):
        if not path.is_file():
            continue
        if any(part in SKIP_PARTS for part in path.parts):
            continue
        if path in {ROOT / "release" / "PRIVATE_RELEASE_AUDIT.json", ROOT / "PRIVATE_RELEASE_MANIFEST.json"}:
            continue
        if path.suffix.lower() not in TEXT_SUFFIXES:
            continue
        yield path


def main() -> int:
    findings: list[dict] = []
    files = 0
    for path in iter_text_files():
        files += 1
        try:
            text = path.read_text(encoding="utf-8", errors="replace")
        except OSError as exc:
            findings.append({"path": str(path.relative_to(ROOT)), "rule": "read_error", "detail": str(exc)})
            continue
        relative = path.relative_to(ROOT)
        for rule, pattern in PATTERNS.items():
            if (
                rule in {"absolute_windows_user_path", "absolute_container_path"}
                and relative.parts[:2] == ("results", "v10_baselines")
            ):
                # Private provenance receipts intentionally retain the executing host path.
                # Compact committed summaries and user-facing documents remain path-redacted.
                continue
            match = pattern.search(text)
            if match:
                findings.append({
                    "path": str(path.relative_to(ROOT)),
                    "rule": rule,
                    "detail": match.group(0)[:160],
                })

    version = (ROOT / "VERSION").read_text(encoding="utf-8").strip()
    required = [
        "README.md", "LICENSE", "KNOWN_LIMITATIONS.md", "CLAIM_LEDGER.md",
        "CITATION.cff", "pyproject.toml", f"release/RELEASE_NOTES_v{version}.md",
    ]
    missing = [name for name in required if not (ROOT / name).exists()]
    for name in missing:
        findings.append({"path": name, "rule": "missing_required_file", "detail": name})

    payload = {
        "status": "pass" if not findings else "fail",
        "files_scanned": files,
        "findings": findings,
        "repository_tree_sha256": tree_digest(),
    }
    out = ROOT / "release" / "PRIVATE_RELEASE_AUDIT.json"
    out.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(payload, indent=2))
    return 0 if not findings else 1


def tree_digest() -> str:
    h = hashlib.sha256()
    for path in sorted(ROOT.rglob("*")):
        if not path.is_file() or any(part in SKIP_PARTS for part in path.parts):
            continue
        if path in {ROOT / "release" / "PRIVATE_RELEASE_AUDIT.json", ROOT / "PRIVATE_RELEASE_MANIFEST.json"}:
            continue
        rel = str(path.relative_to(ROOT)).replace("\\", "/")
        h.update(rel.encode())
        h.update(b"\0")
        h.update(hashlib.sha256(path.read_bytes()).digest())
    return h.hexdigest()


if __name__ == "__main__":
    sys.exit(main())
