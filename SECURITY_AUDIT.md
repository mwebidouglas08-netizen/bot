# Security Audit

## Confirmed in BOT project
- The connected project is `BOT` (`lxczixbtysnqklocrqjk`) and was active when inspected. No public app tables existed before migration; no existing application data was overwritten.
- RLS enabled on all 10 application tables; 9 explicit policies present. Fairness records with seed material, monitoring events and audit writes are server-only.
- Supabase default grants initially included broad anon/authenticated privileges. Migration `client_grants` revoked these privileges and explicitly re-granted the minimum required. Catalog checks confirm anon has no application table privileges, authenticated cannot `TRUNCATE`/`REFERENCES`, cannot write trusted rounds, cannot read fairness records, and cannot change profile role.
- `service_role` remains trusted-only in Edge/backend/worker runtimes. The repository has no real production service key; `.env.example` uses placeholders and `.gitignore` excludes `.env`.
- Authenticated fairness Edge Function validates caller via Supabase Auth, limits request body/field sizes and only verifies SHA-256 seed commitment; outcome remains `INSUFFICIENT_DATA` absent authoritative algorithm proof.
- Real-money execution remains disabled.

## Remaining production risks
- **High: application data/auth cutover incomplete.** Existing dashboard and many FastAPI routes still rely on legacy auth/localStorage and legacy SQLAlchemy persistence. Do not expose as multi-user production until authenticated Supabase sessions and all owner-scoped API queries are fully wired.
- **High: deployment unavailable.** Vercel connector is disconnected. No production domain exists to configure Auth URLs, CORS, or deployment secrets.
- **High: Realtime health unresolved.** Project reports active service but `db_connected=false` and `replication_connected=false`; publication membership alone does not prove functional Realtime.
- **High: no authorized data source/worker.** No durable worker or source credentials are configured. Live monitoring cannot be enabled.
- **High: no live Edge HTTP tests or two-user RLS integration tests.** Static policy/grant catalog checks passed; function invocation and user isolation over authenticated REST were not exercised.
- **Medium: Auth URLs.** Supabase Auth still has localhost site URL and empty redirect allowlist; set production/preview URLs only after actual Vercel domains are known. Email confirmation is on and has not been tested.
- **Medium: Edge function rate limiting.** Input is bounded and Auth platform verifies JWT, but application-level per-user/IP rate limiting for function calls is not deployed.
- **Medium: seed handling.** Fairness records are server-only; ensure source only submits revealed/published seeds. Do not expose seeds in round payloads or logs.
- **Medium: legacy WebSocket.** Existing FastAPI `/ws/live` accepts unauthenticated read-only status; do not publish private user data to it.
- **Medium: backup/restore and runtime scans.** No recovery drill, SAST, or runtime scan was run. Dependency audits found no known package vulnerabilities.

## Go-live gate
Before claiming production-ready, complete backend/user-scoped Supabase cutover; connect Vercel and configure URLs/secrets; test Auth; resolve Realtime replication; perform two-user RLS tests; deploy/monitor an authorized persistent worker; confirm backup and restoration; run function endpoint tests and operational health checks. Bet execution needs separate written operator authorization and independently validated idempotent settlement/reconciliation; no setting flag is sufficient.
