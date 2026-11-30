# SLAM-ABC Reliability reports

Publication tag: `reports-v0.11.0-2026-11-30`.

Evidence cutoff: 30 November 2026.

## Reports

The [comprehensive technical report](SLAM_ABC_Comprehensive_Technical_Report_EN.pdf) covers the research motivation, mathematical models, implementation, datasets, experiments, measured results, limitations, and reproducibility. Editable [Word](SLAM_ABC_Comprehensive_Technical_Report_EN.docx) and [Markdown](SLAM_ABC_Comprehensive_Technical_Report_EN.md) versions are included.

The [resume brief](SLAM_ABC_Resume_Brief_EN.pdf) provides two representative resume bullets, fourteen additional candidates, applied technical skills, and source references. Editable [Word](SLAM_ABC_Resume_Brief_EN.docx) and [plain text](SLAM_ABC_Resume_Brief_EN.txt) versions are included.

The Markdown report uses the adjacent `figures/` directory. Keep the directory together when copying the report.

## Versions and evidence

The report publication tag identifies this documentation package. Scientific evidence is tied to maintenance snapshot `a0db363bc224c85f5f11264005bf0d9595554b61`; the research release `v0.11.0-alpha.1` identifies `f1ceb0d38db01d1b342a8fe56ef578de1a9a5521`. Publication of these reports does not represent another scientific experiment or model fit. The current learned selector retains its recorded development status.

Historical evidence E08–E15 is supplied in [evidence/historical](evidence/historical). The original implementation archive is preserved byte for byte. [The evidence registry](source/evidence_registry.json) records its identity and the historical-document hashes. Report references link to the publication tag or to the scientific source snapshot. Local copies of historical evidence remain available for offline reading. Commands in the original archive describe historical execution environments; use the Rebuild section below for the current portable report build.

The package includes the numerical extracts used for figures and Appendix C, plus the correction-coefficient lineage record. Full image datasets, candidate outputs, model prediction tables, and the scientific runtime remain in the project workspace or research release. Their locations and verification scope are identified in the comprehensive report.

## Rebuild

Use Python 3.12, Pandoc, LibreOffice, and the reporting dependencies. The document environment is separate from the scientific dependency lock. Liberation Serif, Liberation Sans, Liberation Mono, Arial, and DejaVu Sans are the declared fonts; font substitution and office versions can affect pagination.

From this directory:

```text
python -m venv ../slam-abc-report-venv
```

Activate the virtual environment before installing dependencies. On Windows, activate `..\slam-abc-report-venv\Scripts\activate`; on Linux or macOS, use `source ../slam-abc-report-venv/bin/activate`. Then run:

```text
python -m pip install -r source/requirements-report.txt
python source/build_reports.py
```

If LibreOffice is not on PATH, provide `--soffice` with the path to its executable.

The builder regenerates references and numerical appendices, figures, final reports, the verification receipt, and the manifest. It uses the bundled numerical evidence and does not train or evaluate the scientific models. Word equation objects and contents page-reference fields remain editable. Update contents fields after manual editing.

## Verification

[REPORT_VERIFICATION.json](REPORT_VERIFICATION.json) records structural, citation, numerical, document-link, and page-bounds checks. [MANIFEST.json](MANIFEST.json) records relative paths, sizes, and SHA-256 hashes for all supplied files other than itself.
