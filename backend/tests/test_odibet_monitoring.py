from datetime import datetime, timezone
from decimal import Decimal
import pytest

from app.services.odibet_monitoring.credit_verification import verify_account_credit
from app.services.odibet_monitoring.detector import detect_promotion
from app.services.odibet_monitoring.notifications import (
    InMemoryNotificationOutbox,
    NotificationService,
)
from app.services.odibet_monitoring.supabase_store import SupabaseOdiBetStore
from app.services.supabase_client import SupabaseService
from app.services.odibet_monitoring.types import (
    AccountCreditEvidence,
    Confidence,
    ObservationSource,
    PromotionStatus,
    PromotionType,
    VisibleEvidence,
)

NOW = datetime(2026, 12, 11, 12, 0, tzinfo=timezone.utc)
OWNER = "aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa"


def evidence(**overrides):
    values = {
        "source": ObservationSource.LIVE_UI,
        "observed_at": NOW,
        "visible_text": "Aviator Rain has been dropped - @chat_user",
        "message_type": "RAIN",
        "visible_message_id": "message-42",
        "visible_promotion_id": "promo-7",
        "visible_timestamp": NOW,
    }
    values.update(overrides)
    return VisibleEvidence(**values)


def test_structured_rain_candidate_has_stable_id_and_redacted_text():
    event = detect_promotion(evidence())
    assert event is not None
    assert event.promotion_type is PromotionType.RAIN
    assert event.confidence is Confidence.HIGH
    assert event.status is PromotionStatus.ANNOUNCED
    assert event.is_live_observation
    assert event.event_id == detect_promotion(evidence(observed_at=NOW.replace(minute=5))).event_id
    assert "@chat_user" not in event.display_text


def test_ticket_rain_is_rain_and_disabled_claim_is_unknown():
    event = detect_promotion(evidence(
        message_type="TICKET_RAIN",
        visible_text="Ticket Rain #ticket-9",
        visible_status="ClaimDisabled",
        claim_control_visible=True,
        claim_control_disabled=True,
    ))
    assert event is not None
    assert event.promotion_type is PromotionType.RAIN
    assert event.status is PromotionStatus.UNKNOWN


def test_free_bet_claim_control_is_observed_not_clicked():
    event = detect_promotion(evidence(
        message_type="FREE_BET",
        visible_text="You've got a Free Bet!",
        visible_promotion_id="free-11",
        visible_message_id="msg-free-11",
        visible_status=None,
        claim_control_visible=True,
        claim_control_disabled=False,
    ))
    assert event is not None
    assert event.promotion_type is PromotionType.FREE_BET
    assert event.status is PromotionStatus.AVAILABLE
    assert event.may_notify


def test_ordinary_chat_and_ambiguous_text_are_not_promotions():
    assert detect_promotion(evidence(message_type="TEXT", visible_text="I like rain on weekends")) is None
    assert detect_promotion(evidence(message_type="TEXT", visible_text="Free bets are fun")) is None
    assert detect_promotion(evidence(message_type="TEXT", visible_text="Rain and Free Bet")) is None
    assert detect_promotion(evidence(message_type="TEXT", visible_text="Good morning")) is None


def test_expired_and_claimed_states_require_explicit_visible_evidence():
    expired = detect_promotion(evidence(visible_status="Expired"))
    claimed = detect_promotion(evidence(visible_status="Claimed"))
    assert expired.status is PromotionStatus.EXPIRED
    assert claimed.status is PromotionStatus.CLAIMED
    assert not expired.may_notify
    assert not claimed.may_notify


def test_non_live_sources_never_notify_as_live():
    for source in (ObservationSource.STATIC_BUNDLE, ObservationSource.FIXTURE, ObservationSource.SIMULATED):
        event = detect_promotion(evidence(source=source))
        assert event is not None
        assert not event.is_live_observation
        assert not event.may_notify


def test_fingerprint_fallback_is_deterministic_and_marked_low_confidence():
    sample = evidence(
        message_type=None,
        visible_message_id=None,
        visible_promotion_id=None,
        visible_timestamp=None,
        visible_text="Rain dropped",
    )
    first = detect_promotion(sample)
    second = detect_promotion(sample)
    assert first is not None and second is not None
    assert first.event_id == second.event_id
    assert first.identity_quality == "fingerprint_only"
    assert first.confidence is Confidence.LOW
    assert not first.may_notify


def test_notification_outbox_deduplicates_and_filters_candidates():
    event = detect_promotion(evidence(message_type="FREE_BET", visible_text="Free Bet!"))
    outbox = InMemoryNotificationOutbox()
    service = NotificationService(outbox)
    assert service.queue_promotion(OWNER, event) is True
    assert service.queue_promotion(OWNER, event) is False
    static_event = detect_promotion(evidence(source=ObservationSource.STATIC_BUNDLE))
    assert service.queue_promotion(OWNER, static_event) is False


def test_account_credit_requires_live_free_bet_ledger_evidence():
    fixture = AccountCreditEvidence(
        source=ObservationSource.FIXTURE, entry_id="entry-1", value_type="free_bet",
        amount=Decimal("5"), currency="KES", state="active", observed_at=NOW,
    )
    assert not verify_account_credit(fixture).confirmed

    cash = AccountCreditEvidence(
        source=ObservationSource.LIVE_UI, entry_id="entry-2", value_type="cash",
        amount=Decimal("5"), currency="KES", state="active", observed_at=NOW,
    )
    assert not verify_account_credit(cash).confirmed

    missing_unit = AccountCreditEvidence(
        source=ObservationSource.LIVE_UI, entry_id="entry-2b", value_type="free_bet",
        amount=Decimal("5"), currency=None, state="active", observed_at=NOW,
    )
    assert not verify_account_credit(missing_unit).confirmed

    free_bet = AccountCreditEvidence(
        source=ObservationSource.LIVE_UI, entry_id="entry-3", value_type="free_bet",
        amount=Decimal("5"), currency="KES", state="expired", observed_at=NOW,
    )
    verified = verify_account_credit(free_bet)
    assert verified.confirmed
    assert verified.status == "credit_confirmed_expired"


def test_supabase_store_only_accepts_live_events_and_hashes_credit_entry_ids():
    class FakeClient:
        def __init__(self):
            self.inserted = []
            self.upserts = []
            self.promotions = {}

        def select(self, table, filters, *, columns="*"):
            if table != "odibet_promotion_events":
                return []
            event_id = filters["event_id"].removeprefix("eq.")
            row = self.promotions.get(event_id)
            return [{"promotion_status": row["promotion_status"]}] if row else []

        def insert(self, table, row, *, on_conflict=None):
            self.inserted.append((table, row, on_conflict))
            if table == "odibet_promotion_events":
                if row["event_id"] in self.promotions:
                    return None
                self.promotions[row["event_id"]] = dict(row)
                return row
            return None if any(x[0] == table for x in self.inserted[:-1]) else row

        def upsert(self, table, row, *, on_conflict):
            self.upserts.append((table, row, on_conflict))
            if table == "odibet_promotion_events":
                self.promotions[row["event_id"]] = dict(row)
            return row

    client = FakeClient()
    store = SupabaseOdiBetStore(client)
    live = detect_promotion(evidence())
    assert store.record_live_promotion(OWNER, live) is True
    assert store.record_live_promotion(OWNER, live) is False
    transitioned = detect_promotion(evidence(visible_status="Expired"))
    assert transitioned.event_id == live.event_id
    assert store.record_live_promotion(OWNER, transitioned) is False
    assert client.promotions[live.event_id]["promotion_status"] == "expired"
    state_rows = [row for table, row, _ in client.inserted if table == "odibet_promotion_state_changes"]
    assert state_rows[0]["previous_status"] is None
    assert state_rows[0]["new_status"] == "announced"
    assert state_rows[1]["previous_status"] == "announced"
    assert state_rows[1]["new_status"] == "expired"
    assert store.enqueue_dashboard_notification(OWNER, live) is True
    assert store.enqueue_dashboard_notification(OWNER, live) is False
    notification_row = next(row for table, row, _ in client.inserted if table == "odibet_notifications")
    assert notification_row["delivery_status"] == "queued"
    assert f"Event ID: {live.event_id}" in notification_row["body"]
    assert "not a claim" in notification_row["body"]
    with pytest.raises(ValueError):
        store.record_live_promotion(OWNER, detect_promotion(evidence(source=ObservationSource.FIXTURE)))

    status = store.update_worker_status(OWNER, {"worker_state": "reauth_required", "auth_state": "expired"})
    assert status["worker_state"] == "reauth_required"
    with pytest.raises(ValueError):
        store.update_worker_status(OWNER, {"worker_state": "observing", "cookie": "must-not-store"})
    with pytest.raises(ValueError):
        store.update_worker_status(OWNER, {"worker_state": "observing", "worker_id": "secret-session-token"})

    account_evidence = AccountCreditEvidence(
        source=ObservationSource.LIVE_UI, entry_id="account-row-123", value_type="free_bet",
        amount=Decimal("10"), currency="KES", state="available", observed_at=NOW,
    )
    verification = verify_account_credit(account_evidence)
    assert store.record_credit_verification(OWNER, live.event_id, account_evidence, verification)
    row = client.inserted[-1][1]
    assert row["account_entry_id_hash"] != account_evidence.entry_id
    assert "cookie" not in row and "token" not in row


def test_trusted_supabase_upsert_validates_conflict_columns(monkeypatch):
    import app.services.supabase_client as client_module

    class Response:
        def raise_for_status(self):
            pass

        def json(self):
            return [{"owner_id": OWNER}]

    calls = []
    def fake_post(url, **kwargs):
        calls.append((url, kwargs))
        return Response()

    monkeypatch.setattr(client_module.httpx, "post", fake_post)
    client = SupabaseService(url="https://example.invalid", service_key="test-only")
    assert client.upsert("odibet_worker_status", {"owner_id": OWNER}, on_conflict="owner_id") == {"owner_id": OWNER}
    assert calls[0][0].endswith("/rest/v1/odibet_worker_status?on_conflict=owner_id")
    assert calls[0][1]["headers"]["Prefer"] == "resolution=merge-duplicates,return=representation"
    with pytest.raises(ValueError):
        client.upsert("odibet_worker_status", {}, on_conflict="owner_id,select(*)")
