"""Operator projections and gated decisions over canonical customer cases."""
from __future__ import annotations

import hashlib
import json
from copy import deepcopy
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .customer_cases import list_cases, load_case, update_case
from .intake_scope_quote import _product, approve_operator_review_quote, operator_quote_amount_bounds
from .state import file_lock


def _digest(value: Any) -> str:
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode()).hexdigest()


def _version(case: dict[str, Any]) -> str:
    return _digest(case)


def _sessions(state_root: Path, case_id: str) -> list[dict[str, Any]]:
    root = Path(state_root).parent / "vesper" / "web_chat"
    sessions = []
    for path in root.glob("VWC-*/SESSION.json"):
        try:
            session = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if session.get("canonical_case_id") == case_id:
            sessions.append(session)
    return sorted(sessions, key=lambda row: str(row.get("updated_at") or ""))


def _approved_sample_review_is_current(case: dict[str, Any]) -> bool:
    """Accept a completed sample feasibility review as intake evidence.

    This removes the duplicate public-intake approval step after Seraph-assisted
    sample review. It does not clear quarantine, authorize processing, or replace
    the separate operator pricing decision.
    """
    review = case.get("sample_review") or {}
    if not (review.get("state") == "SAMPLE_REVIEW_APPROVED"
            and review.get("review_completed") is True
            and review.get("approved") is True):
        return False
    findings = review.get("findings") or {}
    digest = str(findings.get("sha256") or "").lower()
    attachment_ids = list(review.get("attachment_ids") or [])
    attachments = {
        str(row.get("attachment_id") or ""): row
        for row in case.get("attachments") or [] if isinstance(row, dict)
    }
    if not digest or not attachment_ids or any(aid not in attachments for aid in attachment_ids):
        return False
    for aid in attachment_ids:
        row = attachments[aid]
        scan = row.get("clamav_scan") or {}
        if (row.get("state") != "quarantined"
                or str(row.get("sha256") or "").lower() != digest
                or scan.get("result") != "NO_DETECTION"
                or str(scan.get("source_sha256") or "").lower() != digest
                or str(scan.get("scanner_copy_sha256") or "").lower() != digest):
            return False
    review_scan = review.get("clamav_scan") or {}
    return (review_scan.get("result") == "NO_DETECTION"
            and str(review_scan.get("source_sha256") or "").lower() == digest
            and str(review_scan.get("scanner_copy_sha256") or "").lower() == digest)


def _intake_review_satisfied(case: dict[str, Any]) -> bool:
    return ((case.get("public_intake_review") or {}).get("decision") == "APPROVE"
            or _approved_sample_review_is_current(case))


def case_queue(state_root: Path, *, query: str = "", stage: str = "", offset: int = 0, limit: int = 50) -> dict[str, Any]:
    query = query.strip().casefold()
    offset = max(0, int(offset))
    limit = max(1, min(100, int(limit)))
    session_contacts = {}
    for path in (Path(state_root).parent / "vesper" / "web_chat").glob("VWC-*/SESSION.json"):
        try:
            session = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        case_id = str(session.get("canonical_case_id") or "")
        if case_id:
            session_contacts[case_id] = {"name": str((session.get("contact") or {}).get("name") or ""), "email": str((session.get("contact") or {}).get("email") or ""), "conversation_id": str(session.get("conversation_id") or "")}
    rows = []
    for case in list_cases(state_root, limit=100000):
        if stage and case.get("stage") != stage:
            continue
        searchable = " ".join(str(case.get(key) or "") for key in ("case_id", "product_id", "contact_email", "customer_id", "requested_outcome"))
        searchable += " " + " ".join(str(value) for value in case.get("conversation_ids") or [])
        contact = session_contacts.get(str(case.get("case_id") or ""), {})
        searchable += " " + " ".join(str(contact.get(key) or "") for key in ("name", "email", "conversation_id"))
        if query and query not in searchable.casefold():
            continue
        commercial = case.get("commercial") or {}
        quote_result = commercial.get("quote_result") or {}
        rows.append({
            "case_id": case.get("case_id"), "stage": case.get("stage"), "product_id": case.get("product_id"),
            "contact_email": case.get("contact_email") or contact.get("email"), "contact_name": contact.get("name"), "customer_id": case.get("customer_id"),
            "requested_outcome": case.get("requested_outcome") or (case.get("scope_receipt") or {}).get("requested_outcome"),
            "updated_at": case.get("updated_at"), "attachment_count": len(case.get("attachments") or []),
            "quote_decision": quote_result.get("decision"), "quote_reason": quote_result.get("reason"),
            "quote_id": commercial.get("quote_id"), "version": _version(case),
        })
    return {"schema": "dio.business.customer_case_queue.v1", "total": len(rows), "offset": offset, "limit": limit, "cases": rows[offset:offset + limit]}


def case_detail(dio_root: Path, state_root: Path, case_id: str) -> dict[str, Any]:
    from .customer_batch_intake import paypal_invoice_readiness
    case = load_case(state_root, case_id)
    if case is None:
        raise ValueError("canonical customer case not found")
    commercial = case.get("commercial") or {}
    result = commercial.get("quote_result") or {}
    request = result.get("quote_request") or commercial.get("quote_request") or {}
    reconciliation: dict[str, Any] = {}
    if request:
        try:
            basis = operator_quote_amount_bounds(case, _product(Path(dio_root), str(case.get("product_id") or "")), request)
            reconciliation = {
                "scope_quantity": (case.get("scope_receipt") or {}).get("scope_quantity"),
                "scope_unit": (case.get("scope_receipt") or {}).get("primary_scope_unit"),
                "pricing_model": basis["pricing_model"], "pricing_unit": basis["unit"],
                "pricing_unit_quantity": basis["unit_quantity"],
                "unit_reference_band_zar": basis["unit_reference_band_zar"],
                "total_reference_band_zar": basis["total_reference_band_zar"],
                "tier_reference_amount_zar": (result.get("pricing_reference") or {}).get("amount_zar"),
                "reference_is_quote": False,
            }
        except ValueError as exc:
            reconciliation = {"error": str(exc), "reference_is_quote": False}
    sessions = _sessions(Path(state_root), case_id)
    conversation = []
    for session in sessions:
        for message in session.get("messages") or []:
            conversation.append({"conversation_id": session.get("conversation_id"), "role": message.get("role"), "text": message.get("text"), "created_at": message.get("created_at"), "attachment_ids": message.get("attachment_ids") or []})
    conversation.sort(key=lambda row: str(row.get("created_at") or ""))
    attachments = []
    for row in case.get("attachments") or []:
        if isinstance(row, dict):
            attachments.append({key: row.get(key) for key in ("attachment_id", "original_file_name", "file_name", "state", "sha256", "size_bytes", "scan_state", "clamav_scan", "safe_to_parse", "safe_to_execute", "review_state")})
    return {
        "schema": "dio.business.customer_case_detail.v1", "case_id": case_id, "version": _version(case),
        "stage": case.get("stage"), "product_id": case.get("product_id"), "contact_email": case.get("contact_email"),
        "customer_id": case.get("customer_id"), "conversation_ids": case.get("conversation_ids") or [],
        "conversation": conversation, "scope": case.get("scope") or {}, "scope_receipt": case.get("scope_receipt") or {},
        "intake": case.get("intake") or {}, "attachments": attachments, "sample_review": case.get("sample_review") or {},
        "intake_review_satisfied": _intake_review_satisfied(case),
        "public_intake_review": case.get("public_intake_review") or {}, "customer_quote_review": case.get("customer_quote_review") or {},
        "quote_request": request, "quote_reason": result.get("reason"), "quote_decision": result.get("decision"),
        "quote": result.get("quote"), "pricing_reconciliation": reconciliation,
        "review_receipts": case.get("review_receipts") or [], "final_order": case.get("final_order") or {},
        "payment_state": commercial.get("payment_state") or "not_verified", "invoice_id": commercial.get("invoice_id"),
        "paypal_invoice": paypal_invoice_readiness(case),
        "fulfilment_authority_created": bool((case.get("fulfilment") or {}).get("request")),
        "release_authority_created": bool((case.get("fulfilment") or {}).get("release_authority")),
    }


def preview_quote(dio_root: Path, state_root: Path, case_id: str, amount_zar: Any, evidence_note: str, terms: dict[str, Any]) -> dict[str, Any]:
    detail = case_detail(dio_root, state_root, case_id)
    if detail["stage"] != "NEEDS_YOU" or detail["quote_decision"] != "NEEDS_YOU":
        raise ValueError("canonical operator quote review is not pending")
    if not detail.get("intake_review_satisfied"):
        raise ValueError("a current public intake or sample feasibility review must be approved before quote review")
    if isinstance(amount_zar, bool) or not str(amount_zar).isdigit() or int(amount_zar) < 1:
        raise ValueError("a positive integer ZAR amount is required")
    amount = int(amount_zar)
    if not str(evidence_note or "").strip():
        raise ValueError("a pricing evidence note is required")
    if not isinstance(terms, dict):
        raise ValueError("customer-readable quote terms are required")
    for key in ("scope_summary", "delivery_schedule", "valid_until"):
        if not str(terms.get(key) or "").strip():
            raise ValueError(f"quote {key} is required")
    if not terms.get("included_services") or not terms.get("payment_terms_days"):
        raise ValueError("included services and payment terms are required")
    if isinstance(terms["payment_terms_days"], bool) or not str(terms["payment_terms_days"]).isdigit() or not 1 <= int(terms["payment_terms_days"]) <= 90:
        raise ValueError("invoice payment terms must be 1–90 calendar days")
    try:
        if datetime.fromisoformat(str(terms["valid_until"])).date() <= datetime.now(timezone.utc).date():
            raise ValueError("quote validity must be in the future")
    except ValueError as exc:
        raise ValueError("quote validity must be a future ISO date") from exc
    band = detail["pricing_reconciliation"].get("total_reference_band_zar") or {}
    if amount < int(band.get("min") or 0) or amount > int(band.get("max") or 0):
        raise ValueError("approved total is outside the governed total reference band")
    quantity = int(detail["pricing_reconciliation"].get("pricing_unit_quantity") or 1)
    return {"schema": "dio.business.customer_quote_preview.v1", "case_id": case_id, "case_version": detail["version"], "amount_zar": amount, "currency": "ZAR", "pricing_reconciliation": detail["pricing_reconciliation"], "effective_unit_amount_zar": amount / quantity, "evidence_note": evidence_note.strip(), "customer_readable_terms": deepcopy(terms), "quote_reason": detail["quote_reason"], "reference_is_quote": False, "invoice_issue_authority": False, "payment_collection_authority": False, "fulfilment_authority_created": False, "release_authority_created": False}


def decide_case(dio_root: Path, state_root: Path, case_id: str, *, action: str, decision: str, operator: str, expected_version: str, evidence_note: str, approved_amount_zar: Any = None, operator_terms: dict[str, Any] | None = None) -> dict[str, Any]:
    if action not in {"public_intake_review", "customer_quote_review"} or decision not in {"APPROVE", "REFUSE"}:
        raise ValueError("unknown review action or decision")
    operator = str(operator or "").strip()
    note = str(evidence_note or "").strip()
    if not operator or not note or not expected_version:
        raise ValueError("authenticated operator, case version and evidence note are required")
    state_root = Path(state_root)
    with file_lock(state_root / "customer_cases" / "CASE_WRITE.lock"):
        case = load_case(state_root, case_id)
        if case is None:
            raise ValueError("canonical customer case not found")
        if _version(case) != expected_version:
            raise ValueError("stale customer case version; reload the case before deciding")
        if (case.get(action) or {}).get("decision"):
            raise ValueError("this review has already been decided")
        quote = None
        if action == "public_intake_review":
            if not case.get("attachments") or case.get("stage") not in {"FILES_RECEIVED_QUARANTINED", "SCOPE_ASSESSED", "NEEDS_YOU"}:
                raise ValueError("public intake review requires a quarantined canonical intake")
            if any(row.get("state") != "quarantined" for row in case.get("attachments") or []):
                raise ValueError("public intake review requires quarantined attachment custody")
            review = {"decision": decision, "reviewed_by": operator, "reviewed_at": datetime.now(timezone.utc).isoformat(), "evidence_note": note, "scope": "custody and quotation feasibility only", "malware_clearance": False, "safe_to_parse": False, "safe_to_execute": False, "authority_created": False}
            case = update_case(state_root, case, patch={action: review}, evidence_ref=f"{action}:{_digest(review)}")
        else:
            if not _intake_review_satisfied(case):
                raise ValueError("a current public intake or sample feasibility review must be approved before quote review")
            pending = ((case.get("commercial") or {}).get("quote_result") or {})
            if case.get("stage") != "NEEDS_YOU" or pending.get("decision") != "NEEDS_YOU":
                raise ValueError("canonical operator quote review is not pending")
            if decision == "APPROVE":
                preview_quote(dio_root, state_root, case_id, approved_amount_zar, note, operator_terms or {})
                result = approve_operator_review_quote(Path(dio_root), state_root, case_id, approved_by=operator, approved_amount_zar=approved_amount_zar, evidence_ref=f"customer_quote_review:{_digest({'case_id': case_id, 'operator': operator, 'note': note})}", operator_terms=operator_terms)
                quote = result["quote"]
                case = load_case(state_root, case_id)
            else:
                refused = deepcopy(pending)
                refused["decision"] = "REFUSED"
                refused["reason"] = "operator_review_refused"
                refused["refusal_note"] = note
                refused["refused_by"] = operator
                refused["quote_result_sha256"] = _digest({key: value for key, value in refused.items() if key != "quote_result_sha256"})
                case = update_case(state_root, case, patch={"commercial": {"quote_result": refused, "quote_state": "refused", "quote_issue_authority": False}}, evidence_ref=f"customer_quote_refusal:{refused['quote_result_sha256']}")
            review = {"decision": decision, "reviewed_by": operator, "reviewed_at": datetime.now(timezone.utc).isoformat(), "evidence_note": note, "quote_id": (quote or {}).get("quote_id"), "authority_created": False}
            case = update_case(state_root, case, patch={action: review}, evidence_ref=f"{action}:{_digest(review)}")
        receipt = {"schema": "dio.business.operator_review_receipt.v1", "case_id": case_id, "action": action, "decision": decision, "operator": operator, "expected_case_version": expected_version, "evidence_note": note, "decided_at": review["reviewed_at"], "quote_id": (quote or {}).get("quote_id"), "authority_created": False}
        receipt["receipt_sha256"] = _digest(receipt)
        case = update_case(state_root, case, patch={"review_receipts": [*(case.get("review_receipts") or []), receipt]}, evidence_ref=f"review_receipt:{receipt['receipt_sha256']}")
        return {"case": case, "version": _version(case), "receipt": receipt, "quote": quote}
