"""Evidence-bound settlement check for protected production egress.

No case stage can establish payment truth. No key-release authority.
"""
from __future__ import annotations

from .fulfilment_contract import (
    _canonical_scope,
    _canonical_quote,
    _canonical_settlement,
)


def payment_evidence_valid_for_egress(case: dict) -> bool:
    if not isinstance(case, dict):
        return False

    commercial = case.get("commercial") or {}
    if not isinstance(commercial, dict):
        return False

    if str(commercial.get("payment_state") or "").lower() not in {
        "verified", "payment_verified", "paid_verified",
    }:
        return False

    if not commercial.get("payment_evidence_ref"):
        return False

    try:
        scope = _canonical_scope(case)
        quote = _canonical_quote(case, scope)
        _canonical_settlement(case, quote)
    except (ValueError, TypeError, KeyError, AttributeError):
        return False

    return True
