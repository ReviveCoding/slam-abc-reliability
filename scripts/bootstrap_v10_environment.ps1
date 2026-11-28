[CmdletBinding()]
param(
    [switch]$Force
)

$ErrorActionPreference = 'Stop'
$Root = Split-Path -Parent $PSScriptRoot
$Venv = Join-Path $Root '.venv-v10'
$Python = Join-Path $Venv 'Scripts\python.exe'
$Log = Join-Path $env:TEMP 'slam_abc_v10_bootstrap.log'

Set-Location $Root
if ($Force -and (Test-Path $Venv)) {
    Remove-Item -Recurse -Force $Venv
}
if (-not (Test-Path $Python)) {
    $BasePython = (& py -3.11 -c "import sys; print(sys.executable)").Trim()
    if (-not $BasePython) {
        throw 'Python 3.11 is required to create .venv-v10.'
    }
    & $BasePython -m venv $Venv
}

& $Python -m pip install --upgrade pip *> $Log
& $Python -m pip install -r requirements-v10-lock.txt >> $Log 2>&1
if ($LASTEXITCODE -ne 0) {
    Get-Content $Log -Tail 100
    throw 'Failed to install the frozen v10 environment.'
}

$env:OPENBLAS_NUM_THREADS = '1'
$env:OMP_NUM_THREADS = '1'
$env:MKL_NUM_THREADS = '1'
& $Python scripts\check_v10_environment.py
if ($LASTEXITCODE -ne 0) {
    throw 'The frozen v10 environment did not pass validation.'
}

Write-Output "V10 environment ready: $Python"
