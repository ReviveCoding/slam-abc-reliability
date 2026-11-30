#!/usr/bin/env python3
"""Verify copied v10 recordings and archives without changing frozen receipts."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from slam_reliability.v11.portable import PATH_FIELDS, load_portable_records


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-root", type=Path, required=True,
                        help="Directory containing the copied archives/ and recordings/.")
    parser.add_argument("--output", type=Path,
                        help="Write a new verification receipt; existing files are preserved.")
    args = parser.parse_args()
    seal, records = load_portable_records(args.data_root)
    payload = {
        "schema": "slam-abc-portable-data-verification-1",
        "status": "verified", "sealed_split_sha256": seal,
        "data_root": str(args.data_root.resolve()), "records": len(records),
        "relocated_fields": list(PATH_FIELDS),
        "frozen_receipts_modified": False, "performance_experiments_executed": False,
        "usage": "All ten recordings remain development evidence for v11.",
        "recordings": [
            {name: record[name] for name in (
                "canonical_id", "root", "source_archive", "archive_sha256",
                "subset_manifest_sha256", "source_content_sha256",
            )} for record in records
        ],
    }
    encoded = json.dumps(payload, indent=2, sort_keys=True) + "\n"
    if args.output is not None:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        with args.output.open("x", encoding="utf-8", newline="\n") as stream:
            stream.write(encoded)
    print(encoded, end="")


if __name__ == "__main__":
    main()
