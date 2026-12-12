# Read-only Chrome discovery

This is a **local, supervised discovery helper**, not a cloud monitor. It attaches to an already-open Google Chrome tab over a loopback-only Chrome DevTools Protocol (CDP) port. The account owner opens OdiBet, completes any required authentication/MFA themselves, and navigates to Aviator. The script never navigates, clicks, types, submits forms, calls private APIs, inspects network traffic, or reads cookies/local storage. It does not implement claims.

## Safety and privacy

- Use a dedicated Chrome profile with CDP bound only to `127.0.0.1`; never expose the CDP port to a LAN or the public internet. CDP grants full browser-control capability to local processes, although this helper uses read-only DOM calls.
- Manually authenticate and navigate. Do not automate or bypass MFA, CAPTCHA, verification, bot protection, or access controls. Stop if OdiBet does not permit this observation.
- The collector reads visible promotion-related text, visible timestamps, visible controls, and limited DOM shape hints. It does not serialize page HTML, input values, account balances, cookies, storage, or network data. It does not intentionally retain ordinary chat text. Redaction is best-effort; inspect the output locally before sharing.
- Discovery logs can contain sensitive promotion context. Keep them local, do not commit them, and redact them before support/sharing.
- No claim is performed; visible controls are reported as `claim_control_visible_not_clicked`. The helper does not call `browser.close()` and must not close the owner's Chrome.

## Supported Python and dependency pin

Use **64-bit CPython 3.11** for this discovery tool. It matches the backend container and CI version and is supported by the pinned Playwright release. Python 3.8 is not supported by these setup instructions. This is an isolated local environment; Playwright is deliberately not added to the FastAPI API requirements.

The dependency is pinned in `requirements.txt` (`playwright==1.66.0`). Attaching to an existing Chrome session does not require downloading Playwright's bundled Chromium browser.

## Setup on Windows

Run these commands from the repository root. The setup scripts locate their own folder, create an isolated virtual environment at `tools/odibet-discovery/.venv`, install the pinned dependency, and verify the import. They do not launch Chrome or access OdiBet.

### Command Prompt (CMD)

```cmd
tools\odibet-discovery\setup.cmd
```

### PowerShell

```powershell
& .\tools\odibet-discovery\setup.ps1
```

Install Python 3.11 x64 and the Python Launcher (`py`) first if the script reports that Python 3.11 is unavailable. Do not paste PowerShell syntax into CMD. Neither setup script runs `playwright install`; this helper attaches to the Chrome you start yourself.

## Start a dedicated Chrome profile

First confirm that OdiBet permits supervised automated UI observation. Close only the dedicated discovery Chrome instance when it is no longer needed; do not point CDP at your everyday Chrome profile. Manually sign in and navigate to Aviator. Complete any MFA challenge yourself. If a verification, CAPTCHA, block, or policy warning appears, stop and do not try to work around it.

### Command Prompt (CMD)

```cmd
"%ProgramFiles%\Google\Chrome\Application\chrome.exe" --remote-debugging-address=127.0.0.1 --remote-debugging-port=9222 --user-data-dir="%LOCALAPPDATA%\OdiBetDiscoveryChrome"
```

If Chrome is installed elsewhere, adjust only the executable path. Keep the `--remote-debugging-address=127.0.0.1` setting; never bind CDP to `0.0.0.0` or a LAN address.

### PowerShell

```powershell
& "$env:ProgramFiles\Google\Chrome\Application\chrome.exe" --remote-debugging-address=127.0.0.1 --remote-debugging-port=9222 --user-data-dir="$env:LOCALAPPDATA\OdiBetDiscoveryChrome"
```

## Run the observer

From the repository root, the first command lists only hostnames for already-open tabs. It exits without observing when no `--page-index` is provided. Choose the index for the tab you manually opened at OdiBet Aviator.

### Command Prompt (CMD)

```cmd
tools\odibet-discovery\.venv\Scripts\python.exe tools\odibet-discovery\readonly_chrome_discovery.py
tools\odibet-discovery\.venv\Scripts\python.exe tools\odibet-discovery\readonly_chrome_discovery.py --page-index N --output "%LOCALAPPDATA%\odibet-discovery.jsonl"
```

Replace `N` with the tab index printed by the first command.

### PowerShell

```powershell
& .\tools\odibet-discovery\.venv\Scripts\python.exe .\tools\odibet-discovery\readonly_chrome_discovery.py
& .\tools\odibet-discovery\.venv\Scripts\python.exe .\tools\odibet-discovery\readonly_chrome_discovery.py --page-index N --output "$env:LOCALAPPDATA\odibet-discovery.jsonl"
```

Replace `N` with the tab index printed by the first command. Stop with Ctrl+C. The output is newline-delimited JSON containing session status, generic chat-structure counts/hints, and deduplicated visible promotion candidates. Candidate text is not proof of an actual promotion or credit; the detector and account ledger must be separately validated. The local fingerprint is not an OdiBet-issued identifier.

## What to share for supervised discovery

Review the JSONL locally first. Share only a redacted excerpt containing relevant Rain/Free Bet candidate text, timestamp/state hints, and generic control labels. Remove account identifiers, personal chat content, amounts you do not want to share, and any sensitive context. Do not send Chrome profile directories, cookies, credentials, MFA codes, or session files.

A failed attach or empty observation is not evidence that OdiBet has no promotions: frames may be inaccessible, rendering may be canvas-based, the tab index may be wrong, or the generic DOM scan may miss its layout. The helper is a preparation/discovery aid, not an always-on monitor and not evidence that selectors work.

## Troubleshooting

- **`Python 3.11 was not found`:** Install CPython 3.11 x64 with the Windows Python Launcher, then reopen CMD/PowerShell and rerun setup.
- **CDP connection refused:** Start the dedicated Chrome command above, confirm port 9222 is loopback-only, and rerun the hostname-only tab listing.
- **No existing tabs:** Open the site and Aviator manually in the dedicated Chrome instance. The helper will not create or navigate a tab.
- **Authentication or challenge screen:** Stop and complete ordinary manual authentication only where permitted. Never automate or bypass a challenge.
- **PowerShell execution policy blocks the script:** Run the setup script from CMD with `tools\odibet-discovery\setup.cmd`; do not weaken system-wide execution policy for this tool.
