# Install SecondLook for the current user. No administrator rights needed here.
$ErrorActionPreference = 'Stop'
$app = Split-Path -Parent $PSScriptRoot

function Find-Python {
    foreach ($version in '3.12', '3.11') {
        try {
            $exe = & py "-$version" -c "import sys; print(sys.executable)" 2>$null
            if ($LASTEXITCODE -eq 0 -and $exe) { return "$exe".Trim() }
        } catch { }
    }
    # Just installed: this window may not know about "py" yet.
    foreach ($folder in 'Python312', 'Python311') {
        $exe = Join-Path $env:LOCALAPPDATA "Programs\Python\$folder\python.exe"
        if (Test-Path -LiteralPath $exe) { return $exe }
    }
    return $null
}

try {
    Set-Location -LiteralPath $app

    $python = Find-Python
    if (-not $python) {
        Write-Host "Python 3.12 or 3.11 was not found."
        $answer = Read-Host "Install Python 3.12 now with winget? (y/n)"
        if ($answer -notmatch '^[Yy]') { throw "Install Python 3.12, then run install.bat again." }
        & winget install -e --id Python.Python.3.12
        $python = Find-Python
        if (-not $python) { throw "Python is not visible yet. Close this window and run install.bat again." }
    }
    Write-Host "Using $python"

    $venvPython = Join-Path $app '.venv\Scripts\python.exe'
    if (-not (Test-Path -LiteralPath $venvPython)) {
        & $python -m venv (Join-Path $app '.venv')
        if ($LASTEXITCODE -ne 0) { throw "Could not create .venv" }
    }
    & $venvPython -m pip install --upgrade pip
    & $venvPython -m pip install -r requirements.txt
    if ($LASTEXITCODE -ne 0) { throw "Installing the packages failed (see above)." }

    & $venvPython -m secondlook.model
    if ($LASTEXITCODE -ne 0) { throw "Downloading the face model failed. Check the internet and try again." }

    $desktop = [Environment]::GetFolderPath('Desktop')
    $shell = New-Object -ComObject WScript.Shell

    $link = $shell.CreateShortcut((Join-Path $desktop 'SecondLook.lnk'))
    $link.TargetPath = Join-Path $app 'run.bat'
    $link.WorkingDirectory = $app
    $link.WindowStyle = 7     # minimised
    $link.Save()

    $link = $shell.CreateShortcut((Join-Path $desktop 'Gmail (SecondLook).lnk'))
    $link.TargetPath = Join-Path $env:SystemRoot 'System32\WindowsPowerShell\v1.0\powershell.exe'
    $gmail = Join-Path $app 'scripts\gmail.ps1'
    $link.Arguments = "-NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File `"$gmail`""
    $link.WorkingDirectory = $app
    foreach ($root in $env:ProgramFiles, ${env:ProgramFiles(x86)}, $env:LOCALAPPDATA) {
        if (-not $root) { continue }
        $chrome = Join-Path $root 'Google\Chrome\Application\chrome.exe'
        if (Test-Path -LiteralPath $chrome) { $link.IconLocation = "$chrome,0"; break }
    }
    $link.Save()

    Write-Host ""
    Write-Host "Installed. Two shortcuts are on your desktop: SecondLook and Gmail (SecondLook)."
    Write-Host "Next: set_keys.bat (for AI replies), then check.bat."
} catch {
    Write-Host ""
    Write-Host "Install failed: $_" -ForegroundColor Red
    exit 1
}
