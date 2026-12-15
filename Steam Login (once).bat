@echo off
rem First-time SteamCMD login for publishing Grand Empires Overhaul.
rem Your password and Steam Guard code go straight into SteamCMD; these scripts never store them.
set "STEAMCMD="
for /f "delims=" %%p in ('python "%~dp0publish_mod.py" --steamcmd-path') do set "STEAMCMD=%%p"
if not exist "%STEAMCMD%" (
    echo Could not find or download SteamCMD.
    pause
    exit /b 1
)
echo.
echo  STEAM LOGIN FOR PUBLISHING (needed only once per PC)
echo  ---------------------------------------------------
set /p STEAMUSER=1) Your Steam LOGIN name (not your display name):
echo.
echo 2) On your phone open the Steam app, tap the Steam Guard / shield icon,
echo    and type the 5-character code you see there.
echo    (Do NOT tap "approve" - use the code. It changes every 30 seconds, so
echo    type your password quickly in the next step.)
set /p GUARDCODE=   Steam Guard code:
echo.
echo 3) Now type your Steam password when SteamCMD asks for it (it stays hidden).
echo.
"%STEAMCMD%" +set_steam_guard_code %GUARDCODE% +login %STEAMUSER% +quit
echo.
python "%~dp0publish_mod.py" --save-user %STEAMUSER%
pause
