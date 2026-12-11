# Supabase Security Policies

## Intended table access
| Table | Anonymous | Authenticated | Trusted service |
|---|---|---|---|
| `profiles` | none | select/update own `id = auth.uid()`; role trigger prevents self-elevation | Auth trigger creates/updates profile; service role can administer |
| `rounds` | none | read historical/monitored records | worker/service may insert/update; clients cannot write |
| `fairness_records` | none | none (revealed seeds remain server-side) | verifier/worker writes |
| `server_seed_commitments` | none | read commitments | trusted source writes |
| `monitoring_events` | none | none | worker writes/updates |
| `strategies` | none | all operations constrained to own `user_id` | trusted support operations |
| `simulation_sessions` | none | select own rows only; no direct writes | trusted worker/API operations |
| `simulation_bets` | none | select only where parent session belongs to `auth.uid()`; no direct writes | trusted API writes |
| `risk_settings` | none | all operations constrained to own `user_id` | trusted enforcement may read |
| `audit_logs` | none | read own rows only; no client writes | API/worker writes |

## Design details
- `20261211000300_constraints_indexes_rls.sql` enables RLS before policies are created. Policies use `auth.uid()` and parent ownership checks. There are no unrestricted public policies on sensitive/user-owned tables.
- Public browser clients cannot write authoritative rounds, fairness results, commitments, worker events or audit rows. The service-role key bypasses RLS and is only allowed in server/worker/Edge Function runtime.
- `profiles` trigger provisions profiles from `auth.users`; a trigger rejects role changes unless the operation uses the trusted `service_role` context. Do not add a client insert policy to profiles.
- Server seed data is sensitive until published/revealed by the authorized source. Current table selects are authenticated-only; do not place unpublished secrets in `rounds.payload` or publish them via Realtime.
- `simulation_bets` ownership is derived from the parent session; never accept `user_id` from the browser as proof of ownership.
- Realtime publication includes rounds and simulation sessions only. Fairness records contain seed material and are deliberately excluded from client-readable Realtime; the authenticated verification function returns its result directly. Postgres RLS must remain enabled because Realtime authorization follows subscriber identity. Realtime inclusion is not itself authorization.

## Verification matrix (must be run against active project before declaring verified)
1. Anonymous SELECT/INSERT/UPDATE on all tables: denied (public API must not expose rows).
2. Authenticated user A can read/update only A's profile (except role), CRUD only A's strategies and risk settings, and read only A's simulations and bets.
3. Authenticated user A cannot SELECT or modify user B rows or bets for B's session, and cannot forge simulation results through direct table writes.
4. Authenticated user cannot SELECT/INSERT/UPDATE/DELETE fairness records, or INSERT/UPDATE/DELETE rounds, commitments, monitoring events, simulation results, or audit logs.
5. Authenticated user cannot change own profile `role` to `admin`.
6. Service-role worker can ingest rounds and monitoring events; repeated external round/event IDs do not create duplicate records.
7. Realtime receives only RLS-visible row changes and unsubscribes cleanly.

These test cases are not marked as passed because the existing project is inactive and the connector could not inspect or execute migrations. Run them in local Supabase and then hosted staging before production acceptance. The legacy FastAPI ORM currently targets a different schema; do not route its direct database operations into this schema until that API migration is complete.
