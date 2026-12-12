from pathlib import Path

MIGRATION = Path(__file__).resolve().parents[2] / "supabase" / "migrations" / "20261211131500_odibet_readonly_monitoring.sql"


def test_odibet_tables_are_owner_scoped_and_rls_protected():
    sql = MIGRATION.read_text().lower()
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
        assert f"owner_id = (select auth.uid())" in sql


def test_migration_has_idempotency_provenance_and_no_claim_schema():
    sql = MIGRATION.read_text().lower()
    assert "unique (owner_id, event_id)" in sql
    assert "unique (owner_id, event_id, channel)" in sql
    assert "source_kind in ('live_ui','historical_import','simulated','static_bundle','fixture')" in sql
    assert "claim_attempt" not in sql
    assert "cookie text" not in sql
    assert "password text" not in sql
