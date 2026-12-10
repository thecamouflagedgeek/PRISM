# Back up or restore a Docker Compose PRISM installation (database + uploaded documents).
#
#   powershell -ExecutionPolicy Bypass -File scripts\backup_docker.ps1                  # back up to backups\<time>
#   powershell -ExecutionPolicy Bypass -File scripts\backup_docker.ps1 -Restore backups\20261210-1530
#
# A backup folder holds prism.dump (pg_dump custom format) and documents.tar.gz. The .env file
# is NOT copied: keep your own safe copy of it. Without the same PRISM_DOCUMENT_ENCRYPTION_KEY
# the restored documents cannot be read, and without the same PRISM_SECRET_KEY every
# authenticator has to be set up again.
# Restore replaces the current database and documents. The web UI is stopped meanwhile.
param([string]$Restore = "")
# Native tools (docker, git, npm) write progress to stderr; Windows PowerShell 5.1 would treat
# that as an error under "Stop". Every native call is checked with $LASTEXITCODE instead.
$ErrorActionPreference = "Continue"
$Root = Split-Path -Parent $PSScriptRoot
Set-Location -ErrorAction Stop $Root
. "$PSScriptRoot\common.ps1"
$user = Read-EnvValue ".env" "POSTGRES_USER"; if (-not $user) { $user = "prism" }
$db = Read-EnvValue ".env" "POSTGRES_DB"; if (-not $db) { $db = "prism" }

function Invoke-Checked([string]$What) {
    & docker @args
    if ($LASTEXITCODE) { Fail "$What failed (docker $($args -join ' '))" }
}

if (-not $Restore) {
    $target = Join-Path "backups" (Get-Date -Format "yyyyMMdd-HHmmss")
    New-Item -ItemType Directory -Force -ErrorAction Stop $target | Out-Null
    Write-Step "Backing up to $target"
    Invoke-Checked "database dump" compose exec -T db pg_dump -U $user -d $db -Fc -f /tmp/prism.dump
    Invoke-Checked "copying the dump" compose cp db:/tmp/prism.dump "$target\prism.dump"
    Invoke-Checked "cleaning up" compose exec -T db rm -f /tmp/prism.dump
    Invoke-Checked "documents archive" compose exec -T backend tar -C /data -czf /tmp/documents.tar.gz documents
    Invoke-Checked "copying the documents" compose cp backend:/tmp/documents.tar.gz "$target\documents.tar.gz"
    Invoke-Checked "cleaning up" compose exec -T backend rm -f /tmp/documents.tar.gz
    Get-ChildItem $target | ForEach-Object { Write-Ok ("{0}  {1:N0} bytes" -f $_.Name, $_.Length) }
    Write-Host "Copy this folder somewhere safe (another disk). Keep .env separately and privately."
    exit 0
}

if (-not (Test-Path "$Restore\prism.dump") -or -not (Test-Path "$Restore\documents.tar.gz")) { Fail "$Restore must contain prism.dump and documents.tar.gz" }
Write-Step "Restoring from $Restore (current data will be replaced)"
Invoke-Checked "stopping the web UI" compose stop web
Invoke-Checked "copying the dump" compose cp "$Restore\prism.dump" db:/tmp/prism.dump
Invoke-Checked "database restore" compose exec -T db pg_restore -U $user -d $db --clean --if-exists --no-owner --single-transaction /tmp/prism.dump
Invoke-Checked "cleaning up" compose exec -T db rm -f /tmp/prism.dump
Invoke-Checked "copying the documents" compose cp "$Restore\documents.tar.gz" backend:/tmp/documents.tar.gz
Invoke-Checked "documents restore" compose exec -T backend sh -c "find /data/documents -mindepth 1 -delete && tar -C /data -xzf /tmp/documents.tar.gz"
# docker compose cp writes the archive as root, so remove it as root.
Invoke-Checked "cleaning up" compose exec -T -u root backend rm -f /tmp/documents.tar.gz
Invoke-Checked "restarting the backend" compose restart backend
Invoke-Checked "starting the web UI" compose up -d web
Write-Ok "Restore finished. Run scripts\verify.ps1 to check."
