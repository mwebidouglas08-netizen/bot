# User Guide — Current Limitations

## Purpose and safety

This application is intended for historical analysis, evidence review and simulation. It does not predict future crash points, guarantee profit, or place real-money bets. Historical outcomes do not prove future predictive advantage or profitability.

**Production is currently not ready.** A production frontend probe returned HTTP 500; API health and hosted persistence were not verified. Do not rely on it for operational monitoring or risk decisions.

## Authentication

The repository has both a Supabase Auth UI and a legacy application JWT login. They are not yet a unified authorization system. Production signup/signin, redirect, session, route permissions, and cross-user isolation have not been acceptance-tested. Do not use a production account until the auth cutover is complete.

## Data and monitor status

- `simulated` data is synthetic for local testing. It is not operator data.
- `import` is passive; it does not fetch external data by itself.
- `authorized_api` has no implemented adapter. Live monitoring is blocked until an authorized, documented source is supplied and safely integrated.
- Historical imports must preserve timestamp and source provenance and must not be marked as authorized-live.
- Production Realtime connectivity is not verified; provider health reported disconnected database/replication links.

## Fairness evidence

A SHA-256 commitment match means the revealed seed matches a published commitment. It does **not** prove the crash multiplier. Official seed concatenation, extraction, formula and independent vectors are not established. When outcome evidence is missing, the correct status is `INSUFFICIENT_DATA`; do not call heuristic/candidate calculations verified.

## Simulator and risk

The existing strategy simulator and risk screens are not production-validated against the hosted schema. Empty stored data must not be silently replaced by generated outcomes. Treat all simulation as historical/research-only, never a recommendation. Risk controls currently rely partly on in-process state and are not shown to persist across restart or across server instances.

## Real-money execution

Real-money execution is disabled. No authorized, documented official execution integration exists. Do not enable a flag, call private endpoints, or use a guessed operator API.

## Reporting problems

For production blockers, refer to root `PRODUCTION_AUDIT.md`, `FEATURE_IMPLEMENTATION_MATRIX.md`, and `PRODUCTION_TEST_REPORT.md`. Distinguish provider status metadata from successful application-level tests.
