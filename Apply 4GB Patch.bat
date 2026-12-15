@echo off
rem Double-click to let Rise of Nations use 4 GB of memory. Close the game first.
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0Apply-4GB-Patch.ps1"
pause
