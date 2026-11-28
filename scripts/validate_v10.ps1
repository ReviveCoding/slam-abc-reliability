[CmdletBinding()]
param(
    [switch]$SkipTests,
    [switch]$SkipDerivedArtifacts
)

$ErrorActionPreference = 'Stop'
$Root = Split-Path -Parent $PSScriptRoot
$Python = Join-Path $Root '.venv-v10\Scripts\python.exe'
if (-not (Test-Path $Python)) {
    throw 'Missing .venv-v10. Run scripts\bootstrap_v10_environment.ps1 first.'
}

Set-Location $Root
$env:OPENBLAS_NUM_THREADS = '1'
$env:OMP_NUM_THREADS = '1'
$env:MKL_NUM_THREADS = '1'

& $Python scripts\check_v10_environment.py
if ($LASTEXITCODE -ne 0) { throw 'Environment validation failed.' }

if (-not $SkipTests) {
    & $Python -m pytest -q
    if ($LASTEXITCODE -ne 0) { throw 'V10 test suite failed.' }
}

& $Python experiments\run_v10_audit.py
if ($LASTEXITCODE -ne 0) { throw 'V10 independent audit failed.' }

if (-not $SkipDerivedArtifacts) {
    & $Python experiments\run_v10_sparse_diagnostics.py
    if ($LASTEXITCODE -ne 0) { throw 'Sparse diagnostics failed.' }
    & $Python experiments\run_v10_cross_family.py
    if ($LASTEXITCODE -ne 0) { throw 'Cross-family analysis failed.' }
    & $Python experiments\run_v10_downstream_readiness.py
    if ($LASTEXITCODE -ne 0) { throw 'Downstream readiness evaluation failed.' }
    & $Python experiments\plot_v10_sparse_results.py
    if ($LASTEXITCODE -ne 0) { throw 'V10 figure generation failed.' }
}

& $Python scripts\check_v10_environment.py --write
if ($LASTEXITCODE -ne 0) { throw 'Final environment binding failed.' }

Write-Output 'V10 validation completed successfully.'
