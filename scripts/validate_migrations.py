from pathlib import Path
import re
from pglast import parse_sql

root = Path(__file__).resolve().parents[1] / "supabase" / "migrations"
files = sorted(root.glob("*.sql"))
if not files:
    raise SystemExit("No SQL migrations found")
seen = set()
for path in files:
    if not re.match(r"^\d{14}_[a-z0-9_]+\.sql$", path.name):
        raise SystemExit(f"Invalid timestamped migration filename: {path.name}")
    prefix = path.name[:14]
    if prefix in seen:
        raise SystemExit(f"Duplicate migration timestamp: {prefix}")
    seen.add(prefix)
    original_sql = path.read_text()
    parse_sql(original_sql)  # PostgreSQL grammar syntax check; not a substitute for applying migrations.
    sql = original_sql.lower()
    if re.search(r"\bdrop\s+table\b", sql):
        raise SystemExit(f"Destructive DROP TABLE is not allowed in integration migrations: {path.name}")
policy_file = next(path for path in files if "constraints_indexes_rls" in path.name)
policy = policy_file.read_text().lower()
for table in ("profiles", "rounds", "fairness_records", "server_seed_commitments", "monitoring_events", "strategies", "simulation_sessions", "simulation_bets", "risk_settings", "audit_logs"):
    if f"alter table public.{table} enable row level security" not in policy:
        raise SystemExit(f"RLS not enabled for {table}")
print(f"Validated {len(files)} additive migration files and RLS table coverage (static checks only).")
