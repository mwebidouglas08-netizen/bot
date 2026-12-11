# Deployment Guide

## Current state: NOT READY

The existing Vercel project `bot` has backend (FastAPI/Python) and frontend (Next.js) services and an aliased production deployment. Vercel metadata reports the deployment build as ready, but the production frontend returned HTTP 500 on 2026-12-11; `/api/health` could not be fetched. The Vercel project environment inventory returned empty. Supabase BOT is active, but its normalized schema is incompatible with legacy SQLAlchemy models, and Realtime reports DB/replication disconnected. No Vercel environment values, database schema/data rows, or deployment were changed in this audit segment. Supabase Auth redirect settings were updated earlier and now read back as the production URL plus localhost callback.

See `PRODUCTION_AUDIT.md`, `PRODUCTION_REMEDIATION_PLAN.md`, `PRODUCTION_TEST_REPORT.md`, and `PRODUCTION_ENVIRONMENT_REFERENCE.md` for evidence, gates, and variable handling.

## Existing deployment routing

The existing root `vercel.json` defines:

- `backend`: `backend/`, FastAPI/Python.
- `frontend`: `frontend/`, Next.js.
- `/api/*` requests route to backend; other paths route to frontend.

Browser-facing calls should remain relative/same-origin. Do not use browser `localhost` service URLs in production.

## Do not deploy by simply adding a DATABASE_URL

The Vercel runtime rejects SQLite when `VERCEL=1`, and `backend/app/database.py` constructs an engine at import. The missing production DB configuration is a likely cause of the observed runtime failure. But current ORM tables and field types do not match the hosted BOT schema. A URL alone is not a repair and could lead to failed queries or unintended schema drift.

First complete a table-by-table persistence mapping, isolated integration tests, credentials/access design, migration and backup review, and a degraded-health behavior. Then configure backend-only secrets in Vercel. Never expose service-role keys, DB URLs, admin passwords, signing secrets, or operator credentials as `NEXT_PUBLIC_*`.

## Worker and Realtime

Vercel request functions are not the place for long-running monitor or in-process WebSocket tasks. Current Vercel lifespan skips these tasks. No worker host or authorized data adapter is verified. Do not advertise live monitoring; do not treat synthetic source as live. Realtime publication contains rounds and simulation sessions, but service status reports DB/replication disconnected. Confirm this is restored and test subscriber visibility before relying on it.

## Auth and security

Auth site URL currently reads `https://bot-phi-blond.vercel.app`; localhost is in redirect allowlist. SMTP is not configured. Supabase sign-in and legacy app API auth are not unified. Do not expose to new production users until login, callback, authorization and RLS behavior pass test-user acceptance. Keep real-money operations disabled.

## Release procedure (after remediation)

1. Verify Vercel and Supabase project identity and target environment.
2. Review additive migration diff, backup/export, and rollback plan; apply only to isolated project first.
3. Configure distinct preview and production secrets in provider secret manager. Record names/owners only; never retrieve values into logs/docs.
4. Deploy preview from current branch; verify build SHA, health/readiness, Auth, DB CRUD/owner scope, worker, Realtime and recovery.
5. Run security, dependency, secret-history, and backup-restore checks.
6. Promote only after production acceptance checklist in `PRODUCTION_TEST_REPORT.md` passes. Record UTC time, deployment SHA, endpoint evidence and blockers.
7. Verify rollback mechanism and alerting. Keep real-money false.

## Local development

See `docs/DEPLOYMENT.md` for the retained local/Docker development path. Local SQLite tests do not establish compatibility with Supabase production schema.
