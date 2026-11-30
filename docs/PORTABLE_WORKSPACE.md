# Portable SLAM-ABC workspace

This guide covers moving the complete research workspace to another 64-bit Windows computer and continuing from its verified checkpoint. The published v0.11.0-alpha.1 results and No-go decision remain unchanged. Setup, evidence verification, and data relocation do not run a new performance experiment.

## What to transfer

Copy the complete `SLAM-ABC` directory, including its Git metadata and sibling directories. The workspace currently uses `E:\SLAM-ABC`; a different drive letter or parent directory is allowed.

| Relative path | Purpose |
| --- | --- |
| `slam-abc-reliability/` | Working repository, complete Git history, tracked evidence, and locally restored historical inputs |
| `data/SLAM_ABC_v10/` | Original recording archives, acquisition/subset receipts, and extracted RGB-D data |
| `original-packages/` | Original source and handoff packages preserved with their original bytes |
| `release-assets/` | Published source/results packages, reports, manifests, and checksums |
| `environment/python311/` | Windows x64 CPython 3.11.9 runtime |
| `environment/git/` | Windows Git executable tree |
| `environment/wheelhouse/` | Offline Python packages for the supplied Windows environment |
| `backup/slam-abc-reliability.bundle` | Complete Git bundle for independent repository recovery |
| `verification/` | Transfer inventory, hashes, raw-data verification, and restoration records |

The workspace-level `START_HERE.md`, `VERIFY_WORKSPACE.py`, and `RESTORE_WORKSPACE.py` describe verification and recovery using paths relative to their own location. Read their documented options before recovery. The verification records identify what was actually copied and checked; a directory listing alone does not establish a complete transfer.

Keep the original packages, release assets, data, and Git bundle together. The release Source ZIP by itself does not contain the full history or original image recordings required for all reproduction paths.

## Set up on another Windows computer

Open PowerShell in `slam-abc-reliability`. On a new computer, preserve any copied virtual environment before creating a new one. The command below refuses to overwrite an earlier environment backup. Use the included Git and Python executables; no old C-drive path is required for setup.

```powershell
if (Test-Path -LiteralPath '.venv-v10') {
    if (Test-Path -LiteralPath '.venv-v10.previous') {
        throw 'Choose an unused backup name before preserving the copied environment.'
    }
    Rename-Item -LiteralPath '.venv-v10' -NewName '.venv-v10.previous'
}
$workspace = (Resolve-Path ..).Path
$env:Path = (Join-Path $workspace 'environment\git\cmd') + ';' + $env:Path
& ..\environment\python311\python.exe scripts/setup_v11_workspace.py --wheelhouse ..\environment\wheelhouse
if ($LASTEXITCODE -ne 0) { throw 'Workspace setup failed.' }
```

The helper checks the exact Python version and builds the repository's `.venv-v10` environment from the frozen package requirements. It restores missing historical evidence and validates existing copies before use. It does not replace different existing evidence or change published receipts.

Rebuild the virtual environment on the destination computer. A copied virtual environment can contain absolute paths to its original location and must not be treated as portable. The bundled runtime and wheels target 64-bit Windows. Other operating systems require a separately created exact environment and validation against the project contracts; they are not certified by this Windows handoff.

Local checks use the copied assets and Git objects. GitHub credentials are not part of the workspace. Authenticate on the destination computer only when fetching, pushing, or downloading a missing private asset.

## Verify code and saved evidence

From the repository root, check the Git state and run the complete local verification:

```powershell
git status --short
git log -1 --oneline

$threadVariables = @(
    'OPENBLAS_NUM_THREADS', 'OMP_NUM_THREADS', 'MKL_NUM_THREADS',
    'BLIS_NUM_THREADS', 'VECLIB_MAXIMUM_THREADS',
    'NUMEXPR_NUM_THREADS', 'GOTO_NUM_THREADS'
)
foreach ($threadVariable in $threadVariables) {
    Set-Item -Path "Env:$threadVariable" -Value '1'
}
$env:PYTHONDONTWRITEBYTECODE = '1'
$env:PYTHONUTF8 = '1'

& .\.venv-v10\Scripts\python.exe scripts/check_v10_environment.py --environment-only
if ($LASTEXITCODE -ne 0) { throw 'Environment verification failed.' }
& .\.venv-v10\Scripts\python.exe -m pytest -p no:cacheprovider -q
if ($LASTEXITCODE -ne 0) { throw 'Regression verification failed.' }
& .\.venv-v10\Scripts\python.exe scripts/audit_v11_phase2.py
if ($LASTEXITCODE -ne 0) { throw 'Upstream evidence verification failed.' }
& .\.venv-v10\Scripts\python.exe scripts/audit_v11_heads.py
if ($LASTEXITCODE -ne 0) { throw 'Latest evidence verification failed.' }
& .\.venv-v10\Scripts\python.exe scripts/verify_report_artifacts.py
if ($LASTEXITCODE -ne 0) { throw 'Report artifact verification failed.' }
```

Run audits without `--save` to preserve the committed receipts. The package verification records and the GitHub CI run establish which checkpoint was checked. A newly modified working tree needs its own verification.

## Verify and use relocated raw data

The original split receipts record the historical paths used by the experiment. Preserve those receipts byte-for-byte. Verify the relocated data independently:

```powershell
& .\.venv-v10\Scripts\python.exe scripts/verify_portable_data.py --data-root ..\data\SLAM_ABC_v10
if ($LASTEXITCODE -ne 0) { throw 'Relocated data verification failed.' }
```

The command prints its verification result and preserves the supplied transfer receipt. To save a new verification, pass `--output` with a new filename; an existing receipt is never overwritten. The verifier checks the frozen split, archive hashes, subset receipts, and image/index content hashes. The reusable `slam_reliability.v11.portable.load_portable_records(data_root, split_path=...)` adapter returns verified records with relocated paths in memory. It retains the identity and hash of the original sealed split.

Historical geometry runners do not automatically use this adapter. A future runner must explicitly consume the verified relocated records and write to a new output directory. Do not edit a sealed split to replace its old paths or claim that copying the images executed a geometry rerun. Existing cached v11 predictions and result audits can be checked without reopening the original image recordings.

## Recovery and transfer evidence

The following workspace-level records bind the transfer and restoration checks:

| Record under `verification/` | Meaning |
| --- | --- |
| `TRANSFER_MANIFEST.json` | Source/destination inventory and file hashes |
| `PORTABLE_DATA_VERIFICATION.json` | Original-data identity and relocated-content verification |
| `RESTORE_TEST.json` and `restore-test/` | Preserved historical recovery receipt and logs |
| `restore-runs/<run-id>/receipt.json` | Status, checkpoint, and outcome of one new recovery attempt |
| `restore-runs/<run-id>/` | Command logs and, when regression checks run, `tests.xml` |
| `SHA256SUMS.txt` | Checksums for the final handoff inventory |

New recovery records use a run identifier containing a UTC timestamp in `YYYYMMDDTHHMMSSZ` format and a unique suffix. Recovery output identifies the attempt's `receipt_path` and `log_directory`. Check the receipt's status and commit before resuming work; earlier receipts and logs remain available for comparison.

Use the workspace-level recovery helper for restoration into a fresh destination. The Git bundle provides local branches, tags, and their reachable history without a GitHub connection. Restored source still needs the accompanying historical assets, data, runtime, and wheels.

Before resuming research, confirm that the working commit and branch match the intended checkpoint. Preserve the restored baseline and start new work in a separate branch and output namespace. The [next-study protocol](V11_NEXT_EXPERIMENT_PROTOCOL.md) defines the current research plan and prerequisites.

## Standalone Git clone

A normal full Git clone can also be prepared without the portable bundle. Install Git and CPython 3.11.9, use the exact Python executable, and run:

```powershell
py -3.11 scripts/setup_v11_workspace.py
if ($LASTEXITCODE -ne 0) { throw 'Workspace setup failed.' }
```

The setup helper rejects a different Python patch version. Without an offline wheelhouse, package installation needs network access. Missing private release assets require authenticated GitHub CLI access. A normal clone does not acquire the original RGB-D image archives; preserve or obtain those separately and verify their receipts before image-level reproduction.

See the [repository README](../README.md), [v11 reproduction guide](../SLAM_ABC_v11_Reproduction_README.md), and [published release notes](../release/v0.11.0-alpha.1/RELEASE_NOTES.md) for the scientific scope and artifact definitions.

## Recovery inventory and historical document names

`backup/evidence/` contains the original release archives needed to reconstruct the ignored historical results after a fresh Git-bundle clone. `verification/SHA256SUMS.txt` checks `verification/WORKSPACE_MANIFEST.json`; that manifest records each durable file's relative path, byte count, and SHA-256. The workspace verifier also checks the current Git commit and complete-history state.

The original third-party note refers to the historical filename `REPORT_KO.md`. The current equivalents are the versioned analysis files linked from the repository README, including `SLAM_ABC_v11_Analysis_KO.md`. The original attribution and licensing text remains preserved.
