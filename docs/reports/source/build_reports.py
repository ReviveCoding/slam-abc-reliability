"""Rebuild the published reports from the bundled evidence and source files."""
from pathlib import Path
import argparse
import importlib.metadata
import json
import os
import platform
import shutil
import subprocess
import sys

SOURCE = Path(__file__).resolve().parent
ROOT = SOURCE.parent
BUILD = ROOT / "_build"
STEMS = (
    "SLAM_ABC_Comprehensive_Technical_Report_EN",
    "SLAM_ABC_Resume_Brief_EN",
)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--soffice", help="Path to the LibreOffice soffice executable")
    args = parser.parse_args()
    if not shutil.which("pandoc"):
        raise RuntimeError("Pandoc must be installed and available on PATH.")
    office = args.soffice or os.environ.get("SOFFICE") or shutil.which("soffice") or shutil.which("libreoffice")
    if not office:
        raise RuntimeError("LibreOffice is required for PDF export; use --soffice to provide its path.")
    BUILD.mkdir(exist_ok=True)
    scripts = (
        "build_english_report_sources.py",
        "english_report_assets/build_figures.py",
        "assemble_english_report.py",
        "build_english_report_document.py",
        "brief_report_content.py",
        "build_resume_brief.py",
    )
    for script in scripts:
        subprocess.run([sys.executable, "-X", "utf8", str(SOURCE / script)], cwd=SOURCE, check=True)
    profile = (BUILD / "office_profile").resolve().as_uri()
    for stem in STEMS:
        target = ROOT / (stem + ".pdf")
        if target.exists():
            target.unlink()
        subprocess.run(
            [office, "-env:UserInstallation=" + profile, "--headless", "--convert-to", "pdf", "--outdir", str(ROOT), str(ROOT / (stem + ".docx"))],
            cwd=SOURCE, check=True, timeout=180,
        )
        if not target.is_file() or target.stat().st_size == 0:
            raise RuntimeError("PDF export did not produce " + target.name)
    environment = {
        "python": platform.python_version(),
        "libraries": {name: importlib.metadata.version(name) for name in (
            "python-docx", "lxml", "matplotlib", "numpy", "Pillow", "PyMuPDF"
        )},
        "pandoc": subprocess.run(["pandoc", "--version"], capture_output=True, text=True, check=True).stdout.splitlines()[0],
        "office": subprocess.run([office, "--version"], capture_output=True, text=True, check=True).stdout.strip(),
    }
    (SOURCE / "report_build_environment.json").write_text(json.dumps(environment, indent=2) + "\n", encoding="utf-8")
    shutil.rmtree(BUILD)
    for path in SOURCE.rglob("__pycache__"):
        shutil.rmtree(path)
    subprocess.run([sys.executable, "-X", "utf8", str(SOURCE / "verify_reports.py")], cwd=SOURCE, check=True)


if __name__ == "__main__":
    main()
