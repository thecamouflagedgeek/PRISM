# PRISM native install for Windows (no Docker, no administrator rights needed).
#
#   powershell -ExecutionPolicy Bypass -File scripts\install_native.ps1 -AdminPhone 98XXXXXXXX
#
# Optional: -AdminEmail you@iitb.ac.in  -BundleDir D:\PRISM_offline_bundle (offline install)
# What it does: checks prerequisites, creates .venv, installs Python packages, puts the web
# UI build in place, writes backend\.env with generated secrets, creates the database
# (embedded PostgreSQL by default), runs migrations and creates the first administrator.
# Start PRISM afterwards with: powershell -ExecutionPolicy Bypass -File scripts\start_native.ps1
param(
    [string]$AdminPhone = "",
    [string]$AdminEmail = "",
    [string]$AdminName = "PRISM administrator",
    [string]$BundleDir = "",
    [string]$DatabaseUrl = "embedded"
)
$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
Set-Location $Root
. "$PSScriptRoot\common.ps1"

Write-Step "Checking prerequisites"
$py = Find-Python312
if (-not $py) { Fail "Python 3.12 is required (https://www.python.org/downloads/ ; 'Install for me only' needs no admin rights)." }
Write-Ok "Python: $($py -join ' ')"
if (-not $BundleDir) { $BundleDir = Find-Bundle $Root }
if ($BundleDir) { Write-Ok "Offline bundle: $BundleDir" } else { Write-Host "  No offline bundle found; packages will be downloaded." }
$tesseract = Find-Tesseract
if ($tesseract) { Write-Ok "Tesseract OCR: $tesseract" } else { Write-Warn "Tesseract OCR not found. Digital PDFs work; scanned documents and photos will not be read. See docs\INSTALL.md." }

Write-Step "Creating the Python environment (.venv)"
if (-not (Test-Path .venv\Scripts\python.exe)) {
    $rest = @($py | Select-Object -Skip 1)
    & $py[0] @rest -m venv .venv
    if ($LASTEXITCODE) { Fail "could not create .venv" }
}
$venvPy = Join-Path $Root ".venv\Scripts\python.exe"
$pipArgs = @("-m", "pip", "install", "--disable-pip-version-check", "-r", "backend\requirements.lock")
if ($BundleDir -and (Test-Path "$BundleDir\wheels\windows")) { $pipArgs += @("--no-index", "--find-links", "$BundleDir\wheels\windows") }
& $venvPy @pipArgs
if ($LASTEXITCODE) { Fail "installing Python packages failed" }
Write-Ok "Python packages installed"

Write-Step "Preparing the web UI"
if ($BundleDir -and (Test-Path "$BundleDir\web-dist\index.html")) {
    if (Test-Path prism-frontend\dist) { Remove-Item -Recurse -Force prism-frontend\dist }
    Copy-Item -Recurse "$BundleDir\web-dist" prism-frontend\dist
    Write-Ok "Using the pre-built web UI from the bundle"
} elseif (Get-Command npm -ErrorAction SilentlyContinue) {
    Push-Location prism-frontend
    try {
        $env:VITE_API_URL = "/api"
        npm ci --no-audit --no-fund; if ($LASTEXITCODE) { Fail "npm ci failed" }
        npm run build; if ($LASTEXITCODE) { Fail "web UI build failed" }
    } finally { Pop-Location; Remove-Item Env:\VITE_API_URL -ErrorAction SilentlyContinue }
    Write-Ok "Web UI built"
} elseif (Test-Path prism-frontend\dist\index.html) {
    Write-Ok "Using the existing web UI build"
} else { Fail "No web UI build: use the offline bundle (-BundleDir) or install Node.js 22." }

Write-Step "Writing backend\.env"
if (Test-Path backend\.env) {
    Write-Ok "backend\.env already exists; left unchanged"
} else {
    if (-not $AdminPhone) { $AdminPhone = Read-Host "Administrator mobile number (used to sign in as the first lender/admin)" }
    $values = @{
        "PRISM_ENV" = "production"; "PRISM_DATABASE_URL" = $DatabaseUrl
        "PRISM_SECRET_KEY" = (New-Secret 48); "PRISM_ACCOUNT_REFERENCE_SALT" = (New-Secret 32)
        "PRISM_DOCUMENT_ENCRYPTION_KEY" = (New-FernetKey)
        "PRISM_CORS_ORIGINS" = "http://localhost:8080"; "PRISM_TRUST_PROXY_HEADERS" = "true"
        "PRISM_ADMIN_PHONE" = $AdminPhone; "PRISM_ADMIN_EMAIL" = $AdminEmail; "PRISM_ADMIN_NAME" = $AdminName
    }
    if ($tesseract) { $values["TESSERACT_CMD"] = $tesseract }
    Write-EnvFile "backend\.env.example" "backend\.env" $values
    Write-Ok "backend\.env created with new random secrets (keep this file private and backed up)"
}

Write-Step "Creating the database and the administrator"
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
$env:PYTHONIOENCODING = "utf-8"
& $venvPy scripts\run_native.py --migrate-only --seed-admin
if ($LASTEXITCODE) { Fail "database set-up failed" }

Write-Host ""
Write-Ok "Installation finished."
Write-Host "  Start PRISM:  powershell -ExecutionPolicy Bypass -File scripts\start_native.ps1"
Write-Host "  Then open:    http://localhost:8080"
Write-Host "  Sign in as the administrator on the Lender page with the authenticator app you just set up."
