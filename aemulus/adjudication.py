"""Conservative comparative evidence adjudication for Aemulus M1.8."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

Grade = Literal[
    "CLAIM_ONLY",
    "INDEX_OBSERVATION",
    "SOURCE_DOCUMENTED",
    "INDEPENDENTLY_CORROBORATED",
    "EXECUTION_VERIFIED",
]

Verdict = Literal[
    "UNDETERMINED",
    "RIVAL_ADVANTAGE_EVIDENCED",
    "DIO_ADVANTAGE_EVIDENCED",
    "COMPARABLE_EVIDENCED",
]

GRADES = {
    "CLAIM_ONLY": 0,
    "INDEX_OBSERVATION": 0,
    "SOURCE_DOCUMENTED": 1,
    "INDEPENDENTLY_CORROBORATED": 2,
    "EXECUTION_VERIFIED": 3,
}

DECISIONS = {
    "RIVAL_ADVANTAGE_EVIDENCED",
    "DIO_ADVANTAGE_EVIDENCED",
    "COMPARABLE_EVIDENCED",
}


@dataclass(frozen=True)
class AdjudicationEvidence:
    evidence_id: str
    subject: Literal["DIO", "RIVAL"]
    grade: Grade
    source_ref: str
    capability_scope: str
    custody_verified: bool = False
    execution_verified: bool = False
    contradiction: bool = False


@dataclass(frozen=True)
class Review:
    reviewer_id: str
    reviewed_evidence_ids: tuple[str, ...]
    comparable_scope: str
    proposed_verdict: Verdict
    approved: bool = False


def adjudicate(
    *,
    finding_id: str,
    evidence: tuple[AdjudicationEvidence, ...],
    review: Review | None = None,
) -> dict:
    if not finding_id:
        raise ValueError("MISSING_FINDING_ID")

    ids = [e.evidence_id for e in evidence]
    if any(not i for i in ids) or len(ids) != len(set(ids)):
        raise ValueError("INVALID_OR_DUPLICATE_EVIDENCE_ID")

    for e in evidence:
        if e.subject not in {"DIO", "RIVAL"}:
            raise ValueError("INVALID_SUBJECT")
        if e.grade not in GRADES:
            raise ValueError("INVALID_GRADE")
        if not e.source_ref or not e.capability_scope:
            raise ValueError("INCOMPLETE_EVIDENCE")
        if e.execution_verified and e.grade != "EXECUTION_VERIFIED":
            raise ValueError("INCONSISTENT_EXECUTION_GRADE")

    result = {
        "schema": "dio.aemulus.adjudication.v1",
        "finding_id": finding_id,
        "evidence_ids": ids,
        "contradiction_ids": [
            e.evidence_id for e in evidence if e.contradiction
        ],
        "review_state": "NOT_APPROVED",
        "verdict": "UNDETERMINED",
        "independent_authentication": "NOT_PERFORMED",
        "external_release": "REFUSE",
        "external_effects": False,
    }

    if review is None:
        return result

    if review.proposed_verdict not in DECISIONS | {"UNDETERMINED"}:
        raise ValueError("INVALID_PROPOSED_VERDICT")

    if not review.approved or not review.reviewer_id:
        return result

    if (
        not review.reviewed_evidence_ids
        or len(review.reviewed_evidence_ids)
           != len(set(review.reviewed_evidence_ids))
        or set(review.reviewed_evidence_ids) != set(ids)
    ):
        raise ValueError("REVIEW_EVIDENCE_BINDING_MISMATCH")

    if not review.comparable_scope:
        raise ValueError("MISSING_COMPARABLE_SCOPE")

    eligible = {
        side: [
            e for e in evidence
            if e.subject == side
            and e.capability_scope == review.comparable_scope
            and e.custody_verified
            and e.execution_verified
            and e.grade == "EXECUTION_VERIFIED"
            and not e.contradiction
        ]
        for side in ("DIO", "RIVAL")
    }

    contradictions = [
        e for e in evidence
        if e.contradiction
        and e.capability_scope == review.comparable_scope
    ]

    result["review_state"] = "REVIEW_RECORDED"

    if contradictions:
        result["review_state"] = "CONTESTED"
        return result

    dio = bool(eligible["DIO"])
    rival = bool(eligible["RIVAL"])

    # Evidence of execution alone does not establish superiority.
    # A reviewer must propose a scoped comparative conclusion.
    proposed = review.proposed_verdict

    if proposed == "RIVAL_ADVANTAGE_EVIDENCED" and rival and dio:
        result["review_state"] = "COMPARATIVE_ASSESSMENT"
        result["verdict"] = proposed

    elif proposed == "DIO_ADVANTAGE_EVIDENCED" and dio and rival:
        result["review_state"] = "COMPARATIVE_ASSESSMENT"
        result["verdict"] = proposed

    elif proposed == "COMPARABLE_EVIDENCED" and dio and rival:
        result["review_state"] = "COMPARATIVE_ASSESSMENT"
        result["verdict"] = proposed

    return result
