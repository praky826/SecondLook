@echo off
rem Start again minimised: an open console would cover the desktop icons.
setlocal
if defined SECONDLOOK_MINIMISED goto run
set "SECONDLOOK_MINIMISED=1"
start "SecondLook" /min /d "%~dp0." "%ComSpec%" /c .\run_dev.bat %*
exit /b
:run
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0scripts\run.ps1" --dev %*
if errorlevel 1 pause
