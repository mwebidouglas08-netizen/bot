from __future__ import annotations

from .types import AccountCreditEvidence, CreditVerification, ObservationSource


def verify_account_credit(evidence: AccountCreditEvidence) -> CreditVerification:
    """Confirm only a visible Free Bet account-ledger entry.

    A chat announcement, claim button, toast, simulated fixture, or cash balance is
    not an account-credit confirmation. This function reads no account itself.
    """
    status = "unconfirmed"
    confirmed = False
    reason = "account-side Free Bet ledger evidence is incomplete"
    if evidence.source != ObservationSource.LIVE_UI:
        reason = "evidence did not come from a live, owner-authorized account UI"
    elif evidence.value_type.strip().lower() not in {"free_bet", "free bet", "free_bets"}:
        reason = "value is not explicitly identified as promotional Free Bet credit"
    elif not evidence.entry_id or evidence.amount is None or evidence.amount <= 0 or not evidence.currency:
        reason = "a visible account entry ID, positive amount, and currency/value unit are required"
    elif evidence.state.strip().lower() not in {"active", "available", "expired"}:
        reason = "account entry status is not an explicit active/available/expired state"
    else:
        confirmed = True
        status = "credit_confirmed_expired" if evidence.state.strip().lower() == "expired" else "credit_confirmed_available"
        reason = "visible account-side Free Bet entry with amount and state was supplied"
    return CreditVerification(
        status=status,
        confirmed=confirmed,
        entry_id=evidence.entry_id,
        value_type=evidence.value_type,
        amount=evidence.amount,
        currency=evidence.currency,
        observed_at=evidence.observed_at,
        expires_at=evidence.expires_at,
        reason=reason,
    )
