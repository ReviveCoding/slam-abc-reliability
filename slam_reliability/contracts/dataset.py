"""v10 source identities, quality receipts and content-addressed split sealing."""
from __future__ import annotations

import json
import math
import os
from pathlib import Path
import re
from urllib.parse import unquote, urlsplit

from .pose import digest

PREFIX = "rgbd_dataset_freiburg"
ALIASES = {}
DEVELOPMENT = set()


def _register(suffix, *aliases, development=False):
    name = PREFIX + suffix
    for key in (name, name + ".tgz", "fr" + suffix, *aliases):
        ALIASES[key] = name
    if development:
        DEVELOPMENT.add(name)


for short in ("desk", "desk2", "room", "plant", "xyz", "rpy", "floor", "360"):
    _register("1_" + short, short, "fr1_" + short + "_new", development=True)
for suffix in ("1_teddy", "2_xyz", "2_desk"):
    _register(suffix, development=True)
_register("3_long_office_household", "fr3_long_office")
_register("3_nostructure_texture_near_withloop", "fr3_nostructure_texture_near")
for suffix in ("2_large_no_loop", "2_pioneer_slam", "3_sitting_static", "3_walking_xyz",
               "3_sitting_rpy", "3_walking_static", "3_sitting_halfsphere", "3_structure_texture_far"):
    _register(suffix, suffix.split("_", 1)[1])

# Frozen acquisition and development subset provenance.
PINNED = {PREFIX + k: v for k, v in {
    "1_desk": "e983d6830916e66dc4a46a71368046b149b283de87769690e7aa4e0b9483530c",
    "1_rpy": "78103722a25873dbbb4de027eaa8c810a6382100691f02b6cf95c3adc91c4ac1",
    "1_xyz": "a0236d97b8c30cd93b653656d2b6c293ff7c982a4130ef2a1a8beecdb124ef98",
    "3_sitting_static": "6239d4b7f6edcab719b51c76434acdc238d03dad666758b51e6046992a7c3914",
    "3_walking_xyz": "1459e9488ac0e61a2ec80dfbc35cfb77942f6d8eabded1c8d26a70be650d0e1d",
    "3_sitting_rpy": "2ac397fff9e21cbfad707d549bc07b83d27fe02f59f3678072e9a7bba684a67e",
    "3_walking_static": "8aca832bf01746aa95fcc0b15bf42d78ad3bb8edef672ba4cc94a404b194f6c1",
    "3_sitting_halfsphere": "ba9f0fab0d07e22f04fbfae16eb4e3fb44088a32c920ad36c782b5024ed4b767",
    "3_sitting_xyz": "05c071672cda22a668860a935124737a4eb4fa772cbad372e73d5a99ce4be205",
    "3_walking_rpy": "8727e72a01da0150996aa98a63682e1798e4d6d196c30d35e8f693b33fba3d5d",
    "3_walking_halfsphere": "c4984f4894724398590dcf18c3d9d54dbb76cce925d51695f44ad8e697fc8458",
    "3_nostructure_texture_far": "e4a921052d342fd52fac74509bb75f65149acbda3d31b25f36402041625fdba9",
    "3_structure_texture_far": "3f58c707f54c93b68fecd77293630e96a76d7b0f2703eb8ad9cff45ba4bbb81a",
}.items()}


def leaf(value):
    return Path(unquote(urlsplit(str(value).replace("\\", "/")).path)).name.lower()


def canonical_id(value):
    token = re.sub(r"\.(?:tar\.gz|tgz|zip|tar)$", "", leaf(value))
    if token in ALIASES:
        return ALIASES[token]
    match = re.fullmatch(r"(?:rgbd_dataset_freiburg|freiburg|fr)([123]_[a-z0-9_]+)", token)
    if match:
        return PREFIX + match[1]
    raise ValueError(f"unknown TUM identity: {value}")


def sha(value):
    if not isinstance(value, str) or not re.fullmatch("[0-9a-f]{64}", value):
        raise ValueError("expected lowercase SHA-256")
    return value


def signed(payload):
    return {**payload, "sha256": digest(payload)}


def verified(receipt):
    payload = dict(receipt)
    if payload.pop("sha256", None) != digest(payload):
        raise ValueError("receipt SHA-256 mismatch")
    return payload


def check_archive(record, cid):
    observed = sha(record["archive_sha256"])
    expected = PINNED.get(cid)
    supplied = record.get("expected_sha256")
    if supplied is not None:
        if expected and sha(supplied) != expected:
            raise ValueError("expected hash conflicts with registry")
        expected = sha(supplied)
    if expected and expected != observed:
        receipt = verified(record.get("manual_override") or {})
        bound = {"canonical_id": cid, "expected_sha256": expected, "observed_sha256": observed}
        if (any(receipt.get(k) != v for k, v in bound.items())
                or not all(isinstance(receipt.get(k), str) and receipt[k].strip() for k in ("reviewer", "reason"))):
            raise ValueError("archive mismatch requires a bound manual override")


def evaluation_ready(evidence):
    n = evidence.get("valid_physical_pairs")
    corr = evidence.get("mean_correspondences")
    valid = evidence.get("baseline_pose_valid_fraction")
    return (type(n) is int and n >= 100
            and type(corr) in (int, float) and math.isfinite(corr) and corr >= 40
            and type(valid) in (int, float) and .8 <= valid <= 1
            and all(evidence.get(k) is True for k in (
                "intrinsics_verified", "depth_scale_verified", "runtime_logging_enabled")))


def validate_records(records):
    seen = set()
    rows = []
    for original in records:
        r = dict(original)
        role = r["role"]
        if role not in {"development", "calibration", "blind", "external"}:
            raise ValueError("unknown role")
        cid = canonical_id(r.get("canonical_id") or r.get("source_recording_id") or r["source_archive"])
        root = Path(r["root"]).resolve()
        source_root = Path(r.get("source_root", root)).resolve()
        if not r.get("name") or not leaf(r["source_archive"]):
            raise ValueError("missing source or display name")
        identities = {cid}
        for candidate in [r["name"], r.get("source_recording_id"), r["source_archive"],
                          *root.parts, *source_root.parts]:
            if candidate:
                try:
                    identities.add(canonical_id(candidate))
                except ValueError:
                    pass  # Display labels and parent directories may be arbitrary.
        if len(identities) != 1:
            raise ValueError(f"conflicting source identities: {identities}")
        check_archive(r, cid)
        if role != "development" and (cid in DEVELOPMENT or r["archive_sha256"] in
                                     {PINNED[k] for k in DEVELOPMENT if k in PINNED}):
            raise ValueError("development source cannot enter independent split")
        keys = {("id", cid), ("root", os.path.normcase(root)), ("root", os.path.normcase(source_root)),
                ("archive", leaf(r["source_archive"])), ("hash", r["archive_sha256"]),
                ("content", sha(r["source_content_sha256"])), ("display", r["name"])}
        for field in ("source_recording_id", "source_root_identity"):
            if r.get(field):
                keys.add((field, str(r[field]).casefold()))
        if keys & seen:
            raise ValueError(f"duplicate source or split leakage: {keys & seen}")
        seen.update(keys)
        if r.get("structural_eligible") is not True or not evaluation_ready(r.get("readiness", {})):
            raise ValueError("structural eligibility and evaluation readiness required")
        r.update(canonical_id=cid, root=str(root), source_root=str(source_root), evaluation_ready=True)
        rows.append(r)
    return rows


def seal(records):
    rows = validate_records(records)
    if not rows:
        raise ValueError("cannot seal an empty split")
    return signed({"schema": "slam-abc-v10-split-1", "records": rows})


def read_split(path, role):
    if not Path(path).is_file():
        raise ValueError("sealed v10 split unavailable")
    receipt = json.loads(Path(path).read_text(encoding="utf-8"))
    verified(receipt)
    if seal(receipt["records"]) != receipt:
        raise ValueError("invalid split seal")
    rows = [r for r in receipt["records"] if r["role"] == role]
    calibrations = [r for r in receipt["records"] if r["role"] == "calibration"]
    if not rows or role in {"calibration", "blind"} and len(calibrations) != 4:
        raise ValueError("selected role unavailable or split lacks four calibration records")
    if role == "blind" and len(rows) < 6:
        raise ValueError("six independent sealed blind records required")
    return receipt["sha256"], rows
