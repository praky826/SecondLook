# Run the checking tool (secondlook.tools.doctor).
$ErrorActionPreference = 'Stop'
$app = Split-Path -Parent $PSScriptRoot
Set-Location -LiteralPath $app
$python = Join-Path $app '.venv\Scripts\python.exe'
if (-not (Test-Path -LiteralPath $python)) {
    Write-Host "Not installed yet: run install.bat first."
    exit 1
}
. (Join-Path $PSScriptRoot 'keys.ps1')
Import-SecondLookKeys
$ErrorActionPreference = 'Continue'
& $python -m secondlook.tools.doctor @args
exit $LASTEXITCODE
