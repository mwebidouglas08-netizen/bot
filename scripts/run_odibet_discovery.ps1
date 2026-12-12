$ErrorActionPreference = "Stop"
Set-Location (Join-Path $PSScriptRoot "..")
$python = $env:PYTHON_EXE
if (-not $python) {
  $default = "C:\Users\mwebi\AppData\Local\Programs\Python\Python38\python.exe"
  if (Test-Path $default) { $python = $default } else { $python = "python" }
}
& $python scripts/odibet_aviator_discovery.py --cdp http://127.0.0.1:9222 --out ./odibet_discovery.jsonl --poll-seconds 2 @args
