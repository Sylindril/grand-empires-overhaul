@echo off
rem Double-click after a crash: saves RoN-crash-report.txt on the Desktop and opens it.
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0Crash-Report.ps1"
pause
