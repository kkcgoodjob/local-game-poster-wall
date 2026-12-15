$ErrorActionPreference = 'Stop'
$Root = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $Root

function Test-Healthy {
    try {
        Invoke-WebRequest -Uri 'http://127.0.0.1:8765/api/health' -UseBasicParsing -TimeoutSec 2 | Out-Null
        return $true
    } catch {
        return $false
    }
}

if (Test-Healthy) { exit 0 }

$Python = (Get-Command pythonw.exe -ErrorAction SilentlyContinue | Select-Object -First 1).Source
if (-not $Python) {
    $Python = (Get-Command pyw.exe -ErrorAction SilentlyContinue | Select-Object -First 1).Source
}
if (-not $Python) {
    $candidate = 'C:\Program Files\Python312\pythonw.exe'
    if (Test-Path $candidate) { $Python = $candidate }
}
if (-not $Python) {
    Write-Host 'Python was not found. Install Python 3.10+ and enable Add to PATH.' -ForegroundColor Yellow
    Read-Host 'Press Enter to exit'
    exit 1
}

$PyArgs = if ($Python -like '*pyw.exe') { @('-3', 'server.py') } else { @('server.py') }
$LogDir = Join-Path $Root 'data\logs'
New-Item -ItemType Directory -Force -Path $LogDir | Out-Null
$Stamp = Get-Date -Format 'yyyyMMdd-HHmmss'
$StdOut = Join-Path $LogDir "launch-$Stamp.out.log"
$StdErr = Join-Path $LogDir "launch-$Stamp.err.log"

Start-Process -FilePath $Python -ArgumentList $PyArgs -WorkingDirectory $Root -WindowStyle Hidden `
    -RedirectStandardOutput $StdOut -RedirectStandardError $StdErr

for ($i = 0; $i -lt 120; $i++) {
    Start-Sleep -Milliseconds 500
    if (Test-Healthy) { exit 0 }
}

Write-Host 'Server startup timed out. Check data\logs or run: python server.py' -ForegroundColor Yellow
if (Test-Path $StdErr) { Get-Content $StdErr -Tail 30 }
exit 1
