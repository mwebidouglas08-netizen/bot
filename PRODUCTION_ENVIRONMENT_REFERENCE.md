# Production Environment Reference

**Purpose:** operational map for the existing Aviator Analysis Platform. This file intentionally lists variable names and handling only; no credential values belong here.
**Status date:** 2026-12-11.

## Environments and ownership

| Resource | Identity / role | Current evidence | Configuration owner |
|---|---|---|---|
| Vercel project | `bot`; services mode; project `prj_2qgvcRisibGEXf8nOPoZRxzcwrj8`; linked repository; production alias `bot-phi-blond.vercel.app` | Production deployment is READY but root fetch returned HTTP 500; project environment inventory empty. | Authorized Vercel project owner |
| Vercel service `backend` | FastAPI / Python | Build completed in deployment logs; no durable DB config; Vercel disables long-lived tasks by source design. | Backend operator |
| Vercel service `frontend` | Next.js | Frontend bundle exists, production fetch returns HTTP 500. | Frontend operator |
| Supabase BOT | ref `lxczixbtysnqklocrqjk`, `eu-west-1` | Metadata ACTIVE_HEALTHY; Auth/DB/REST reported healthy, Realtime DB and replication disconnected. | Authorized Supabase project owner |
| Local developer | repository `.env` and local SQLite | Development only. Never use local SQLite or local credentials as production values. | Individual developer |
| Operator data source | no approved source recorded | `authorized_api` is a placeholder; external authorization/spec unavailable. | Operator/vendor approval required |

## Configuration variables

### Backend-only (never expose as `NEXT_PUBLIC_*`)

| Name | Purpose | Current handling / target |
|---|---|---|
| `DATABASE_URL` | Durable Postgres connection for backend | Required for production persistence; Vercel project currently has none. Use least-privileged pooled connection; local default SQLite is rejected on Vercel. Do not set until schema adapter and migration plan are reviewed. |
| `SUPABASE_URL` | Supabase project API origin | Server-side only unless intentionally public for the frontend; validate exact BOT project. |
| `SUPABASE_SERVICE_ROLE_KEY` | Backend privileged Supabase operations | Secret; server-only, never browser, logs, screenshots, docs or Git. Rotate if disclosed. Prefer scoped DB role for normal API operations. |
| `SECRET_KEY` | Legacy backend JWT signing secret | Unique random >=32 bytes in production. Avoid keeping parallel JWT architecture; never reuse Supabase signing keys. |
| `ADMIN_USERNAME`, `ADMIN_PASSWORD` | Legacy bootstrap credentials | Do not configure until legacy admin auth is removed or explicitly required; unique, strong secret manager values. No defaults in production. |
| `AUTHORIZED_OPERATOR_API_BASE_URL`, `AUTHORIZED_OPERATOR_API_KEY` | Future approved ingestion adapter | Blocked until documented authorization and source contract. Server-only. Do not guess endpoint or credentials. |
| `APP_ENV` | Environment switch | Set `production` in production; config validates secret strength. |
| `CORS_ORIGINS` | Exact browser origins if cross-origin needed | Prefer same-origin Vercel rewrite; never wildcard with credentials. |
| `MONITOR_SOURCE` | `import`, `simulated`, or approved adapter | Production must not imply live when source is simulated or unconfigured. Current code defaults to `simulated`, which must be corrected before production monitoring. |
| `REAL_MONEY_ENABLED` | Real-money execution guard | Must remain false; no authorized official execution integration exists. |

### Frontend-public values (safe to expose in browser by design)

| Name | Purpose | Guidance |
|---|---|---|
| `NEXT_PUBLIC_API_BASE_URL` | Optional API origin | Leave unset for same-origin `/api/*` Vercel rewrite. Never put credentials in value. |
| `NEXT_PUBLIC_WS_URL` | Optional WebSocket origin | Leave unset until persistent authenticated socket deployment exists; in-process backend WebSocket is not production-ready. |
| Supabase publishable/anon key | Public API client identity (if used) | Not a secret, but only safe with verified RLS and restrictive policies; no service-role key here. |

## Current production configuration findings

- Vercel `list_env_vars` returned no environment variables for the BOT project. Team-level variables were not relied upon as a substitute; inventory is not a secret-value inspection.
- The backend falls back to SQLite when `DATABASE_URL` is unset, and rejects this when `VERCEL=1`. Engine initialization is import-time. This predicts backend API startup failure but was not confirmed with function invocation logs and does not establish the root frontend document's HTTP 500 cause.
- Do not fix by simply copying a production connection string: ORM tables and fields are incompatible with hosted BOT's normalized UUID schema.
- Supabase Auth readback has `site_url=https://bot-phi-blond.vercel.app` and redirect allowlist includes production plus `http://localhost:3000/**`; production auth journey is untested. SMTP host is null.
- Local `supabase/config.toml` continues to describe localhost redirect values; reconcile with production-only deployment process without deleting local developer support.
- Supabase Realtime reports `db_connected=false`, `replication_connected=false`.

## Safe rollout and rotation procedure

1. Verify project refs and environment targets in the provider UI/connector before any mutation.
2. Configure secrets directly through approved provider secret manager; do not read/decrypt values for documentation. Limit each variable to required environment/service.
3. Use separate preview and production credentials; preview should target isolated database/project.
4. Run deployment config validation that checks required variable names exist without printing values.
5. Rotate by adding new credential, deploy/test, switch consumers, revoke old credential, then verify no secret in logs or Git history.
6. For DB secrets, use least-privilege, TLS, pooling compatible with deployment, backups, and reviewed schema mapping.
7. Record variable names, owner, purpose, scope and rotation date only; no values, partial values or hashes.
