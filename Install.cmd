@echo off
setlocal
cd /d "%~dp0" || exit /b 1
if not exist "NemesisSetup.exe" (
    call "%~dp0build.cmd"
    if errorlevel 1 (
        echo Installation stopped. Check write access and .NET Framework 4.5 or later.
        pause
        exit /b 1
    )
)
if not exist "NemesisSetup.exe" exit /b 1
start "" "%~dp0NemesisSetup.exe"
