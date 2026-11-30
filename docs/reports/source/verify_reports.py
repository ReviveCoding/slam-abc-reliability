"""Verify published report structure, numerical extracts, links, and file identity."""
from pathlib import Path
import hashlib
import json
import re
import zipfile
import xml.etree.ElementTree as ET

import fitz

SOURCE = Path(__file__).resolve().parent
ROOT = SOURCE.parent
COMPREHENSIVE = "SLAM_ABC_Comprehensive_Technical_Report_EN"
BRIEF = "SLAM_ABC_Resume_Brief_EN"


def require(condition, message):
    if not condition:
        raise AssertionError(message)


def table_rows(section):
    lines = [line for line in section.splitlines() if line.startswith("|")]
    return [[value.strip() for value in line.strip().strip("|").split("|")] for line in lines[2:]]


def numeric_checks(markdown):
    saved = json.loads((SOURCE / "english_report_v10_summary_extract.json").read_text())
    current = json.loads((SOURCE / "english_report_record_extract.json").read_text())["records"]
    appendix = markdown.split("# Appendix C Detailed numerical summaries", 1)[1].split("# Appendix D", 1)[0]
    c1 = table_rows(appendix.split("Table C.1.", 1)[1].split("Table C.2.", 1)[0])
    c2 = table_rows(appendix.split("Table C.2.", 1)[1].split("## C.2", 1)[0])
    c3 = table_rows(appendix.split("Table C.3.", 1)[1])
    require(len(c1) == len(c2) == 17 and len(c3) == 10, "Unexpected Appendix C table dimensions")
    compared = 0
    for source, actual in zip(saved, c1):
        keys = ["mean_loss", "pair_gain", "worst_pair_gain", "pair_harm", "pair_severe", "failure_rate"]
        expected = [f"{float(source[key]) * (1 if key == 'mean_loss' else 100):.6f}" for key in keys]
        require(actual == [source["method"], *expected], "Appendix C.1 numeric mismatch")
        compared += len(expected)
    for source, actual in zip(saved, c2):
        keys = ["translation_rmse_m", "rotation_rmse_deg", "translation_drift_reduction", "rotation_drift_reduction", "end_to_end_seconds"]
        expected = [f"{float(source[key]) * (100 if 'reduction' in key else 1):.6f}" for key in keys]
        require(actual == [source["method"], *expected], "Appendix C.2 numeric mismatch")
        compared += len(expected)
    for sequence, actual in zip(sorted(set(row["sequence"] for row in current)), c3):
        rows = {(r["design"], r["policy"]): r for r in current if r["sequence"] == sequence}
        m, a, b = rows["LORO", "M"], rows["LORO", "constrained"], rows["LORGO", "constrained"]
        expected = [sequence.removeprefix("rgbd_dataset_freiburg3_"), f"{float(m['mean_pair_loss']):.8f}", f"{100 * float(a['gain_vs_M']):.6f}", f"{100 * float(b['gain_vs_M']):.6f}", str(a["severe_pairs"]), str(b["severe_pairs"]), str(a["failures"])]
        require(actual == expected, "Appendix C.3 numeric mismatch")
        compared += 6
    return compared


def document_checks(stem):
    with zipfile.ZipFile(ROOT / (stem + ".docx")) as package:
        require(package.testzip() is None, "Invalid DOCX archive")
        document = ET.fromstring(package.read("word/document.xml"))
        ns = {"w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main", "m": "http://schemas.openxmlformats.org/officeDocument/2006/math"}
        tables = len(document.findall(".//w:tbl", ns))
        equations = len(document.findall(".//m:oMath", ns))
        external_targets = []
        for name in package.namelist():
            if name.endswith(".rels"):
                for relation in ET.fromstring(package.read(name)):
                    if relation.attrib.get("TargetMode") == "External":
                        target = relation.attrib["Target"]
                        require(target.startswith(("https://", "http://")), "Nonportable document relationship")
                        external_targets.append(target)
    bounds_findings = []
    glyph_findings = []
    with fitz.open(ROOT / (stem + ".pdf")) as pdf:
        page_counts = []
        for index, page in enumerate(pdf, 1):
            words = page.get_text("words")
            page_counts.append(len(words))
            require(len(words) > 0, "Empty PDF page")
            for word in words:
                if word[0] < -0.5 or word[1] < -0.5 or word[2] > page.rect.width + 0.5 or word[3] > page.rect.height + 0.5:
                    bounds_findings.append({"page": index, "text": word[4]})
                if "\ufffd" in word[4]:
                    glyph_findings.append({"page": index, "text": word[4]})
        result = {"pages": len(pdf), "tables": tables, "native_equations": equations, "external_relationships": len(external_targets), "text_outside_page": bounds_findings, "replacement_glyphs": glyph_findings, "page_word_counts": page_counts}
    require(not bounds_findings and not glyph_findings, "Document layout or glyph check failed")
    return result


def main():
    markdown = (ROOT / (COMPREHENSIVE + ".md")).read_text(encoding="utf-8")
    require("Trajectory reductions are equal-weight averages of recording-specific relative RMSE reductions" in markdown, "Missing corrected aggregation definition")
    require("0.48316 s" in markdown and "59.86180%" in markdown and "64.23789%" in markdown, "Missing verified result additions")
    require("custom Huber objective and analytic gradient" in markdown, "Missing implementation responsibility")
    require("failed four of nine" in markdown and "introduced 15 and 17" in markdown, "Current validation status was not preserved")
    anchors = set(re.findall(r"\{#([^}]+)\}", markdown))
    source_targets = set(re.findall(r"\]\(#([er]\d{2})\)", markdown))
    require(source_targets <= anchors, "Unresolved evidence reference")
    require(len(re.findall(r"^### E\d{2} ", markdown, re.M)) == 49, "Project evidence count changed")
    require(len(re.findall(r"^### R\d{2} ", markdown, re.M)) == 15, "Primary reference count changed")
    for filename in ("README.md", COMPREHENSIVE + ".md"):
        text = (ROOT / filename).read_text(encoding="utf-8")
        for target in re.findall(r"\]\(([^)]+)\)", text):
            if target in ("MANIFEST.json", "REPORT_VERIFICATION.json") or target.startswith(("https://", "http://", "#")):
                continue
            require((ROOT / target.split("#", 1)[0]).exists(), "Missing relative link: " + target)
    content = json.loads((SOURCE / "brief_report_content.json").read_text())
    require(len(content["representative"]) == 2 and len(content["options"]) == 14 and len(content["skills"]) == 49, "Brief inventory changed")
    brief_text = (ROOT / (BRIEF + ".txt")).read_text(encoding="utf-8")
    for bullet in content["representative"] + content["options"]:
        require(bullet["text"] in brief_text, "Brief text omitted a candidate")
    registry = json.loads((SOURCE / "evidence_registry.json").read_text())
    for item in registry.values():
        if "package_path" in item:
            path = ROOT / item["package_path"]
            require(hashlib.sha256(path.read_bytes()).hexdigest() == item["sha256"], "Historical evidence hash mismatch")
    verification = {
        "status": "pass",
        "documentation_tag": "reports-v0.11.0-2026-11-30",
        "scientific_commit": "f1ceb0d38db01d1b342a8fe56ef578de1a9a5521",
        "evidence_snapshot_commit": "a0db363bc224c85f5f11264005bf0d9595554b61",
        "method": "Numerical reconciliation, document structure and link validation, PDF text and page-bound checks",
        "appendix_c_numeric_cells_checked": numeric_checks(markdown),
        "source_anchors_resolved": len(source_targets),
        "historical_evidence_hashes_checked": 8,
        "new_scientific_experiments": False,
        "reports": {COMPREHENSIVE: document_checks(COMPREHENSIVE), BRIEF: document_checks(BRIEF)},
    }
    (ROOT / "REPORT_VERIFICATION.json").write_text(json.dumps(verification, indent=2) + "\n", encoding="utf-8")
    manifest = {
        "schema": "slam-abc-report-manifest-v1",
        "scientific_commit": verification["scientific_commit"],
        "evidence_snapshot_commit": verification["evidence_snapshot_commit"],
        "documentation_tag": verification["documentation_tag"],
        "files": [],
    }
    for path in sorted(ROOT.rglob("*")):
        if path.is_file() and path.name != "MANIFEST.json":
            require("__pycache__" not in path.parts and "_build" not in path.parts, "Unexpected build intermediate")
            manifest["files"].append({"path": path.relative_to(ROOT).as_posix(), "bytes": path.stat().st_size, "sha256": hashlib.sha256(path.read_bytes()).hexdigest()})
    (ROOT / "MANIFEST.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"status": "pass", "numeric_cells": verification["appendix_c_numeric_cells_checked"], "files": len(manifest["files"]), "pages": {k: v["pages"] for k, v in verification["reports"].items()}}))


if __name__ == "__main__":
    main()
