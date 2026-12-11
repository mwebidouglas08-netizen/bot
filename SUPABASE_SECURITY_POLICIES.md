# Supabase Security Policies

## Intended table access
| Table | Anonymous | Authenticated | Trusted service |
|---|---|---|---|
| `profiles` | none | select own row; update only own `username`; role trigger and column grants block self-elevation | Auth trigger creates/updates profile; service role can administer |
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
- `20261211065027_constraints_indexes_rls.sql` enables RLS before policies are created. Policies use `auth.uid()` and parent ownership checks. There are no unrestricted public policies on sensitive/user-owned tables.
- Public browser clients cannot write authoritative rounds, fairness results, commitments, worker events or audit rows. The service-role key bypasses RLS and is only allowed in server/worker/Edge Function runtime.
- `profiles` trigger provisions profiles from `auth.users`; a trigger rejects role changes unless the operation uses the trusted `service_role` context. Do not add a client insert policy to profiles.
- Server seed data is sensitive until published/revealed by the authorized source. Current table selects are authenticated-only; do not place unpublished secrets in `rounds.payload` or publish them via Realtime.
- `simulation_bets` ownership is derived from the parent session; never accept `user_id` from the browser as proof of ownership.
- Realtime publication includes rounds and simulation sessions only. Fairness records contain seed material and are deliberately excluded from client-readable Realtime; the authenticated verification function returns its result directly. Postgres RLS must remain enabled because Realtime authorization follows subscriber identity. Realtime inclusion is not itself authorization.

## Verification results and remaining tests
- **Passed catalog/privilege checks on BOT:** all ten tables have RLS enabled; anon has no table privileges; anon round SELECT/INSERT/TRUNCATE are denied; authenticated round INSERT and fairness SELECT are denied; TRUNCATE/REFERENCES are denied; authenticated can update profile username but not role. Migration catalog and publication membership were also inspected.
- **Not yet tested:** two real authenticated users (A/B) verifying row isolation; attempted protected mutations through the Supabase REST API; service-role event ingestion/idempotency through HTTP; Realtime event delivery/reconnect. The connected tool does not provide Edge Function invocation or a real user-session test harness.
- Do not treat catalog checks as complete RLS behavioral integration testing. The legacy FastAPI ORM currently targets a different schema; do not route its direct database operations into this schema until that API migration is complete.
