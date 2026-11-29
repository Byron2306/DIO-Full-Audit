"""Native Market Sensorium discovery receipt adapter."""

from __future__ import annotations

from typing import Any

from .native_bridge import canonical_digest

SOURCE_SCHEMA = "dio.market_sensorium.customer_scope.v1"
OUTPUT_SCHEMA = "dio.aemulus.sensorium_research.v1"


def adapt_sensorium_receipt(
    *,
    finding_id: str,
    receipt: dict[str, Any],
    expected_queries: list[str],
) -> dict[str, Any]:
    if not finding_id or not isinstance(finding_id, str):
        raise ValueError("INVALID_FINDING_ID")
    if receipt.get("schema") != SOURCE_SCHEMA:
        raise ValueError("INVALID_SENSORIUM_SCHEMA")
    if not expected_queries or receipt.get("queries") != expected_queries:
        raise ValueError("QUERY_BINDING_MISMATCH")
    if receipt.get("mode") != "read_only":
        raise ValueError("UNEXPECTED_SENSORIUM_MODE")
    if receipt.get("authority_created") is not False:
        raise ValueError("AUTHORITY_BOUNDARY_VIOLATION")
    if receipt.get("external_effects") is not False:
        raise ValueError("EXTERNAL_EFFECTS_BOUNDARY_VIOLATION")

    sources = receipt.get("sources")
    observations = receipt.get("observations")
    errors = receipt.get("errors")
    if not all(isinstance(x, list) for x in (sources, observations, errors)):
        raise ValueError("INVALID_RECEIPT_COLLECTIONS")

    source_hashes = set()
    for source in sources:
        if not isinstance(source, dict):
            raise ValueError("INVALID_SOURCE")
        digest = source.get("sha256")
        if not isinstance(digest, str) or len(digest) != 64:
            raise ValueError("MISSING_SOURCE_HASH")
        try:
            int(digest, 16)
        except ValueError as exc:
            raise ValueError("INVALID_SOURCE_HASH") from exc
        source_hashes.add(digest)

    normalized = []
    for item in observations:
        if not isinstance(item, dict):
            raise ValueError("INVALID_OBSERVATION")
        if item.get("source_sha256") not in source_hashes:
            raise ValueError("UNBOUND_OBSERVATION_SOURCE")
        if item.get("query") not in expected_queries:
            raise ValueError("UNBOUND_OBSERVATION_QUERY")
        if item.get("claim_status") != "unverified_index_observation":
            raise ValueError("UNEXPECTED_CLAIM_STATUS")
        if not all(isinstance(item.get(k), str) and item[k].strip()
                   for k in ("title", "url", "observed_at")):
            raise ValueError("INCOMPLETE_OBSERVATION")

        normalized.append({
            "title": item["title"],
            "url": item["url"],
            "observed_at": item["observed_at"],
            "published_at": item.get("published_at"),
            "query": item["query"],
            "source_sha256": item["source_sha256"],
            "evidence_class": "PUBLIC_INDEX_LEAD",
            "competitor_claim_verified": False,
            "capability_verified": False,
        })

    return {
        "schema": OUTPUT_SCHEMA,
        "finding_id": finding_id,
        "origin": "market_sensorium",
        "origin_schema": SOURCE_SCHEMA,
        "origin_receipt_digest": canonical_digest(receipt),
        "packet_fingerprint": receipt.get("packet_fingerprint"),
        "queries": list(expected_queries),
        "source_count": len(sources),
        "source_hashes": sorted(source_hashes),
        "observations": normalized,
        "errors": errors,
        "evidence_state": "UNVERIFIED_PUBLIC_INDEX",
        "comparative_verdict": "UNDETERMINED",
        "external_effects": False,
        "authority_created": False,
        "external_release": "REFUSE",
    }
