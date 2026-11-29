"""Capital Sensorium V1: evidence-bound, no-outreach capital prospect ingestion.

This module intentionally does NOT infer investor interest, verify application routes,
execute outreach, or promote source text to operator-approved facts.
"""
from __future__ import annotations

import hashlib
import ipaddress
import json
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable
from urllib.parse import urlparse

from .census import CapitalCensus
from .models import validate_opportunity_type


def _sha(s: str) -> str:
    return hashlib.sha256(s.encode("utf-8")).hexdigest()


def _date(v: str) -> datetime:
    obj = datetime.fromisoformat(v.replace("Z", "+00:00"))
    if obj.tzinfo is None:
        raise ValueError("source published_at must specify a timezone")
    return obj.astimezone(timezone.utc)


def _source_url(raw: str) -> str:
    u = urlparse(raw)
    if u.scheme != "https" or not u.hostname or u.username or u.password:
        raise ValueError("source_url must be public HTTPS URL with no credentials")
    if u.hostname.lower() in {"localhost", "127.0.0.1", "::1"} or u.hostname.endswith((".local", ".internal")):
        raise ValueError("private source URLs are forbidden")
    try:
        if not ipaddress.ip_address(u.hostname).is_global:
            raise ValueError("private source IPs are forbidden")
    except ValueError as exc:
        if "forbidden" in str(exc):
            raise
    return raw


def _id(prefix: str, *parts: str) -> str:
    return prefix + "-" + _sha("\n".join(x.casefold().strip() for x in parts))[:20].upper()


def _confidence_from_age(age_days: float) -> tuple[str, float]:
    if age_days < -1:
        raise ValueError("future publication date")
    if age_days > 180:
        return "STALE", 1.0
    if age_days > 60:
        return "AGING", 25.0
    return "RECENT_SOURCE", 60.0


def ingest_records(
    census: CapitalCensus, records: list[dict[str, Any]], *,
    now: datetime | None = None, dry_run: bool = False,
    source_verifier: Callable[[str], dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Upsert source-labelled research hypotheses. No live source fetch by default.

    source_verifier may provide an observed HTTP response/hash as additional evidence;
    a successful fetch NEVER changes route_state to verified.
    """
    now = now or datetime.now(timezone.utc)
    if now.tzinfo is None:
        raise ValueError("now must have a timezone")
    if len(records) > 200:
        raise ValueError("batch limit: 200 records")
    prepared = []
    for i, rec in enumerate(records):
        if not isinstance(rec, dict):
            raise ValueError(f"record {i} must be object")
        name = str(rec.get("organisation") or "").strip()
        title = str(rec.get("title") or "").strip()
        if not name or not title or len(name) > 250 or len(title) > 300:
            raise ValueError(f"record {i}: organisation and title required")
        kind = validate_opportunity_type(rec.get("opportunity_type") or "")
        url = _source_url(str(rec.get("source_url") or ""))
        published_at = _date(str(rec.get("source_published_at") or ""))
        age_days = (now - published_at).total_seconds() / 86400
        freshness, freshness_score = _confidence_from_age(age_days)
        # Do not reuse an operator-provided score or route verification from a discovery import.
        oid = _id("CAP", name, kind, title)
        orgid = _id("ORG", name)
        description = str(rec.get("source_excerpt") or "").strip()
        if not description or len(description) > 1800:
            raise ValueError(f"record {i}: bounded source_excerpt required")
        domains = rec.get("domains") or []
        if not isinstance(domains, list) or len(domains) > 12 or not all(isinstance(v, str) and len(v) <= 100 for v in domains):
            raise ValueError(f"record {i}: invalid domains")
        verified = source_verifier(url) if source_verifier else None
        prepared.append({
            "organisation_id": orgid, "opportunity_id": oid, "organisation": name,
            "opportunity_type": kind, "title": title, "url": url,
            "source_published_at": published_at.isoformat(),
            "collected_at": now.astimezone(timezone.utc).isoformat(),
            "freshness_state": freshness, "evidence_freshness": freshness_score,
            "source_excerpt": description, "domains": domains,
            "source_verification": verified,
            "research_only": True,
        })
    # Validate full batch before first write.
    if not dry_run:
        census.initialize()
        for row in prepared:
            census.upsert_organisation({
                "organisation_id": row["organisation_id"],
                "canonical_name": row["organisation"],
                "observed_at": row["collected_at"],
                "source_url": row["url"],
            })
            census.upsert_opportunity({
                "opportunity_id": row["opportunity_id"],
                "organisation_id": row["organisation_id"],
                "organisation_name": row["organisation"],
                "opportunity_type": row["opportunity_type"],
                "title": row["title"],
                "description": row["source_excerpt"],
                "domains": row["domains"],
                "source_url": row["url"],
                "source_published_at": row["source_published_at"],
                "observed_at": row["collected_at"],
                "evidence_freshness": row["evidence_freshness"],
                "route_state": "NEEDS_REVIEW", "status": "UNKNOWN",
                "eligibility_state": "UNVERIFIED", "funding_intent": "UNPROVED",
                "willingness_to_fund": "UNPROVED",
                "truth_class": "PUBLIC_SOURCE_OBSERVATION",
                "research_only": True,
            })
            census.record_assertion({
                "subject_entity_id": row["opportunity_id"],
                "predicate": "published_public_mandate_excerpt",
                "value": row["source_excerpt"],
                "assertion_class": "PUBLIC_SOURCE_OBSERVATION",
                "source_id": _id("SRC", row["url"]),
                "source_reference": row["url"],
                "observed_at": row["source_published_at"],
                "retrieved_at": row["collected_at"],
                "freshness_state": row["freshness_state"],
                "confidence": None,
                "source_verification": row["source_verification"],
            })
    return {
        "schema": "dio.capital.sensorium_ingestion_receipt.v1",
        "dry_run": dry_run, "records": prepared,
        "counts": census.snapshot_counts() if not dry_run else None,
        "send_authority": False, "submission_authority": False,
        "financial_commitment_authority": False, "external_effects": False,
        "source_text_independently_verified": False,
        "warning": "Source excerpt and date are supplied by operator. Confirm against primary source before outreach. Fetch metadata alone does not verify claims.",
    }
