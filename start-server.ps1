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
    Write-Host '未找到 Python。请先安装 Python 3.10+，并勾选 Add Python to PATH。' -ForegroundColor Yellow
    Read-Host '按回车退出'
    exit 1
}

$args = if ($Python -like '*pyw.exe') { @('-3', 'server.py') } else { @('server.py') }
Start-Process -FilePath $Python -ArgumentList $args -WorkingDirectory $Root -WindowStyle Hidden

for ($i = 0; $i -lt 20; $i++) {
    Start-Sleep -Milliseconds 500
    if (Test-Healthy) { exit 0 }
}

Write-Host '服务启动超时，请使用 python server.py 查看错误信息。' -ForegroundColor Yellow
exit 1
