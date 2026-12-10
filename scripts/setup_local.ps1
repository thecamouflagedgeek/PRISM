# PRISM local (non-Docker) setup for Windows PowerShell. Run from the repository root:
#   powershell -ExecutionPolicy Bypass -File scripts\setup_local.ps1
# Creates .venv, installs backend + dev dependencies, installs frontend packages,
# and creates backend\.env from the template (never overwrites an existing one).
$ErrorActionPreference = "Stop"
$py = if (Get-Command py -ErrorAction SilentlyContinue) { "py -3.12" } else { "python" }
Invoke-Expression "$py -m venv .venv"
& .\.venv\Scripts\python.exe -m pip install --upgrade pip
& .\.venv\Scripts\python.exe -m pip install -r backend\requirements-dev.txt
if (-not (Test-Path backend\.env)) {
    Copy-Item backend\.env.example backend\.env
    $key  = & .\.venv\Scripts\python.exe -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
    $salt = & .\.venv\Scripts\python.exe -c "import secrets; print(secrets.token_urlsafe(32))"
    (Get-Content backend\.env) -replace '^PRISM_DOCUMENT_ENCRYPTION_KEY=$', "PRISM_DOCUMENT_ENCRYPTION_KEY=$key" `
                              -replace '^PRISM_ACCOUNT_REFERENCE_SALT=$', "PRISM_ACCOUNT_REFERENCE_SALT=$salt" |
        Set-Content -Encoding utf8 backend\.env
    Write-Host "Created backend\.env with generated encryption key and salt. Set PRISM_DATABASE_URL next."
}
Push-Location prism-frontend; npm ci --no-audit --no-fund; Pop-Location
Write-Host "Done. Next: set PRISM_DATABASE_URL in backend\.env, then: cd backend; ..\.venv\Scripts\alembic upgrade head"
