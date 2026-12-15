@echo off
rem Rebuild, validate and publish Grand Empires Overhaul to the Steam Workshop.
set /p NOTE=What changed? (Enter to skip): 
python "%~dp0publish_mod.py" --note "%NOTE%"
pause
