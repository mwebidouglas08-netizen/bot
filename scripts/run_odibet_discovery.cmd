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
"%PYTHON_EXE%" scripts\odibet_aviator_discovery.py --cdp http://127.0.0.1:9222 --out .\odibet_discovery.jsonl --poll-seconds 2 %*
