# Start SecondLook. Extra arguments go to the program.
$ErrorActionPreference = 'Stop'
$app = Split-Path -Parent $PSScriptRoot

# This window is minimised, so a failure also needs a box on the screen.
function Show-Problem($text) {
    Write-Host $text
    # 0x30: warning icon. 0x1000: stay on top.
    $null = (New-Object -ComObject WScript.Shell).Popup($text, 0, 'SecondLook', 0x1030)
}
trap {
    Show-Problem "SecondLook could not start: $_"
    exit 1
}

Set-Location -LiteralPath $app
$python = Join-Path $app '.venv\Scripts\python.exe'
if (-not (Test-Path -LiteralPath $python)) {
    Show-Problem "Not installed yet: run install.bat first."
    exit 1
}
. (Join-Path $PSScriptRoot 'keys.ps1')
Import-SecondLookKeys
$ErrorActionPreference = 'Continue'
& $python -m secondlook @args
$code = $LASTEXITCODE
if ($code -ne 0) {
    Show-Problem "SecondLook did not start, or stopped with an error. Its window on the taskbar may say why."
}
exit $code
