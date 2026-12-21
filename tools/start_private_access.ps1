# Mở truy cập riêng qua Tailscale Serve; portal và gateway lắng nghe loopback.
$ErrorActionPreference = 'Stop'
# Xác định gốc dự án, môi trường Python và công cụ mạng.
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root
$python = Join-Path $root '.venv/Scripts/python.exe'
$tailscale = 'C:\Program Files\Tailscale\tailscale.exe'
if (-not (Test-Path $tailscale)) { throw 'Install Tailscale and sign in first.' }
# Yêu cầu Tailscale đang kết nối và kiểm tra định dạng tên miền trước khi dựng origin.
$network = & $tailscale status --json | ConvertFrom-Json
if ($network.BackendState -ne 'Running') { throw 'Sign in and connect Tailscale before starting private access.' }
$hostname = $network.Self.DNSName.TrimEnd('.')
if ($hostname -notmatch '^[a-zA-Z0-9.-]+\.ts\.net$') { throw 'Unexpected tailnet hostname.' }
$env:ANNOTABENCH_CVAT_PUBLIC = "https://${hostname}:8443"
# Lưu cấu hình origin tại vùng vận hành cục bộ.
$logs = Join-Path $root 'artifacts/automation'
New-Item -ItemType Directory -Force -Path $logs | Out-Null
@{cvat_public_origin=$env:ANNOTABENCH_CVAT_PUBLIC} | ConvertTo-Json | Set-Content -Encoding utf8 (Join-Path $logs 'private-access.json')
# Kiểm tra tiến trình giữ cổng; chỉ tái sử dụng đúng module và cấu hình proxy tương thích.
foreach ($service in @(@{Name='portal';Module='annotabench.api:app';Port=8000},@{Name='cvat-gateway';Module='annotabench.cvat_gateway:app';Port=18080})) {
    $listeners = Get-NetTCPConnection -LocalPort $service.Port -State Listen -ErrorAction SilentlyContinue
    if ($listeners) {
        foreach ($listener in $listeners) {
            $running = Get-CimInstance Win32_Process -Filter "ProcessId=$($listener.OwningProcess)"
            if ($running.CommandLine -notlike "*$($service.Module)*") { throw "Port $($service.Port) belongs to another process." }
        }
        if ($service.Name -eq 'portal') {
            $health = Invoke-RestMethod -Uri 'http://127.0.0.1:8000/health' -Headers @{'X-Forwarded-Proto'='https'} -TimeoutSec 5
            if ($health.request_scheme -ne 'https' -or $health.cvat_public_origin -ne $env:ANNOTABENCH_CVAT_PUBLIC) {
                throw 'Portal has incompatible proxy/URL configuration. Stop the verified project portal process and rerun this script; refusing silent reuse.'
            }
        }
        Write-Output "Reusing $($service.Name). Restart it if hostname or configuration changed."
    } else {
        Start-Process -FilePath $python -ArgumentList @('-B','-m','uvicorn',$service.Module,'--host','127.0.0.1','--port',$service.Port,'--proxy-headers','--forwarded-allow-ips','127.0.0.1') -WorkingDirectory $root -WindowStyle Hidden -RedirectStandardOutput (Join-Path $logs "$($service.Name).log") -RedirectStandardError (Join-Path $logs "$($service.Name)-error.log") | Out-Null
    }
}
# Công bố hai dịch vụ qua HTTPS và kiểm tra mã thoát từng lệnh.
& $tailscale serve --bg --https=443 http://127.0.0.1:8000
if ($LASTEXITCODE -ne 0) { throw 'Could not configure portal Serve.' }
& $tailscale serve --bg --https=8443 http://127.0.0.1:18080
if ($LASTEXITCODE -ne 0) { throw 'Could not configure CVAT Serve.' }
Write-Output "Portal: https://$hostname/login.html"
Write-Output "CVAT: https://${hostname}:8443/tasks"
