from __future__ import annotations

import hashlib
import json
from copy import deepcopy
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .customer_cases import load_case, update_case
from .intake_scope_quote import approve_operator_review_quote
from .needs_you import resolve_needs_you


def _hash(value: dict[str, Any]) -> str:
    raw = json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()


def issue_operator_review_quote(
    dio_root: Path,
    state_root: Path,
    case_id: str,
    *,
    approved_by: str,
    approved_amount_zar: int,
    evidence_note: str,
    operator_terms: dict[str, Any],
    sample_review_completed: bool = False,
    sample_review_note: str = "",
) -> dict[str, Any]:
    """Complete an explicit operator review, issue a bounded quote, and preserve quarantine."""
    state_root = Path(state_root)
    case = load_case(state_root, str(case_id))
    if case is None:
        raise ValueError(f"customer case not found: {case_id}")
    if str(case.get("stage") or "") != "NEEDS_YOU":
        raise ValueError("operator quote issuance requires an open operator-review case")
    commercial = deepcopy(case.get("commercial") or {})
    pending = deepcopy(commercial.get("quote_result") or {})
    if pending.get("decision") != "NEEDS_YOU" or not (pending.get("quote_request") or {}).get("quote_request_id"):
        raise ValueError("case has no pending canonical quote request")

    approved_by = str(approved_by or "").strip()
    evidence_note = str(evidence_note or "").strip()
    if not approved_by or not evidence_note:
        raise ValueError("operator name and pricing evidence note are required")

    attachments = [row for row in case.get("attachments") or [] if isinstance(row, dict)]
    sample_review = deepcopy(case.get("sample_review") or {})
    pending_sample = bool(attachments) and str(sample_review.get("state") or "ATTACHMENT_QUARANTINED") != "SAMPLE_REVIEW_APPROVED"
    if pending_sample:
        sample_review_note = str(sample_review_note or "").strip()
        if sample_review_completed is not True or not sample_review_note:
            raise ValueError("complete the authorized sample custody/complexity review and record its finding before issuing this quote")
        reviewed_ids = []
        for attachment in attachments:
            attachment["review_state"] = "SAMPLE_REVIEW_APPROVED"
            attachment["sample_review_approved"] = True
            # Review approval does not clear quarantine or authorize parsing/processing.
            attachment["state"] = "quarantined"
            attachment["safe_to_parse"] = False
            attachment["safe_to_execute"] = False
            reviewed_ids.append(str(attachment.get("attachment_id") or ""))
        sample_review.update({
            "state": "SAMPLE_REVIEW_APPROVED",
            "attachment_ids": reviewed_ids,
            "review_completed": True,
            "approved": True,
            "reviewed_by": approved_by,
            "reviewed_at": datetime.now(timezone.utc).isoformat(),
            "review_note": sample_review_note,
            "scope": "quotation feasibility and visual complexity only",
            "quarantine_cleared": False,
            "safe_to_parse": False,
            "safe_to_execute": False,
            "authority_created": False,
        })
        case = update_case(
            state_root,
            case,
            patch={"attachments": attachments, "sample_review": sample_review},
            evidence_ref=f"operator_sample_review:{_hash({'case_id': case_id, 'reviewer': approved_by, 'note': sample_review_note, 'attachments': reviewed_ids})}",
        )
        needs_you_id = str(sample_review.get("needs_you_id") or "").strip()
        if needs_you_id:
            try:
                resolve_needs_you(
                    state_root,
                    needs_you_id,
                    decision="APPROVE",
                    resolved_by=approved_by,
                    evidence_ref=f"operator_sample_review:{case_id}",
                    note="Custody/quotation-complexity review recorded; the file remains quarantined and non-parseable.",
                )
            except ValueError as exc:
                if "already resolved" not in str(exc):
                    raise

    evidence_ref = f"business_dashboard_quote_review:{_hash({'case_id': case_id, 'operator': approved_by, 'evidence_note': evidence_note, 'amount_zar': approved_amount_zar})}"
    quote_result = approve_operator_review_quote(
        Path(dio_root),
        state_root,
        str(case_id),
        approved_by=approved_by,
        approved_amount_zar=approved_amount_zar,
        evidence_ref=evidence_ref,
        operator_terms=operator_terms,
    )
    updated = load_case(state_root, str(case_id)) or {}
    updated_commercial = deepcopy(updated.get("commercial") or {})
    quote = deepcopy(quote_result.get("quote") or {})
    quote["operator_evidence_note"] = evidence_note
    quote["sample_review_note"] = sample_review_note if pending_sample else ""
    quote["sample_review_sha256"] = _hash({"review_note": sample_review_note, "reviewed_by": approved_by}) if pending_sample else ""
    quote["quote_truth_sha256"] = _hash({key: value for key, value in quote.items() if key != "quote_truth_sha256"})
    quote_result["quote"] = quote
    quote_result["quote_result_sha256"] = _hash({key: value for key, value in quote_result.items() if key != "quote_result_sha256"})
    updated_commercial["quote_result"] = quote_result
    updated_commercial["quote_id"] = quote.get("quote_id")
    updated_commercial["quote_state"] = "ready_for_presentation"
    updated = update_case(
        state_root,
        updated,
        patch={"commercial": updated_commercial},
        evidence_ref=f"quote_terms:{quote.get('quote_id')}",
    )
    return {"quote": quote, "quote_result": quote_result, "case": updated, "sample_review_completed": pending_sample, "authority_created": False, "external_effects": False}
