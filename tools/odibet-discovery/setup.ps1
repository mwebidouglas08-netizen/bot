$ErrorActionPreference = 'Stop'
$scriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$venvDir = Join-Path $scriptDir '.venv'
$python = Join-Path $venvDir 'Scripts\python.exe'

$launcher = Get-Command py -ErrorAction SilentlyContinue
if (-not $launcher) {
    throw 'Python Launcher for Windows was not found. Install Python 3.11 x64 from python.org and enable the launcher.'
}

& py -3.11 -c 'import sys; raise SystemExit(0 if sys.version_info[:2] == (3, 11) else 1)'
if ($LASTEXITCODE -ne 0) {
    throw 'Python 3.11 was not found. Install Python 3.11 x64; Python 3.8 is not supported by this setup.'
}

& py -3.11 -m venv $venvDir
if ($LASTEXITCODE -ne 0) { throw 'Could not create the discovery virtual environment.' }
& $python -m pip install --upgrade pip
if ($LASTEXITCODE -ne 0) { throw 'Could not upgrade pip in the discovery environment.' }
& $python -m pip install -r (Join-Path $scriptDir 'requirements.txt')
if ($LASTEXITCODE -ne 0) { throw 'Could not install the pinned discovery dependencies.' }
& $python -c 'import sys; from importlib.metadata import version; print("Discovery environment ready:", sys.version.split()[0], "Playwright", version("playwright"))'
if ($LASTEXITCODE -ne 0) { throw 'Discovery environment verification failed.' }
Write-Host 'Setup complete. No browser was launched and no OdiBet account was accessed.'
