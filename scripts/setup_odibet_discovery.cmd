@echo off
setlocal
cd /d "%~dp0.."
if "%PYTHON_EXE%"=="" (
  if exist "C:\Users\mwebi\AppData\Local\Programs\Python\Python38\python.exe" (
    set "PYTHON_EXE=C:\Users\mwebi\AppData\Local\Programs\Python\Python38\python.exe"
  ) else (
    set "PYTHON_EXE=python"
  )
)
"%PYTHON_EXE%" -m pip install --upgrade pip
if errorlevel 1 exit /b %errorlevel%
"%PYTHON_EXE%" -m pip install "playwright>=1.48.0,<1.49.0"
if errorlevel 1 exit /b %errorlevel%
echo.
echo Setup complete. Python 3.8 supports Playwright 1.48.x (1.49+ unavailable on Python 3.8).
echo Next: close Chrome, start Chrome with remote debugging, then run scripts\run_odibet_discovery.cmd
