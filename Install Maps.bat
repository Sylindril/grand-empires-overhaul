@echo off
rem Double-click to install the Grand Empires maps into the game. Close the game first.
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0Install-Maps.ps1"
pause
