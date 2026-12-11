# User Guide

## Purpose and limitations
This is a monitoring, historical analysis, fairness-evidence and simulation platform. It does not predict future crash points, guarantee profitability, or place real-money bets. Historical backtests do not predict future results. Live data requires an authorized source that is not currently connected.

## Authentication
The new `/login` page supports Supabase email/password registration, sign-in and password-reset requests when the public Supabase environment is configured. Supabase Auth redirects require the app URL in project allowlists. The pre-existing dashboard also retains a legacy admin API login while the backend/API user-ownership migration is pending; Supabase sign-in does not yet replace that legacy dashboard session. Do not expose a production service before this cutover is complete.

## Dashboard pages
- Overview and Analytics: aggregates persisted rounds and simulation outcomes.
- Live Monitor: reports backend WebSocket and Supabase Realtime connection status. A configured channel requires RLS, publication membership and an active Supabase Realtime service; inactive/unconfigured states are not live data.
- Round History: distinguishes imported, authorized-live, simulated and unknown source records.
- Fairness: only mark `VERIFIED` after independent reproduction of authoritative preimage, hashing, extraction and multiplier formula. The available Aviator bundle does not prove the full algorithm; absent proof is `INSUFFICIENT_DATA`.
- Strategy Simulator: simulated results only; generated inputs are labeled as synthetic, and no result is a recommendation or profitability guarantee.
- Risk: risk controls must be enforced by the trusted API/worker; browser form values are never an authorization boundary.

## Data import and monitoring
Historical imports must be labeled `historical_import`. Do not mark them as `authorized_live`. Persistent monitoring is unavailable until an authorized data source and separately hosted worker are configured. Do not connect to undocumented operator endpoints or betting messages.

## Real-money safety
Bet execution is disabled. No official, documented operator transaction integration was supplied. Do not attempt to enable real-money activity using a flag or guessed API.
