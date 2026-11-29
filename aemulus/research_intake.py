"""Aemulus research receipt normalization and provenance custody."""

from __future__ import annotations

from datetime import datetime
from urllib.parse import urlsplit
from typing import Any

from .native_bridge import canonical_digest

SCHEMA = "dio.aemulus.research_intake.v1"


def _valid_time(value: str) -> bool:
    try:
        datetime.fromisoformat(value.replace("Z", "+00:00"))
        return True
    except (ValueError, AttributeError):
        return False


def ingest_research(
    *,
    finding_id: str,
    research_request: dict[str, Any],
    source_receipt: dict[str, Any],
) -> dict[str, Any]:
    if research_request.get("finding_id") != finding_id:
        raise ValueError("RESEARCH_FINDING_MISMATCH")

    if research_request.get("destination") != "hivenance":
        raise ValueError("RESEARCH_ORIGIN_MISMATCH")

    if research_request.get("state") != "PREPARED_NOT_DISPATCHED":
        raise ValueError("UNEXPECTED_REQUEST_STATE")

    if source_receipt.get("finding_id") != finding_id:
        raise ValueError("RECEIPT_FINDING_MISMATCH")

    if source_receipt.get("origin") != "hivenance":
        raise ValueError("RECEIPT_ORIGIN_UNRECOGNIZED")

    receipt_ref = source_receipt.get("receipt_ref")
    if not isinstance(receipt_ref, str) or not receipt_ref.strip():
        raise ValueError("MISSING_RECEIPT_REFERENCE")

    raw_sources = source_receipt.get("sources")
    if not isinstance(raw_sources, list) or not raw_sources:
        raise ValueError("NO_RESEARCH_SOURCES")

    normalized = []
    seen = set()

    for record in raw_sources:
        if not isinstance(record, dict):
            raise ValueError("INVALID_SOURCE_RECORD")

        url = record.get("url")
        publisher = record.get("publisher")
        observed_at = record.get("observed_at")
        claim = record.get("claim")
        stance = record.get("stance")

        if not all(isinstance(x, str) and x.strip()
                   for x in (url, publisher, observed_at, claim)):
            raise ValueError("INCOMPLETE_SOURCE_PROVENANCE")

        parsed = urlsplit(url)
        if (parsed.scheme not in ("https", "http")
                or not parsed.netloc or parsed.username
                or parsed.password):
            raise ValueError("INVALID_SOURCE_URL")

        if not _valid_time(observed_at):
            raise ValueError("INVALID_OBSERVATION_TIME")

        if stance not in ("SUPPORTS", "CONTRADICTS", "NEUTRAL"):
            raise ValueError("INVALID_EVIDENCE_STANCE")

        key = (url, claim, stance)
        if key in seen:
            raise ValueError("DUPLICATE_SOURCE_CLAIM")
        seen.add(key)

        normalized.append({
            "url": url,
            "publisher": publisher,
            "observed_at": observed_at,
            "claim": claim,
            "stance": stance,
            "origin_receipt": receipt_ref,
            "independently_verified": False,
        })

    result = {
        "schema": SCHEMA,
        "finding_id": finding_id,
        "origin": "hivenance",
        "receipt_ref": receipt_ref,
        "source_count": len(normalized),
        "sources": normalized,
        "provenance_state": "RECEIPT_DECLARED_UNVERIFIED",
        "comparative_verdict": "UNDETERMINED",
        "external_effects": False,
        "authority_created": False,
        "external_release": "REFUSE",
    }
    result["digest"] = canonical_digest(result)
    return result
