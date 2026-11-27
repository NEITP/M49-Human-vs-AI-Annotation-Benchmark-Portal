param([int]$Port = 8000, [switch]$NoWatchers)
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root
$python = Join-Path $root '.venv/Scripts/python.exe'
if (-not (Test-Path -LiteralPath $python)) { throw 'Install the project in .venv first.' }
$logs = Join-Path $root 'artifacts/automation'
New-Item -ItemType Directory -Force -Path $logs | Out-Null
if (Test-Path -LiteralPath (Join-Path $logs 'private-access.json')) {
    if ($Port -ne 8000) { throw 'Private access currently requires portal port 8000.' }
    & (Join-Path $PSScriptRoot 'start_private_access.ps1')
}
$portalReady = $false
try {
    $health = Invoke-RestMethod -Uri "http://127.0.0.1:$Port/health" -TimeoutSec 3
    if ($health.status -ne 'ok') { throw 'Unexpected health response' }
    $portalReady = $true
} catch {}
if (-not $portalReady) {
    if (Get-NetTCPConnection -LocalPort $Port -State Listen -ErrorAction SilentlyContinue) {
        throw "Port $Port is used by another service; choose a different -Port."
    }
    $portal = Start-Process -FilePath $python -ArgumentList @('-B', '-m', 'uvicorn', 'annotabench.api:app', '--host', '127.0.0.1', '--port', $Port, '--proxy-headers', '--forwarded-allow-ips', '127.0.0.1') -WorkingDirectory $root -WindowStyle Hidden -RedirectStandardOutput (Join-Path $logs 'portal.log') -RedirectStandardError (Join-Path $logs 'portal-error.log') -PassThru
    Write-Output "Started portal PID $($portal.Id)"
}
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
