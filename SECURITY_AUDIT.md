# Security Audit

## Current protections and implementation changes
- Browser client and SSR client use only `NEXT_PUBLIC_SUPABASE_URL` and publishable/anon key. `.env.example` separates public variables from service/database/signing secrets; `.gitignore` excludes `.env` and local artifacts.
- Backend service key is loaded only from server process environment. `SupabaseService` refuses to initialize without URL and service key; it does not log or return credentials. Supabase user tokens can be remotely validated through Auth's `/auth/v1/user` endpoint rather than trusting client-provided user IDs or decoded claims alone.
- SQL enables RLS for all ten application tables. Private rows are owner-scoped; authoritative records have no client write policies. Profiles role changes are blocked for non-service callers. Full policy map and required tests: `SUPABASE_SECURITY_POLICIES.md`.
- Edge fairness handler requires JWT, calls Supabase Auth to validate the user, validates bounded input, performs only the SHA-256 commitment check, records `INSUFFICIENT_DATA` for a matching commitment absent algorithm proof, and stores results with trusted server credential. It does not place bets or expose the server credential.
- Real-money execution remains disabled; no undocumented SmartFox/operator transaction interface is implemented.

## Findings requiring remediation before production
- **High: legacy frontend token storage.** Existing dashboard uses a legacy API JWT in `localStorage`; this does not satisfy the requested secure-cookie-only Supabase session architecture. The new Supabase Auth SSR flow exists but the old dashboard/API flow has not yet been cut over.
- **High: legacy backend auth/data.** Existing routes mostly use username/password admin JWT and global ORM records rather than verified Supabase user ownership. Do not expose production endpoints as multi-user until API route ownership and auth cutover are complete.
- **High: hosted database inaccessible.** Existing project was inactive; hosted RLS, database schema, migration application, Realtime, and credentials were not verified. No hosted writes were made.
- **High: deployed worker/source absent.** No authorized real data source; production live monitoring cannot be enabled. Use historical import/simulation only.
- **Medium: rate limiting.** Existing app has an in-process rate limiter; it is not distributed across replicas and is not a substitute for edge/API gateway rate controls.
- **Medium: WebSocket authorization.** Existing FastAPI WebSocket accepts anonymous clients for read-only status. Do not publish user-specific data on it; implement authenticated handshake/rate limits before private updates.
- **Medium: sensitive fairness inputs.** Revealed server seed values can be sensitive before publication. Avoid ingesting unrevealed seeds or including them in broadly readable payloads; retention/access policy is pending authoritative source workflow.
- **Medium: dependency/security scanning.** `npm audit --audit-level=high` and `pip-audit -r backend/requirements.txt` were run after dependency updates and reported no known vulnerabilities. SAST and runtime scanning have not run. CI now includes both dependency audits.
- **Medium: dev deployment config.** Compose retains development-only static Postgres credentials; not appropriate for public deployment.

## No-go checklist
Production go-live requires an active project, reviewed migration diff, backup/recovery plan, SQL integration/RLS test pass, confirmed secure-cookie auth cutover, route-level authorization, deployed service health checks, authorized worker source, and Vercel/backend deployment verification. Real-money execution requires separate written operator authorization and independent settlement/idempotency validation; a configuration flag alone is insufficient.
