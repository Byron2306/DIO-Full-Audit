"""Fail-closed validation of Vesper's customer-facing responses.

An attachment receipt is only trusted after an upstream native
custody verifier has validated it. This module never grants custody,
pricing, payment, production or release authority.
"""
from __future__ import annotations

import re
from dataclasses import dataclass


CUSTODY_CLAIM = re.compile(
    r"\b(?:attachment|uploaded file|batch)\b"
    r".{0,140}\b(?:recorded|received|quarantined|scanned)\b"
    r"|"
    r"\b(?:attachment|uploaded file|batch)\b"
    r".{0,140}\bin quarantine\b",
    re.IGNORECASE | re.DOTALL,
)

TURNAROUND_QUESTION = re.compile(
    r"\b(?:how long|when|turnaround|waiting time|"
    r"how soon|how much longer)\b",
    re.IGNORECASE,
)

OPERATOR_CONTEXT = re.compile(
    r"\b(?:operator|quotation|quote|pricing|invoice|"
    r"approval|review)\b",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class ReplyDecision:
    allowed: bool
    reason: str
    customer_text: str


def asks_operator_turnaround(customer_text: str) -> bool:
    return bool(
        TURNAROUND_QUESTION.search(customer_text or "")
        and OPERATOR_CONTEXT.search(customer_text or "")
    )


def operator_turnaround_answer(
    *,
    case_id: str,
    quote_request_id: str | None = None,
    approved_sla: str | None = None,
) -> str:
    """Never invent a review SLA."""
    if approved_sla:
        time_answer = (
            "The published review timeframe is "
            f"{approved_sla}."
        )
    else:
        time_answer = (
            "I don't have a verified turnaround time "
            "for the operator's review, so I can't "
            "promise when your quotation will be ready."
        )

    reference = (
        f" Your quote request reference is {quote_request_id}."
        if quote_request_id else ""
    )

    return (
        time_answer
        + " The quotation remains subject to operator review."
        + reference
        + (
            f" Your case reference is {case_id}."
            if case_id else ""
        )
    )


def evaluate_reply(
    *,
    customer_message: str,
    candidate_reply: str,
    case_id: str,
    verified_custody: bool = False,
    quote_request_id: str | None = None,
    approved_sla: str | None = None,
) -> ReplyDecision:
    """Validate a reply before text or speech presentation.

    verified_custody must come from the native Seraph/attachment
    verifier, never an LLM assertion or mere file upload event.
    """

    if CUSTODY_CLAIM.search(candidate_reply or "") and not verified_custody:
        return ReplyDecision(
            False,
            "UNVERIFIED_ATTACHMENT_CUSTODY_CLAIM",
            (
                "I cannot confirm that an attachment has been "
                "received and verified against this case. "
                "Any file intake requires a separate custody check."
            ),
        )

    if asks_operator_turnaround(customer_message):
        return ReplyDecision(
            True,
            "OPERATOR_TURNAROUND_ANSWER",
            operator_turnaround_answer(
                case_id=case_id,
                quote_request_id=quote_request_id,
                approved_sla=approved_sla,
            ),
        )

    return ReplyDecision(
        True,
        "CANDIDATE_ACCEPTED",
        candidate_reply,
    )
