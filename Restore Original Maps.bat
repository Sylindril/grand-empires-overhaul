@echo off
rem Double-click to put the game's original maps back. Close the game first.
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0Install-Maps.ps1" -Restore
pause
