@echo off
setlocal EnableExtensions
set "SCRIPT_DIR=%~dp0"
set "VENV_DIR=%SCRIPT_DIR%.venv"

where py >nul 2>&1
if errorlevel 1 (
  echo Python Launcher for Windows was not found. Install Python 3.11 x64 from python.org and enable the launcher.
  exit /b 1
)

py -3.11 -c "import sys; raise SystemExit(0 if sys.version_info[:2] == (3, 11) else 1)" >nul 2>&1
if errorlevel 1 (
  echo Python 3.11 was not found. Install Python 3.11 x64; Python 3.8 is not supported by this setup.
  exit /b 1
)

py -3.11 -m venv "%VENV_DIR%"
if errorlevel 1 exit /b 1
"%VENV_DIR%\Scripts\python.exe" -m pip install --upgrade pip
if errorlevel 1 exit /b 1
"%VENV_DIR%\Scripts\python.exe" -m pip install -r "%SCRIPT_DIR%requirements.txt"
if errorlevel 1 exit /b 1
"%VENV_DIR%\Scripts\python.exe" -c "import sys; from importlib.metadata import version; print('Discovery environment ready:', sys.version.split()[0], 'Playwright', version('playwright'))"
if errorlevel 1 exit /b 1

echo Setup complete. No browser was launched and no OdiBet account was accessed.
exit /b 0
