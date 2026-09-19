@echo off
title Hardware Diagnostics & System Details - Administrator Mode
echo Elevating to Administrator to read low-level SMART controller registers...
powershell -NoProfile -Command "Start-Process cmd -ArgumentList '/c `"%~dp0run_dev.bat`"' -Verb RunAs"
