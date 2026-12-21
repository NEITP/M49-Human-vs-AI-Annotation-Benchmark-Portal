# Khởi động portal và watcher Pilot/Final; có lựa chọn chỉ chạy portal.
param([int]$Port = 8000, [switch]$NoWatchers)
$ErrorActionPreference = 'Stop'
# Chuyển về gốc dự án và kiểm tra môi trường Python.
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root
$python = Join-Path $root '.venv/Scripts/python.exe'
if (-not (Test-Path -LiteralPath $python)) { throw 'Install the project in .venv first.' }
# Chuẩn bị log và áp dụng private access nếu đã có cấu hình.
$logs = Join-Path $root 'artifacts/automation'
New-Item -ItemType Directory -Force -Path $logs | Out-Null
if (Test-Path -LiteralPath (Join-Path $logs 'private-access.json')) {
    if ($Port -ne 8000) { throw 'Private access currently requires portal port 8000.' }
    & (Join-Path $PSScriptRoot 'start_private_access.ps1')
}
# Thử health trước; chỉ khởi động portal khi cổng chưa bị dịch vụ khác chiếm.
$portalReady = $false
$health = $null
try {
    $health = Invoke-RestMethod -Uri "http://127.0.0.1:$Port/health" -TimeoutSec 3
} catch {}
if ($null -ne $health -and $health.status -eq 'ok') {
    if ($health.demo_mode -or $health.local_review_mode) {
        throw "Port $Port serves a read-only preview. Choose another -Port for the signed-in workflow."
    }
    $portalReady = $true
}
if (-not $portalReady) {
    if (Get-NetTCPConnection -LocalPort $Port -State Listen -ErrorAction SilentlyContinue) {
        throw "Port $Port is used by another service; choose a different -Port."
    }
    $portal = Start-Process -FilePath $python -ArgumentList @('-B', '-m', 'uvicorn', 'annotabench.api:app', '--host', '127.0.0.1', '--port', $Port, '--proxy-headers', '--forwarded-allow-ips', '127.0.0.1') -WorkingDirectory $root -WindowStyle Hidden -RedirectStandardOutput (Join-Path $logs 'portal.log') -RedirectStandardError (Join-Path $logs 'portal-error.log') -PassThru
    Write-Output "Started portal PID $($portal.Id)"
}
# Khởi động watcher theo split, tôn trọng STOP và tách log launcher; watcher tự giành khóa OS.
foreach ($split in $(if ($NoWatchers) { @() } else { @('pilot', 'final') })) {
    $folder = Join-Path $logs $split
    New-Item -ItemType Directory -Force -Path $folder | Out-Null
    if (Test-Path -LiteralPath (Join-Path $folder 'STOP')) {
        Write-Output "Watcher $split remains stopped (STOP file exists)."
        continue
    }
    # The worker acquires an OS file lock; duplicate starts exit without doing work.
    $process = Start-Process -FilePath $python -ArgumentList @('-B', 'tools/watch_workflow.py', '--split', $split) -WorkingDirectory $root -WindowStyle Hidden -RedirectStandardOutput (Join-Path $folder 'launcher.log') -RedirectStandardError (Join-Path $folder 'launcher-error.log') -PassThru
    Write-Output "Requested $split watcher PID $($process.Id)"
}
Write-Output "Workflow: http://127.0.0.1:$Port/workflow.html"
