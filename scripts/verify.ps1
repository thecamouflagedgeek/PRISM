# Check that a running PRISM installation is healthy. Works for Docker and native installs.
#   powershell -ExecutionPolicy Bypass -File scripts\verify.ps1 [-Url http://localhost:8080]
# Exit code 0 = healthy.
param([string]$Url = "")
$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
. "$PSScriptRoot\common.ps1"
if (-not $Url) { $Url = Read-EnvValue (Join-Path $Root ".env") "PRISM_PUBLIC_URL" }
if (-not $Url) { $Url = "http://localhost:8080" }
$Url = $Url.TrimEnd('/')
$failed = 0

function Get-Json([string]$Path) {
    try {
        $r = Invoke-WebRequest -UseBasicParsing -TimeoutSec 15 -Uri "$Url$Path"
        return @{ Status = [int]$r.StatusCode; Body = ($r.Content | ConvertFrom-Json) }
    } catch {
        $code = 0
        if ($_.Exception.Response) { $code = [int]$_.Exception.Response.StatusCode }
        return @{ Status = $code; Body = $null; Error = $_.Exception.Message }
    }
}

Write-Host "Checking PRISM at $Url"
try {
    $page = Invoke-WebRequest -UseBasicParsing -TimeoutSec 15 -Uri "$Url/"
    if ($page.Content -match "<div id=`"root`">") { Write-Ok "web UI loads" } else { Write-Warn "web page loaded but does not look like PRISM"; $failed++ }
} catch { Write-Warn "web UI not reachable: $($_.Exception.Message)"; $failed++ }

$h = Get-Json "/api/health"
if ($h.Status -eq 200) { Write-Ok "backend is up (/api/health)" } else { Write-Warn "backend not reachable (/api/health -> $($h.Status))"; $failed++ }

$r = Get-Json "/api/ready"
if ($r.Status -eq 200) {
    Write-Ok "database connected, migration $($r.Body.migration); model files $($r.Body.scorecard_artifacts); environment $($r.Body.env)"
    if ($r.Body.ocr -eq "available") { Write-Ok "OCR (Tesseract) available" } else { Write-Warn "OCR: $($r.Body.ocr)" }
} else { Write-Warn "not ready (/api/ready -> $($r.Status)). See the backend log."; $failed++ }

$m = Get-Json "/api/auth/method"
if ($m.Status -eq 200) { Write-Ok "sign-in method: $($m.Body.provider) ($($m.Body.channel))" }
elseif ($m.Status -eq 404) {
    Write-Warn "this server is an OLDER PRISM version without authenticator sign-in (it prints codes in the backend console). Another PRISM copy is probably using this port: run 'docker ps' and stop the old one (docs\TROUBLESHOOTING.md)"; $failed++
} else { Write-Warn "could not read the sign-in method (/api/auth/method -> $($m.Status))"; $failed++ }

$s = Get-Json "/api/integrations/status"
if ($s.Status -eq 200) {
    $sign = $s.Body.integrations | Where-Object { $_.key -eq "sign_in_codes" }
    if ($sign.configured) { Write-Ok "sign-in: $($sign.provider) configured" } else { Write-Warn "sign-in provider '$($sign.provider)' is not fully configured (docs\OTP_OPTIONS.md)"; $failed++ }
} else { Write-Warn "could not read /api/integrations/status ($($s.Status))"; $failed++ }

if ($failed) { Write-Host "$failed problem(s) found. See docs\TROUBLESHOOTING.md" -ForegroundColor Red; exit 1 }
Write-Host "PRISM is healthy." -ForegroundColor Green
