@echo off
cd /d "%~dp0"
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0START_GROUNDPROOF.ps1"
if errorlevel 1 pause
