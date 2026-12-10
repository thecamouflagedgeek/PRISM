# Helper functions shared by the PRISM PowerShell scripts (dot-source this file).

function Write-Step([string]$Text) { Write-Host ""; Write-Host "==> $Text" -ForegroundColor Cyan }
function Write-Ok([string]$Text) { Write-Host "  OK  $Text" -ForegroundColor Green }
function Write-Warn([string]$Text) { Write-Host "  !!  $Text" -ForegroundColor Yellow }
function Fail([string]$Text) { Write-Host "  ERROR: $Text" -ForegroundColor Red; exit 1 }

function New-RandomBytes([int]$Count) {
    $bytes = New-Object byte[] $Count
    $rng = [System.Security.Cryptography.RandomNumberGenerator]::Create()
    $rng.GetBytes($bytes); $rng.Dispose()
    return ,$bytes
}

# URL-safe random string (no padding), e.g. for PRISM_SECRET_KEY.
function New-Secret([int]$Bytes = 32) {
    return [Convert]::ToBase64String((New-RandomBytes $Bytes)).TrimEnd('=').Replace('+', '-').Replace('/', '_')
}

# Fernet key: URL-safe base64 of 32 random bytes, with padding.
function New-FernetKey { return [Convert]::ToBase64String((New-RandomBytes 32)).Replace('+', '-').Replace('/', '_') }

# Copy a template .env file, replacing the given KEY=value lines. Written as UTF-8 without BOM.
function Write-EnvFile([string]$Template, [string]$Target, [hashtable]$Values) {
    $done = @{}
    $lines = foreach ($line in (Get-Content $Template)) {
        if ($line -match '^([A-Z0-9_]+)=') {
            $key = $Matches[1]
            if ($Values.ContainsKey($key)) { $done[$key] = $true; "$key=$($Values[$key])"; continue }
        }
        $line
    }
    foreach ($key in $Values.Keys) { if (-not $done.ContainsKey($key)) { $lines += "$key=$($Values[$key])" } }
    $utf8 = New-Object System.Text.UTF8Encoding($false)
    [System.IO.File]::WriteAllText((Join-Path (Get-Location) $Target), (($lines -join "`n") + "`n"), $utf8)
}

function Read-EnvValue([string]$File, [string]$Key) {
    if (-not (Test-Path $File)) { return "" }
    foreach ($line in (Get-Content $File)) { if ($line -match "^$Key=(.*)$") { return $Matches[1].Trim() } }
    return ""
}

# Returns the command (as an array) that runs Python 3.12, or $null.
function Find-Python312 {
    $candidates = @(@("py", "-3.12"), @("python3.12"), @("python"), @("python3"))
    foreach ($c in $candidates) {
        if (-not (Get-Command $c[0] -ErrorAction SilentlyContinue)) { continue }
        $rest = @($c | Select-Object -Skip 1)
        try { $v = & $c[0] @rest -c "import sys; print('%d.%d' % sys.version_info[:2])" 2>$null } catch { continue }
        if ($v -eq "3.12") { return ,$c }
    }
    return $null
}

function Find-Tesseract {
    $cmd = Get-Command tesseract -ErrorAction SilentlyContinue
    if ($cmd) { return $cmd.Source }
    foreach ($p in @("$env:ProgramFiles\Tesseract-OCR\tesseract.exe", "$env:LOCALAPPDATA\Programs\Tesseract-OCR\tesseract.exe",
                     "$env:LOCALAPPDATA\Tesseract-OCR\tesseract.exe")) {
        if ($p -and (Test-Path $p)) { return $p }
    }
    return $null
}

# The offline bundle is looked for next to the repository (..\PRISM_offline_bundle) unless given.
function Find-Bundle([string]$Root) {
    if ($env:PRISM_BUNDLE_DIR -and (Test-Path $env:PRISM_BUNDLE_DIR)) { return (Resolve-Path $env:PRISM_BUNDLE_DIR).Path }
    $candidate = Join-Path (Split-Path -Parent $Root) "PRISM_offline_bundle"
    if (Test-Path $candidate) { return (Resolve-Path $candidate).Path }
    return ""
}
