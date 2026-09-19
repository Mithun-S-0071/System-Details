@echo off
title Hardware Diagnostics & System Details - Development
set "PATH=%LOCALAPPDATA%\Programs\nodejs;%PATH%"
echo ===================================================
echo Starting System Diagnostics Electron App (Win 7 Target)...
echo ===================================================
call .\node_modules\electron\dist\electron.exe .
if %ERRORLEVEL% NEQ 0 (
    echo.
    echo Electron process exited with code %ERRORLEVEL%
    pause
)
