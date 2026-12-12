$ErrorActionPreference = "Stop"
Set-Location (Join-Path $PSScriptRoot "..")
$python = $env:PYTHON_EXE
if (-not $python) {
  $default = "C:\Users\mwebi\AppData\Local\Programs\Python\Python38\python.exe"
  if (Test-Path $default) { $python = $default } else { $python = "python" }
}
& $python -m pip install --upgrade pip
& $python -m pip install "playwright>=1.48.0,<1.49.0"
Write-Host ""
Write-Host "Setup complete. Python 3.8 supports Playwright 1.48.x (1.49+ unavailable on Python 3.8)."
Write-Host "Next: close Chrome, start Chrome with remote debugging, then run scripts/run_odibet_discovery.ps1"
