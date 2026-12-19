#Requires -Version 5.1
<#
.SYNOPSIS
  Install and run the reduced-core TubeHaus Atlas extension on native Windows.
.DESCRIPTION
  This installs UNVERIFIED, independently unreviewed software. It does not claim
  clean Windows 10/11 support, real search/playback, optional helpers, Docker,
  WSL2, WARP, or the separate TubeHaus desktop app. Review this script and the
  exact repository commit before running it. The helper venv is separate from
  the extension's program/data/cache/logs roots.
.EXAMPLE
  powershell -NoProfile -ExecutionPolicy RemoteSigned -File .\extensions\tubehaus\install-windows.ps1
.EXAMPLE
  .\extensions\tubehaus\install-windows.ps1 -SmokeOnce
#>
param(
    [string]$RepoRoot = (Resolve-Path (Join-Path $PSScriptRoot "..\..")).Path,
    [string]$InstallRoot = (Join-Path $env:LOCALAPPDATA "Atlas\TubeHaus"),
    [string]$Confirmation,
    [switch]$SmokeOnce
)

Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"
$phrase = "INSTALL UNVERIFIED TUBEHAUS ON WINDOWS"

if ([Environment]::OSVersion.Platform -ne [PlatformID]::Win32NT -or -not [Environment]::Is64BitOperatingSystem) {
    throw "This installer requires native 64-bit Windows."
}
$pythonCommand = Get-Command python -ErrorAction Stop
& $pythonCommand.Source -c "import struct,sys; assert sys.version_info >= (3,11); assert struct.calcsize('P') * 8 == 64"
if ($LASTEXITCODE -ne 0) {
    throw "Python 3.11 or newer, 64-bit, is required for the Atlas helper."
}

Write-Warning "UNVERIFIED SOFTWARE: independent review and clean Windows 10/11 acceptance are incomplete."
Write-Warning "Only the reduced core will be installed. Optional SABR/yt-dlp/FFmpeg/bgutil/whisper helpers remain disabled."
Write-Host "Program, data, cache, and logs will be separated under: $InstallRoot"
$confirmation = if ($PSBoundParameters.ContainsKey("Confirmation")) {
    $Confirmation # Non-interactive CI/invocation; the exact phrase is still mandatory.
} else {
    Read-Host "Type exactly '$phrase' to install and run"
}
if ($confirmation -cne $phrase) {
    throw "Acknowledgement did not match. Nothing was installed."
}

$helperRoot = Join-Path $env:LOCALAPPDATA "Atlas\TubeHausHelper"
$helperPython = Join-Path $helperRoot "Scripts\python.exe"
if (-not (Test-Path $helperPython)) {
    & $pythonCommand.Source -m venv $helperRoot
    if ($LASTEXITCODE -ne 0) { throw "Unable to create the helper virtual environment." }
}
& $helperPython -m pip install --disable-pip-version-check --require-hashes -r (Join-Path $RepoRoot "requirements-dev.txt")
if ($LASTEXITCODE -ne 0) { throw "Hashed helper dependency installation failed." }
& $helperPython -m pip install --no-deps --no-build-isolation $RepoRoot
if ($LASTEXITCODE -ne 0) { throw "Atlas helper installation failed." }

$cli = Join-Path $helperRoot "Scripts\atlas-extension.exe"
$manifest = Join-Path $RepoRoot "extensions\tubehaus\tubehaus.manifest.json"
$roots = [ordered]@{
    program = Join-Path $InstallRoot "program"
    data = Join-Path $InstallRoot "data"
    cache = Join-Path $InstallRoot "cache"
    logs = Join-Path $InstallRoot "logs"
}

function Invoke-Atlas {
    param([string[]]$Arguments)
    & $cli @Arguments
    if ($LASTEXITCODE -ne 0) {
        throw "Atlas command failed with exit code $LASTEXITCODE. No further lifecycle step was attempted."
    }
}

$common = @("--manifest", $manifest)
foreach ($name in $roots.Keys) {
    $common += @("--$name", $roots[$name])
}
$installArguments = @("--repo-root", $RepoRoot, "install") + $common + @(
    "--os", "windows", "--arch", "x64", "--accept-unverified", $confirmation
)
$receipt = Join-Path $roots["program"] "atlas-extension-receipt.json"
if (Test-Path $receipt) {
    $installArguments += "--update"
}
Invoke-Atlas -Arguments $installArguments

$receiptData = Get-Content -Raw -Path $receipt | ConvertFrom-Json
if ($receiptData.installationMode -ne "unverified-acknowledged" -or
    $receiptData.platformSupport -ne "unverified" -or
    $receiptData.platformVerification -ne "not-run" -or
    $receiptData.trustReviewStatus -ne "proposed") {
    throw "The installation receipt does not match the authorized unverified TubeHaus scope."
}
$installedPython = Join-Path $roots["program"] "python\python.exe"
if (-not (Test-Path -PathType Leaf $installedPython)) {
    throw "The pinned Windows Python runtime is missing after installation."
}

$runArguments = @("--repo-root", $RepoRoot, "run") + $common + @(
    "--os", "windows", "--arch", "x64", "--accept-unverified", $confirmation
)
if ($SmokeOnce) {
    $runArguments += "--smoke-once"
}
Write-Host "TubeHaus will use http://127.0.0.1:8080 (loopback only)."
Write-Host "Keep this window open. Press Ctrl+C to stop the complete Windows Job Object."
Invoke-Atlas -Arguments $runArguments
