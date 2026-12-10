# Build the PRISM offline bundle on a Windows computer that has internet, Docker Desktop,
# Python 3.12 and Node.js 22. The bundle lets PRISM be installed with no internet at all.
#
#   powershell -ExecutionPolicy Bypass -File scripts\build_offline_bundle.ps1 [-Out D:\PRISM_offline_bundle]
#        [-TesseractInstaller C:\Downloads\tesseract-ocr-w64-setup-5.x.exe] [-SkipImages]
#
# Contents (kept OUTSIDE git, several GB):
#   images\prism-images.tar   prism-backend, prism-web and postgres:16-alpine (docker load)
#   wheels\windows, wheels\linux  every Python package for Python 3.12 (pip --no-index)
#   web-dist\                 pre-built web UI for the native install
#   source\prism.bundle       the git repository (git clone prism.bundle PRISM)
#   installers\               Tesseract installer if given with -TesseractInstaller
#   SHA256SUMS.txt, BUNDLE_INFO.txt
param(
    [string]$Out = "",
    [string]$TesseractInstaller = "",
    [switch]$SkipImages
)
# Native tools (docker, git, npm) write progress to stderr; Windows PowerShell 5.1 would treat
# that as an error under "Stop". Every native call is checked with $LASTEXITCODE instead.
$ErrorActionPreference = "Continue"
$Root = Split-Path -Parent $PSScriptRoot
Set-Location -ErrorAction Stop $Root
. "$PSScriptRoot\common.ps1"
if (-not $Out) { $Out = Join-Path (Split-Path -Parent $Root) "PRISM_offline_bundle" }
New-Item -ItemType Directory -Force -ErrorAction Stop $Out, "$Out\images", "$Out\wheels\windows", "$Out\wheels\linux", "$Out\source", "$Out\installers" | Out-Null
$version = "1.0.0"
$py = Find-Python312
if (-not $py) { Fail "Python 3.12 is needed to download the wheels" }
$pyRest = @($py | Select-Object -Skip 1)

if (-not $SkipImages) {
    Write-Step "Building and saving the container images"
    $env:PRISM_VERSION = $version
    # Compose needs these to be set even to build; the values are not stored in the images.
    foreach ($name in "POSTGRES_PASSWORD", "PRISM_SECRET_KEY", "PRISM_ACCOUNT_REFERENCE_SALT") {
        if (-not (Test-Path "Env:\$name")) { Set-Item "Env:\$name" "build-only-placeholder-value-not-used-at-runtime" }
    }
    docker compose build; if ($LASTEXITCODE) { Fail "docker compose build failed" }
    docker pull postgres:16-alpine; if ($LASTEXITCODE) { Fail "docker pull postgres failed" }
    docker save -o "$Out\images\prism-images.tar" "prism-backend:$version" "prism-web:$version" postgres:16-alpine
    if ($LASTEXITCODE) { Fail "docker save failed" }
    Write-Ok "images saved"
}

Write-Step "Downloading Python packages"
& $py[0] @pyRest -m pip download --disable-pip-version-check --timeout 120 --retries 10 -r backend\requirements.lock -d "$Out\wheels\windows" `
    --only-binary=:all: --platform win_amd64 --python-version 3.12 --implementation cp
if ($LASTEXITCODE) { Fail "downloading Windows wheels failed" }
& $py[0] @pyRest -m pip download --disable-pip-version-check --timeout 120 --retries 10 -r backend\requirements.lock -d "$Out\wheels\linux" `
    --only-binary=:all: --platform manylinux2014_x86_64 --platform manylinux_2_17_x86_64 --platform manylinux_2_28_x86_64 `
    --python-version 3.12 --implementation cp
if ($LASTEXITCODE) { Fail "downloading Linux wheels failed" }
Write-Ok "wheels downloaded"

Write-Step "Building the web UI"
Push-Location prism-frontend
try {
    $env:VITE_API_URL = "/api"
    npm ci --no-audit --no-fund; if ($LASTEXITCODE) { Fail "npm ci failed" }
    npm run build; if ($LASTEXITCODE) { Fail "web build failed" }
} finally { Pop-Location }
if (Test-Path "$Out\web-dist") { Remove-Item -Recurse -Force "$Out\web-dist" }
Copy-Item -ErrorAction Stop -Recurse prism-frontend\dist "$Out\web-dist"
Write-Ok "web UI built"

Write-Step "Packing the source code"
$branch = (git rev-parse --abbrev-ref HEAD).Trim()
$commit = (git rev-parse HEAD).Trim()
git bundle create "$Out\source\prism.bundle" HEAD $branch
if ($LASTEXITCODE) { Fail "git bundle failed" }
if ($TesseractInstaller) { Copy-Item -ErrorAction Stop $TesseractInstaller "$Out\installers\"; Write-Ok "Tesseract installer copied" }
else { Write-Warn "No -TesseractInstaller given: download it separately for native Windows installs (docs\INSTALL.md)." }

Write-Step "Writing checksums"
@("PRISM offline bundle", "version: $version", "source: branch $branch, commit $commit",
  "built: $(Get-Date -Format s)", "", "Install: see docs\INSTALL.md, section 'Offline installation'.") |
    Set-Content -Encoding utf8 "$Out\BUNDLE_INFO.txt"
Get-ChildItem -Recurse -File $Out | Where-Object { $_.Name -ne "SHA256SUMS.txt" } | ForEach-Object {
    "{0}  {1}" -f (Get-FileHash -Algorithm SHA256 $_.FullName).Hash.ToLower(), $_.FullName.Substring($Out.Length + 1)
} | Set-Content -Encoding utf8 "$Out\SHA256SUMS.txt"
$size = (Get-ChildItem -Recurse -File $Out | Measure-Object Length -Sum).Sum / 1GB
Write-Ok ("Bundle ready in {0} ({1:N2} GB)" -f $Out, $size)
