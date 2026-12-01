@echo off
setlocal
cd /d "%~dp0frontend"
rem Include the default Node.js location even when this terminal has an old PATH.
if exist "%ProgramFiles%\nodejs\npm.cmd" set "PATH=%ProgramFiles%\nodejs;%PATH%"
where npm.cmd >nul 2>&1
if errorlevel 1 (
    echo Node.js and npm were not found. Install Node.js LTS, then reopen your terminal.
    pause
    exit /b 1
)
if not exist node_modules (
    echo Frontend dependencies are missing. Run npm.cmd ci in the frontend directory first.
    pause
    exit /b 1
)
call npm.cmd run dev
pause
