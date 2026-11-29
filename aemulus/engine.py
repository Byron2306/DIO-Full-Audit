"""Deterministic, non-authorizing Aemulus M1 engine."""

from dataclasses import asdict
from .contracts import CapabilityFinding, Handoff, ORGANS

STATES = frozenset({
    "PLANNED", "SOURCE_IDENTIFIED", "ARTIFACT_BACKED",
    "TESTED", "OPERATIONAL", "COMPOSED_VERIFIED",
    "UNKNOWN"
})

def evaluate(finding: CapabilityFinding) -> dict:
    if not finding.finding_id or not finding.capability:
        raise ValueError("INVALID_FINDING")

    if finding.implementation_state not in STATES:
        raise ValueError("UNKNOWN_IMPLEMENTATION_STATE")

    if finding.authority_granted:
        raise ValueError("AEMULUS_CANNOT_GRANT_AUTHORITY")

    ids = [e.source_id for e in finding.evidence]
    if len(ids) != len(set(ids)):
        raise ValueError("DUPLICATE_EVIDENCE_ID")

    supporting = [
        e for e in finding.evidence
        if e.supports and e.verified
        and e.source_id and e.locator and e.observed_at
    ]
    contradicting = [
        e for e in finding.evidence
        if not e.supports and e.verified
    ]

    composed = len(set(finding.required_organs)) > 1

    if finding.integration_verified and not composed:
        raise ValueError("INTEGRATION_PROOF_WITHOUT_COMPOSITION")

    if finding.integration_verified and not supporting:
        raise ValueError("INTEGRATION_WITHOUT_EVIDENCE")

    if finding.implementation_state == "COMPOSED_VERIFIED":
        if not composed or not finding.integration_verified:
            raise ValueError("UNPROVEN_COMPOSITION_PROMOTION")

    if contradicting:
        verdict = "CONTESTED"
    elif not supporting:
        verdict = "UNVERIFIED"
    elif composed and not finding.integration_verified:
        verdict = "COMPOSITION_PROPOSED"
    else:
        verdict = "EVIDENCE_PRESENT"

    return {
        "finding_id": finding.finding_id,
        "subject": finding.subject,
        "capability": finding.capability,
        "implementation_state": finding.implementation_state,
        "verdict": verdict,
        "verified_support_count": len(supporting),
        "verified_counterevidence_count": len(contradicting),
        "composition_verified": bool(
            composed and finding.integration_verified
            and supporting and not contradicting
        ),
        "authority_granted": False,
        "external_release": "REFUSE",
    }

def handoff(
    finding: CapabilityFinding,
    destination: str,
    purpose: str
) -> Handoff:
    if destination not in ORGANS:
        raise ValueError("UNKNOWN_DESTINATION")
    if not purpose.strip():
        raise ValueError("MISSING_PURPOSE")

    assessment = evaluate(finding)

    return Handoff(
        destination=destination,
        finding_id=finding.finding_id,
        purpose=purpose,
        payload={
            "assessment": assessment,
            "claim": finding.claim,
            "required_organs": list(finding.required_organs),
            "evidence": [asdict(e) for e in finding.evidence],
            "status": "PROPOSAL_ONLY",
        },
    )
