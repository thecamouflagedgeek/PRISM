# Start PRISM installed with scripts\install_native.ps1. Press Ctrl+C to stop.
#   powershell -ExecutionPolicy Bypass -File scripts\start_native.ps1 [-WebPort 8080] [-ApiPort 8000] [-LocalOnly]
param([int]$WebPort = 8080, [int]$ApiPort = 8000, [switch]$LocalOnly)
$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
Set-Location $Root
$venvPy = Join-Path $Root ".venv\Scripts\python.exe"
if (-not (Test-Path $venvPy)) { Write-Host "Run scripts\install_native.ps1 first." -ForegroundColor Red; exit 1 }
$hostArg = if ($LocalOnly) { "127.0.0.1" } else { "0.0.0.0" }
& $venvPy scripts\run_native.py --web-port $WebPort --api-port $ApiPort --web-host $hostArg
exit $LASTEXITCODE
