"""Verify the portable reports against their complete file manifest."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path, PurePosixPath
import re
import sys
from urllib.parse import unquote, urlsplit
import zipfile


REPORTS = {
    "SLAM_ABC_Comprehensive_Technical_Report_EN.md",
    "SLAM_ABC_Comprehensive_Technical_Report_EN.docx",
    "SLAM_ABC_Comprehensive_Technical_Report_EN.pdf",
    "SLAM_ABC_Resume_Brief_EN.txt",
    "SLAM_ABC_Resume_Brief_EN.docx",
    "SLAM_ABC_Resume_Brief_EN.pdf",
}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def verify(root: Path):
    root = root.resolve()
    manifest = json.loads((root / "MANIFEST.json").read_text(encoding="utf-8"))
    require(isinstance(manifest, dict), "Manifest must be an object")
    entries = manifest.get("files")
    require(isinstance(entries, list) and bool(entries), "File inventory is missing")
    seen = set()
    total_bytes = 0
    archives = 0
    for entry in entries:
        require(isinstance(entry, dict), "Invalid file entry")
        name = entry.get("path")
        require(isinstance(name, str) and name, "File path is missing")
        path = PurePosixPath(name)
        require(not path.is_absolute() and ".." not in path.parts
                and "\\" not in name and ":" not in name
                and path.as_posix() == name,
                "Unsafe or noncanonical file path: " + name)
        require(name != "MANIFEST.json" and name not in seen,
                "Duplicate or self-referencing manifest entry: " + name)
        seen.add(name)
        target = root.joinpath(*path.parts)
        require(target.is_file() and not target.is_symlink(),
                "Missing file or unsupported symbolic link: " + name)
        require(root in target.resolve().parents, "File escaped report root: " + name)
        digest = hashlib.sha256()
        file_bytes = 0
        with target.open("rb") as stream:
            for chunk in iter(lambda: stream.read(1024 * 1024), b""):
                digest.update(chunk)
                file_bytes += len(chunk)
        require(type(entry.get("bytes")) is int and entry["bytes"] == file_bytes,
                "File size differs: " + name)
        require(entry.get("sha256") == digest.hexdigest(), "File hash differs: " + name)
        total_bytes += file_bytes
        if target.suffix.lower() in {".zip", ".docx"}:
            with zipfile.ZipFile(target) as archive:
                require(archive.testzip() is None, "Archive CRC differs: " + name)
            archives += 1
    actual = {p.relative_to(root).as_posix() for p in root.rglob("*") if p.is_file()}
    require(actual == seen | {"MANIFEST.json"},
            "Report inventory differs: " + repr(sorted(actual ^ (seen | {"MANIFEST.json"}))))
    require(REPORTS <= seen, "A required final report is missing")
    links_checked = 0
    for filename in ("README.md", "SLAM_ABC_Comprehensive_Technical_Report_EN.md"):
        text = (root / filename).read_text(encoding="utf-8")
        for link in re.findall(r"\]\(([^)\s]+)(?:\s+[^)]*)?\)", text):
            parts = urlsplit(link)
            if parts.scheme or parts.netloc or not parts.path:
                continue
            target = (root / unquote(parts.path)).resolve()
            require(target.exists() and (target == root or root in target.parents),
                    "Unresolved or external relative link: " + link)
            links_checked += 1
    return {
        "status": "PASS",
        "documentation_tag": manifest.get("documentation_tag"),
        "scientific_commit": manifest.get("scientific_commit"),
        "evidence_snapshot_commit": manifest.get("evidence_snapshot_commit"),
        "files_verified": len(seen),
        "bytes_verified": total_bytes,
        "archives_verified": archives,
        "relative_links_verified": links_checked,
        "manifest_sha256": hashlib.sha256((root / "MANIFEST.json").read_bytes()).hexdigest(),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path,
                        default=Path(__file__).resolve().parents[1] / "docs" / "reports")
    args = parser.parse_args()
    try:
        result = verify(args.root)
    except (OSError, ValueError, zipfile.BadZipFile) as exc:
        print(json.dumps({"status": "FAIL", "error": str(exc)}, indent=2))
        return 1
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
