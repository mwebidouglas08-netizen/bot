from pathlib import Path

MIGRATION_DIR = Path(__file__).resolve().parents[2] / "supabase" / "migrations"
BASE_MIGRATION = next(MIGRATION_DIR.glob("*_odibet_readonly_monitoring.sql"))
RUNTIME_MIGRATION = next(MIGRATION_DIR.glob("*_odibet_worker_runtime.sql"))


def test_odibet_tables_are_owner_scoped_and_rls_protected():
    sql = BASE_MIGRATION.read_text().lower()
    expected = (
        "odibet_promotion_events",
        "odibet_notifications",
        "odibet_credit_verifications",
        "odibet_worker_status",
    )
    for table in expected:
        assert f"create table if not exists public.{table}" in sql
        assert f"alter table public.{table} enable row level security" in sql
        assert f"create policy {table}_owner_read" in sql
        assert "owner_id = (select auth.uid())" in sql


def test_base_migration_has_idempotency_provenance_and_no_claim_schema():
    sql = BASE_MIGRATION.read_text().lower()
    assert "unique (owner_id, event_id)" in sql
    assert "unique (owner_id, event_id, channel)" in sql
    assert "source_kind in ('live_ui','historical_import','simulated','static_bundle','fixture')" in sql
    assert "claim_attempt" not in sql
    assert "cookie text" not in sql
    assert "password text" not in sql


def test_runtime_migration_has_owner_rls_locked_outbox_and_server_only_rpcs():
    sql = RUNTIME_MIGRATION.read_text().lower()
    for table in (
        "odibet_monitor_configurations",
        "odibet_promotion_state_changes",
        "odibet_monitoring_errors",
        "odibet_audit_events",
        "odibet_worker_leases",
    ):
        assert f"alter table public.{table} enable row level security" in sql
    assert "for update skip locked" in sql
    assert "set search_path = public, pg_temp" in sql
    assert "grant execute on function public.try_acquire_odibet_worker_lease" in sql
    assert "from public, anon, authenticated" in sql
    assert "worker_process_alive boolean" in sql
    assert "browser_state text" in sql
