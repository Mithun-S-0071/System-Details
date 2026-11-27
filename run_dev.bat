@echo off
cd /d "%~dp0"
title Hardware Diagnostics & System Details - Development
set "PATH=%USERPROFILE%\.cargo\bin;%LOCALAPPDATA%\Microsoft\WinGet\Links;%PATH%"
echo ===================================================
echo Starting System Diagnostics Rust App...
echo ===================================================
cargo run --release
if %ERRORLEVEL% NEQ 0 (
    echo.
    echo Application exited with code %ERRORLEVEL%
    pause
)
