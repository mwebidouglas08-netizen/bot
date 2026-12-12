# Read-only Chrome discovery

This is a **local, supervised discovery helper**, not a cloud monitor. It attaches Playwright to an already-open Google Chrome tab over a loopback-only Chrome DevTools Protocol (CDP) port. The account owner opens OdiBet, completes any required authentication/MFA themselves, and navigates to Aviator. The script never navigates, clicks, types, submits forms, calls private APIs, inspects network traffic, or reads cookies/local storage. It does not implement claims.

## Safety and privacy

- Use an isolated Chrome profile, bound only to `127.0.0.1`; never expose the CDP port to a LAN or the public internet. CDP grants full control of the browser to local processes, even though this helper uses only DOM reads.
- Manually authenticate and navigate. Do not automate or bypass MFA, CAPTCHA, verification, bot protection, or access controls. Stop if the service disallows this observation.
- The collector examines visible DOM text and visible UI controls in the selected tab and its visible frames. It emits promotional text candidates, visible timestamps, generic DOM/class hints, counts of ordinary-chat-shaped containers (without their content), and nearby claim button labels/status only. It does not intentionally collect ordinary chat text, names, email fields, URLs beyond hostnames, screenshots, or account balances. Sender/handle redaction is best-effort; review local JSONL before sharing it.
- Discovery logs can still contain sensitive promotion context. Keep them local, do not commit them, and redact them before support/sharing.
- No automated claim is performed; visible claim buttons are reported as `not_clicked`. The helper does not issue a browser-close command; only its local Playwright/CDP client is shut down when it exits.

## Setup

Use a local Python environment, not the production backend environment:

```bash
python -m venv .venv-discovery
# Windows PowerShell: .venv-discovery\Scripts\Activate.ps1
# macOS/Linux:       source .venv-discovery/bin/activate
python -m pip install -r tools/odibet-discovery/requirements.txt
```

Start a dedicated Chrome instance with a fresh profile and loopback-only remote debugging, then manually sign in and navigate to the Aviator view. Example (adjust the Chrome executable path as needed):

```bash
# macOS/Linux
 google-chrome --remote-debugging-address=127.0.0.1 --remote-debugging-port=9222 \
   --user-data-dir="$HOME/.odibet-discovery-chrome"

# Windows PowerShell (adjust Chrome path if needed)
& "$env:ProgramFiles\Google\Chrome\Application\chrome.exe" `
  --remote-debugging-address=127.0.0.1 --remote-debugging-port=9222 `
  --user-data-dir="$env:LOCALAPPDATA\OdiBetDiscoveryChrome"
```

Keep the Chrome window visible and under the account owner's control. Open the page first. Then list tabs (the tool prints hostnames only), note the desired tab index, and start observation:

```bash
python tools/odibet-discovery/readonly_chrome_discovery.py
python tools/odibet-discovery/readonly_chrome_discovery.py --page-index 1 \
  --output "$HOME/odibet-discovery.jsonl"
```

Stop with Ctrl+C. The output is newline-delimited JSON and includes `discovery_session_started`, chat structure summaries, deduplicated `visible_promotion_candidate` observations, and `discovery_session_stopped`. The event identifier is a local SHA-256 fingerprint of the sanitized observation; it is not an OdiBet-provided identifier. Use the logs to establish real DOM behavior only after the owner has confirmed that observation is allowed. A failure to see a container/event is not evidence that the site has none: frames may be inaccessible, rendering may be canvas-based, selectors may change, or the chosen tab may be wrong.

The local tool is not the persistent cloud browser architecture. It does not upload logs to FastAPI/Supabase and does not establish that a cloud login or unattended operation is allowed.
