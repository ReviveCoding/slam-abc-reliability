param(
    [string]$Repository = "ReviveCoding/slam-abc-reliability",
    [string]$Tag = ""
)

Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

$Root = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
Set-Location $Root
if ([string]::IsNullOrWhiteSpace($Tag)) {
    $Tag = "v$((Get-Content VERSION -Raw).Trim())"
}
$Version = $Tag.TrimStart('v')
$Branch = (& git branch --show-current).Trim()
if ([string]::IsNullOrWhiteSpace($Branch)) {
    throw "Publish from a named branch, not detached HEAD."
}

function Require-Command([string]$Name) {
    if (-not (Get-Command $Name -ErrorAction SilentlyContinue)) {
        throw "Required command '$Name' is not installed or not on PATH."
    }
}

Require-Command git
Require-Command gh

& gh auth status --hostname github.com | Out-Host
if ($LASTEXITCODE -ne 0) {
    throw "GitHub CLI is not authenticated. Run: gh auth login"
}

if (-not (& git config --get user.name)) {
    & git config user.name "Jinwoo Bae"
}
if (-not (& git config --get user.email)) {
    & git config user.email "71413722+ReviveCoding@users.noreply.github.com"
}

& git add --all
& git diff --cached --quiet
if ($LASTEXITCODE -ne 0) {
    & git commit -m "Private research preview $Tag"
}

$RepoExists = $true
$Visibility = $null
$RepoView = & gh repo view $Repository --json visibility --jq '.visibility' 2>$null
if ($LASTEXITCODE -eq 0) {
    $Visibility = ($RepoView | Out-String).Trim()
} else {
    $RepoExists = $false
}

if (-not $RepoExists) {
    & gh repo create $Repository `
        --private `
        --description "Private research repository for reliability-conditioned RGB-D pose estimation" `
        --source . `
        --remote origin `
        --push
} else {
    if ($Visibility -ne "PRIVATE") {
        & gh repo edit $Repository --visibility private --accept-visibility-change-consequences
    }
    $Remote = $null
    try { $Remote = (& git remote get-url origin).Trim() } catch {}
    $ExpectedRemote = "https://github.com/$Repository.git"
    if ([string]::IsNullOrWhiteSpace($Remote)) {
        & git remote add origin $ExpectedRemote
    } elseif ($Remote -ne $ExpectedRemote -and $Remote -ne "git@github.com:$Repository.git") {
        & git remote set-url origin $ExpectedRemote
    }
    & git push -u origin $Branch
}

$RemoteTagExists = $false
& git ls-remote --exit-code --tags origin "refs/tags/$Tag" *> $null
if ($LASTEXITCODE -eq 0) { $RemoteTagExists = $true }
if (-not $RemoteTagExists) {
    & git tag -a $Tag -m "SLAM-ABC private research preview $Tag"
    & git push origin $Tag
}

$Notes = Join-Path $Root "release/RELEASE_NOTES_$Tag.md"
$FullResults = Join-Path $Root "release/assets/SLAM_ABC_${Tag}_Full_Results.zip"
$Reproduction = Join-Path $Root "release/assets/SLAM_ABC_${Tag}_Reproducibility_Bundle.zip"
$PrimaryAsset = if (Test-Path $FullResults) { $FullResults } else { $Reproduction }
$Assets = @(
    $PrimaryAsset,
    (Join-Path $Root "release/assets/SLAM_ABC_${Tag}_Analysis_KO.md"),
    (Join-Path $Root "release/assets/SLAM_ABC_${Tag}_SHA256.txt")
)
foreach ($Asset in @($Notes) + $Assets) {
    if (-not (Test-Path $Asset)) { throw "Missing release file: $Asset" }
}

& gh release view $Tag --repo $Repository *> $null
$ReleaseExists = ($LASTEXITCODE -eq 0)
$Title = "SLAM-ABC $Tag Private Research Preview"
if (-not $ReleaseExists) {
    & gh release create $Tag @Assets `
        --repo $Repository `
        --title $Title `
        --notes-file $Notes `
        --prerelease
} else {
    & gh release edit $Tag `
        --repo $Repository `
        --title $Title `
        --notes-file $Notes `
        --prerelease
    & gh release upload $Tag @Assets --repo $Repository --clobber
}

$Commit = (& git rev-parse HEAD).Trim()
$RepoJson = & gh repo view $Repository --json url,visibility,nameWithOwner
$ReleaseUrl = (& gh release view $Tag --repo $Repository --json url --jq '.url').Trim()
$Receipt = [ordered]@{
    repository = $Repository
    branch = $Branch
    tag = $Tag
    commit = $Commit
    repository_metadata = ($RepoJson | ConvertFrom-Json)
    release_url = $ReleaseUrl
    published_at_utc = (Get-Date).ToUniversalTime().ToString("o")
}
$Receipt | ConvertTo-Json -Depth 8 | Set-Content -Encoding UTF8 (Join-Path $Root "release/PUBLISH_RECEIPT.json")
Write-Host "Private repository and pre-release are ready: $ReleaseUrl"
