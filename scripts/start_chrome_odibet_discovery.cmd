@echo off
setlocal
taskkill /IM chrome.exe /F >nul 2>nul
start "" "C:\Program Files\Google\Chrome\Application\chrome.exe" --remote-debugging-port=9222 --user-data-dir="%TEMP%\odibet-discovery-profile"
echo Chrome started with remote debugging on port 9222.
echo Sign in to OdiBet manually, open Aviator chat, then run scripts\run_odibet_discovery.cmd
