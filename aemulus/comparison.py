"""Source-bound competitive comparison, without authority promotion."""

from __future__ import annotations
from typing import Any

from .native_bridge import canonical_digest, research_request


def compare_rival_claim(
    atlas: dict[str, Any],
    *,
    finding_id: str,
    rival: str,
    capability_id: str,
    rival_claim: str,
    research_question: str,
    counterhypothesis: str,
) -> dict[str, Any]:
    if atlas.get("schema") != "dio.aemulus.atlas_snapshot.v1":
        raise ValueError("INVALID_ATLAS_SNAPSHOT")

    if not all(isinstance(x, str) and x.strip() for x in (
        finding_id, rival, capability_id, rival_claim,
        research_question, counterhypothesis
    )):
        raise ValueError("INCOMPLETE_COMPARISON")

    matches = [
        row for row in atlas.get("signatures", [])
        if row.get("capability_id") == capability_id
    ]

    research = research_request(
        finding_id=finding_id,
        rival=rival,
        capability=capability_id,
        question=research_question,
        counterhypothesis=counterhypothesis,
        source_inventory_digest=canonical_digest({
            "atlas_source": atlas.get("source"),
            "atlas_source_sha256": atlas.get("source_sha256"),
            "matching_signatures": matches,
        }),
    )

    return {
        "schema": "dio.aemulus.comparison.v1",
        "finding_id": finding_id,
        "rival": rival,
        "rival_claim": rival_claim,
        "capability_id": capability_id,
        "atlas_matches": matches,
        "atlas_match_count": len(matches),
        "internal_registry_state": (
            "SIGNATURE_DECLARED" if matches
            else "NOT_FOUND_IN_THIS_PROJECTION"
        ),
        "rival_evidence_state": "NOT_YET_RESEARCHED",
        "comparative_verdict": "UNDETERMINED",
        "equivalence_verified": False,
        "competitive_advantage_verified": False,
        "research_request": research,
        "external_effects": False,
        "authority_created": False,
        "external_release": "REFUSE",
    }
