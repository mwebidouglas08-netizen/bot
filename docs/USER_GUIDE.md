# Legacy Dashboard Guide

For current Supabase Auth status and migration limitations, see the repository-root [`USER_GUIDE.md`](../USER_GUIDE.md). This document describes the retained legacy FastAPI dashboard behavior during migration.

## Overview
This platform monitors/imports Aviator round data, verifies fairness records using explicit algorithms, and runs configurable strategy simulations. It does **not** predict future crash points and does **not** place real-money bets.

## Login
1. Open Settings.
2. Log in with the admin credentials configured in backend environment (`ADMIN_USERNAME` / `ADMIN_PASSWORD`).
3. Admin login is required for importing rounds, running/saving simulations, and changing settings.

## Live Monitor
- Shows monitor connection/source/heartbeat and latest websocket messages.
- Sources:
  - `simulated`: backend generates simulated rounds for local testing.
  - `import`: backend waits for imported round data via API.
  - `authorized_api`: blocked unless a documented authorized operator API adapter is configured (not guessed).

## Round History
- Displays stored rounds (imported/simulated/authorized).
- Import rounds via `POST /api/rounds/import` (admin auth) with JSON array:
```json
[
  {"round_id":"5697476","multiplier":9.51,"status":"completed","source":"imported"}
]
```

## Fairness Verification
- Enter round ID, server seed, server-seed commitment hash, client seeds, hex/decimal/result as available.
- Choose algorithm explicitly:
  - `spribe_sha512_52bit_3pct`: plausible 52-bit crash formula (not production-verified for this operator without full preimage proof).
  - `sha256_first8_hex_dec_mod`: demo/simple explicit mode only.
  - `insufficient_data`/`auto`: conservative; returns INSUFFICIENT_DATA when proof is missing.
- The tool reports commitment match, calculated multiplier, match status, and notes. It will not guess unknown concatenation.

## Strategy Simulator
- Configure stake/cashout/stop-loss/stop-win/exposure/loss streak/cooldown.
- Run against stored or generated simulated rounds.
- Results are labeled simulation-only and include ROI, drawdown, streaks, and stop reason.

## Risk Management
- Risk limits are enforced by backend.
- Real-money execution is disabled by default and guarded.

## Safety
- No real-money automation.
- No undocumented SmartFox betting.
- Historical performance is not predictive.
