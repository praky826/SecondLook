# Open Gmail in Chrome with SecondLook's own profile, kept apart from your usual one.
$ErrorActionPreference = 'Stop'

try {
    $chrome = $null
    foreach ($hive in 'HKCU:', 'HKLM:') {
        $key = "$hive\SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths\chrome.exe"
        if (Test-Path $key) {
            $path = (Get-ItemProperty $key).'(default)'
            if ($path -and (Test-Path -LiteralPath $path)) { $chrome = $path; break }
        }
    }
    if (-not $chrome) {
        foreach ($root in $env:ProgramFiles, ${env:ProgramFiles(x86)}, $env:LOCALAPPDATA) {
            if (-not $root) { continue }
            $path = Join-Path $root 'Google\Chrome\Application\chrome.exe'
            if (Test-Path -LiteralPath $path) { $chrome = $path; break }
        }
    }
    if (-not $chrome) { throw "Google Chrome was not found. Install Chrome first." }

    # The same data folder as secondlook/paths.py.
    $data = $env:SECONDLOOK_DATA
    if (-not $data) { $data = Join-Path $env:LOCALAPPDATA 'SecondLook' }
    $profileDir = Join-Path $data 'chrome-profile'
    New-Item -ItemType Directory -Force -Path $profileDir | Out-Null

    Start-Process -FilePath $chrome -ArgumentList @(
        "--user-data-dir=`"$profileDir`"",
        '--force-renderer-accessibility',
        '--disable-features=CalculateNativeWinOcclusion',
        '--start-maximized',
        '--no-first-run',
        '--no-default-browser-check',
        'https://mail.google.com')
} catch {
    Write-Host "Could not open Gmail: $_" -ForegroundColor Red
    # The desktop shortcut hides this window, so also show a box.
    (New-Object -ComObject WScript.Shell).Popup("Could not open Gmail: $_", 0, 'SecondLook', 48) | Out-Null
    exit 1
}
