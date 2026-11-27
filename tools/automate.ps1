param(
    [ValidateSet('pilot', 'final')][string]$Split = 'pilot',
    [ValidateSet('plan', 'infer', 'sync', 'collect', 'evaluate', 'all')][string]$Step = 'all'
)
$ErrorActionPreference = 'Stop'
Set-Location (Split-Path -Parent $PSScriptRoot)
$python = Join-Path (Get-Location) '.venv/Scripts/python.exe'
if (-not (Test-Path -LiteralPath $python)) {
    throw 'Create .venv and install the project with .[test,inference] first.'
}
& $python -B -m annotabench.automation --split $Split --step $Step
exit $LASTEXITCODE
