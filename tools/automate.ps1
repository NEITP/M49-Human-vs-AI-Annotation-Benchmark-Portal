# Chạy bước automation theo split và trả nguyên mã thoát Python.
param(
    [ValidateSet('pilot', 'final')][string]$Split = 'pilot',
    [ValidateSet('plan', 'infer', 'sync', 'collect', 'telemetry', 'evaluate', 'all')][string]$Step = 'all'
)
# Dừng khi lỗi và chuyển về gốc dự án để đường dẫn tương đối nhất quán.
$ErrorActionPreference = 'Stop'
Set-Location (Split-Path -Parent $PSScriptRoot)
# Dùng Python của môi trường dự án; thiếu môi trường thì từ chối chạy.
$python = Join-Path (Get-Location) '.venv/Scripts/python.exe'
if (-not (Test-Path -LiteralPath $python)) {
    throw 'Create .venv and install the project with .[test,inference] first.'
}
# Truyền nguyên split và step cho module automation.
& $python -B -m annotabench.automation --split $Split --step $Step
exit $LASTEXITCODE
