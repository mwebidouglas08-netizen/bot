$ErrorActionPreference = "Stop"
Get-Process chrome -ErrorAction SilentlyContinue | Stop-Process -Force
Start-Process "C:\Program Files\Google\Chrome\Application\chrome.exe" -ArgumentList @(
  "--remote-debugging-port=9222",
  "--user-data-dir=$env:TEMP\odibet-discovery-profile"
)
Write-Host "Chrome started with remote debugging on port 9222."
Write-Host "Sign in to OdiBet manually, open Aviator chat, then run scripts/run_odibet_discovery.ps1"
