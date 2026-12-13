# PRISM set-up with Docker Compose on Windows (Docker Desktop).
#
#   powershell -ExecutionPolicy Bypass -File scripts\setup_docker.ps1 -AdminPhone 98XXXXXXXX
#
# Optional: -AdminEmail you@iitb.ac.in  -PublicUrl http://10.0.0.5:8080  -BundleDir D:\PRISM_offline_bundle
# Checks Docker, writes .env with generated secrets (never overwrites it), loads images from
# the offline bundle if there is one (otherwise builds them), starts the stack, waits until
# it is healthy, creates the first administrator and prints the address to open.
param(
    [string]$AdminPhone = "",
    [string]$AdminEmail = "",
    [string]$AdminName = "PRISM administrator",
    [string]$PublicUrl = "http://localhost:8080",
    [string]$BundleDir = ""
)
# Native tools (docker, git, npm) write progress to stderr; Windows PowerShell 5.1 would treat
# that as an error under "Stop". Every native call is checked with $LASTEXITCODE instead.
$ErrorActionPreference = "Continue"
$Root = Split-Path -Parent $PSScriptRoot
Set-Location -ErrorAction Stop $Root
. "$PSScriptRoot\common.ps1"

Write-Step "Checking prerequisites"
if (-not (Get-Command docker -ErrorAction SilentlyContinue)) { Fail "Docker is not installed. Install Docker Desktop (see docs\INSTALL.md)." }
docker info *> $null
if ($LASTEXITCODE) { Fail "Docker is installed but not running. Start Docker Desktop and try again." }
docker compose version *> $null
if ($LASTEXITCODE) { Fail "'docker compose' is not available. Update Docker Desktop." }
Write-Ok "Docker and Docker Compose are running"
if (-not $BundleDir) { $BundleDir = Find-Bundle $Root }

Write-Step "Writing .env"
if (Test-Path .env) {
    Write-Ok ".env already exists; left unchanged"
} else {
    if (-not $AdminPhone) { $AdminPhone = Read-Host "Administrator mobile number (used to sign in as the first lender/admin)" }
    $port = ([uri]$PublicUrl).Port
    Write-EnvFile ".env.example" ".env" @{
        "POSTGRES_PASSWORD" = (New-Secret 24); "PRISM_SECRET_KEY" = (New-Secret 48)
        "PRISM_ACCOUNT_REFERENCE_SALT" = (New-Secret 32); "PRISM_DOCUMENT_ENCRYPTION_KEY" = (New-FernetKey)
        "PRISM_PUBLIC_URL" = $PublicUrl.TrimEnd('/'); "PRISM_WEB_PORT" = "$port"
        "PRISM_ADMIN_PHONE" = $AdminPhone; "PRISM_ADMIN_EMAIL" = $AdminEmail; "PRISM_ADMIN_NAME" = $AdminName
    }
    Write-Ok ".env created with new random secrets (keep this file private and backed up)"
}

Write-Step "Checking that the web port is free"
$webPort = Read-EnvValue ".env" "PRISM_WEB_PORT"; if (-not $webPort) { $webPort = "8080" }
$own = @(docker compose ps -q 2>$null | ForEach-Object { $_.Substring(0, 12) })
foreach ($id in @(docker ps -q --filter "publish=$webPort")) {
    if ($own -contains $id.Substring(0, 12)) { continue }
    $labels = docker inspect --format "{{json .Config.Labels}}" $id | ConvertFrom-Json
    $name = (docker inspect --format "{{.Name}}" $id).TrimStart('/')
    $folder = $labels.'com.docker.compose.project.working_dir'
    Fail ("Port $webPort is already used by container '$name'" + $(if ($folder) { " from $folder" } else { "" }) +
          ". This is often an older PRISM copy, and the browser would reach it instead of this one. " +
          "Stop it first (cd to that folder, then: docker compose stop), or choose another port with PRISM_WEB_PORT in .env.")
}
Write-Ok "no other container is using port $webPort"

Write-Step "Getting the container images"
$build = "--build"
if ($BundleDir -and (Test-Path "$BundleDir\images\prism-images.tar")) {
    docker load -i "$BundleDir\images\prism-images.tar"
    if ($LASTEXITCODE) { Fail "docker load failed" }
    $build = "--no-build"
    Write-Ok "Images loaded from $BundleDir (no internet needed)"
} else { Write-Host "  No offline bundle found; images will be built (needs internet the first time)." }

Write-Step "Starting PRISM"
docker compose up -d $build
if ($LASTEXITCODE) { Fail "docker compose up failed. See: docker compose logs" }
$deadline = (Get-Date).AddMinutes(5)
do {
    Start-Sleep -Seconds 5
    $state = docker compose ps --format "{{.Service}}={{.Health}}" 2>$null
    $healthy = ($state | Where-Object { $_ -match "=healthy$" }).Count
} until ($healthy -ge 3 -or (Get-Date) -gt $deadline)
if ($healthy -lt 3) { docker compose ps; Fail "PRISM did not become healthy within 5 minutes. See: docker compose logs backend" }
Write-Ok "All three containers are healthy"

Write-Step "Creating the administrator"
$tty = @(); if ([Console]::IsInputRedirected) { $tty = @("-T") }
docker compose exec @tty backend python -m scripts.manage_users seed-admin
if ($LASTEXITCODE) { Fail "creating the administrator failed" }

$url = Read-EnvValue ".env" "PRISM_PUBLIC_URL"
Write-Host ""
Write-Ok "PRISM is running: $url"
Write-Host "  Check it any time:  powershell -ExecutionPolicy Bypass -File scripts\verify.ps1"
Write-Host "  Stop / start:       docker compose stop   /   docker compose start"
