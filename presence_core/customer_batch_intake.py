"""Post-acceptance customer source custody on the existing final order."""
from __future__ import annotations

import re
import hashlib
import json
from copy import deepcopy
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from .customer_cases import load_case, update_case
from .state import file_lock


def _hash(value: Any) -> str:
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode()).hexdigest()


def verify_accepted_batch_source(state_root: Path, source: dict[str, Any]) -> None:
    """Recheck the held manifest and bytes before a custody decision or work queue."""
    state_root = Path(state_root).resolve()
    aid = str(source.get("attachment_id") or "")
    if not re.fullmatch(r"ATT-[A-Za-z0-9-]+", aid):
        raise ValueError("invalid accepted batch attachment ID")
    manifest_path = state_root / "quarantine" / aid / "ATTACHMENT.json"
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise ValueError("accepted batch quarantine manifest is unavailable") from exc
    if not isinstance(manifest, dict) or manifest.get("attachment_id") != aid or manifest.get("state") != "quarantined" or manifest.get("sha256") != source.get("sha256"):
        raise ValueError("accepted batch quarantine manifest mismatch")
    blob = Path(str(manifest.get("blob_path") or "")).resolve()
    quarantine_root = (state_root.parent / "vesper" / "quarantine").resolve()
    if quarantine_root not in blob.parents or not blob.is_file() or str(source.get("blob_path") or "") != str(blob):
        raise ValueError("accepted batch source escaped quarantine")
    data = blob.read_bytes()
    if len(data) != int(source.get("size_bytes") or -1) or len(data) != int(manifest.get("size_bytes") or -1) or hashlib.sha256(data).hexdigest() != source.get("sha256"):
        raise ValueError("accepted batch source bytes changed")
    if (manifest.get("clamav_scan") or {}) != (source.get("clamav_scan") or {}):
        raise ValueError("accepted batch Seraph manifest evidence changed")


def review_accepted_order_batch(state_root: Path, case_id: str, *, operator: str, expected_version: str, verified_page_count: int, evidence_note: str) -> dict[str, Any]:
    """Audit source custody and scope without clearing quarantine or starting work."""
    from .customer_intake_workbench import _version

    operator, evidence_note = str(operator or "").strip(), str(evidence_note or "").strip()
    if not operator or not evidence_note:
        raise ValueError("authenticated operator and batch review evidence are required")
    if isinstance(verified_page_count, bool) or not str(verified_page_count).isdigit() or int(verified_page_count) < 1:
        raise ValueError("verified positive page count is required")
    with file_lock(Path(state_root) / "customer_cases" / "CASE_WRITE.lock"):
        case = load_case(state_root, case_id)
        if case is None:
            raise ValueError("canonical accepted order case not found")
        if _version(case) != expected_version:
            raise ValueError("stale customer case version; reload the case before deciding")
        order = deepcopy(case.get("final_order") or {})
        batch = deepcopy(order.get("batch_intake") or {})
        if batch.get("custody_review_approved"):
            raise ValueError("accepted batch custody was already reviewed")
        ids = list(batch.get("source_attachment_ids") or [])
        expected = int(batch.get("expected_document_count") or 0)
        cap = int(batch.get("page_cap") or 0)
        if expected < 1 or len(ids) != expected or len(set(ids)) != expected:
            raise ValueError("complete accepted document batch is required")
        if cap < 1 or int(verified_page_count) > cap:
            raise ValueError("verified pages exceed the accepted page cap; obtain a revised quote")
        attachments = {row.get("attachment_id"): row for row in case.get("attachments") or [] if isinstance(row, dict)}
        evidence = []
        for aid in ids:
            row = attachments.get(aid)
            if not row or row.get("state") != "quarantined" or row.get("safe_to_parse") is not False or row.get("safe_to_execute") is not False:
                raise ValueError("batch source quarantine custody is incomplete")
            scan = row.get("clamav_scan") or {}
            if scan.get("result") != "NO_DETECTION" or scan.get("source_sha256") != row.get("sha256") or scan.get("scanner_copy_sha256") != row.get("sha256"):
                raise ValueError("every accepted source requires matching Seraph NO_DETECTION evidence")
            verify_accepted_batch_source(state_root, row)
            evidence.append({"attachment_id": aid, "sha256": row["sha256"], "scan_result": scan["result"], "scan_ended_at": scan.get("scan_ended_at")})
        receipt = {"schema": "dio.customer_batch_custody_review.v1", "case_id": case_id, "order_id": order.get("order_id"), "quote_truth_sha256": order.get("quote_truth_sha256"), "operator": operator, "reviewed_at": datetime.now(timezone.utc).isoformat(), "verified_page_count": int(verified_page_count), "page_cap": cap, "source_evidence": evidence, "evidence_note": evidence_note, "malware_clearance_claimed": False, "processing_authority_created": False, "release_authority_created": False}
        receipt["receipt_sha256"] = _hash(receipt)
        batch.update({"state": "CUSTODY_REVIEWED_AWAITING_SETTLEMENT", "custody_review_approved": True, "verified_page_count": int(verified_page_count), "custody_review_receipt": receipt, "processing_authority_created": False, "authority_created": False})
        order["batch_intake"] = batch
        updated = update_case(state_root, case, patch={"final_order": order}, evidence_ref=f"batch_custody_review:{receipt['receipt_sha256']}")
        return {"case": updated, "version": _version(updated), "receipt": receipt}


def accepted_order_invoice_spec(case: dict[str, Any], *, customer_name: str, customer_email: str = "", customer_organisation: str = "", issue_date: str | None = None) -> dict[str, Any]:
    """Build exact accepted-scope billing data without granting payment authority."""
    commercial = case.get("commercial") or {}
    result = commercial.get("quote_result") or {}
    quote = result.get("quote") or {}
    acceptance = commercial.get("customer_acceptance") or {}
    order = case.get("final_order") or {}
    if result.get("decision") != "ALLOW_PRESENTATION" or not acceptance.get("accepted_at") or order.get("accepted_quote_id") != quote.get("quote_id") or order.get("quote_truth_sha256") != quote.get("quote_truth_sha256"):
        raise ValueError("invoice requires the exact customer-accepted quote")
    quote_basis = {key: value for key, value in quote.items() if key != "quote_truth_sha256"}
    scope = case.get("scope_receipt") or {}
    if (_hash(quote_basis) != quote.get("quote_truth_sha256")
        or quote.get("scope_receipt_sha256") != scope.get("scope_receipt_sha256")
        or order.get("scope_receipt_sha256") != scope.get("scope_receipt_sha256")
        or _hash({key: value for key, value in scope.items() if key != "scope_receipt_sha256"}) != scope.get("scope_receipt_sha256")):
        raise ValueError("accepted quote or scope hash integrity check failed")
    if not str(customer_name or "").strip():
        raise ValueError("customer billing name is required")
    amount = quote.get("amount")
    days = quote.get("payment_terms_days")
    if isinstance(amount, bool) or not str(amount).isdigit() or int(amount) < 1:
        raise ValueError("accepted quote amount is invalid")
    if isinstance(days, bool) or not str(days).isdigit() or not 1 <= int(days) <= 90:
        raise ValueError("accepted quote payment terms are invalid")
    base = date.fromisoformat(issue_date) if issue_date else datetime.now(timezone.utc).date()
    batch = order.get("batch_intake") or {}
    scope_summary = str(quote.get("scope_summary") or "").strip()
    if batch.get("expected_document_count"):
        description = (f"{case.get('product_id') or 'DIO service'} — {int(batch['expected_document_count'])} DOCX reports, maximum {int(batch.get('page_cap') or 0)} pages. {scope_summary}")
    else:
        description = f"{case.get('product_id') or 'DIO service'} — {scope_summary}"
    return {
        "customer_name": str(customer_name).strip(), "customer_email": str(customer_email or "").strip(),
        "customer_organisation": str(customer_organisation or "").strip(),
        "description": description[:1000], "amount_minor": int(amount) * 100, "quantity": 1,
        "currency": str(quote.get("currency") or "ZAR"), "due_date": (base + timedelta(days=int(days))).isoformat(),
        "tax_minor": 0, "tax_label": "Tax not applied", "case_id": str(case.get("case_id") or ""),
        "quote_id": str(quote.get("quote_id") or ""), "order_id": str(order.get("order_id") or ""),
        "quote_truth_sha256": str(quote.get("quote_truth_sha256") or ""),
        "scope_receipt_sha256": str((case.get("scope_receipt") or {}).get("scope_receipt_sha256") or ""),
        "notes": "Issued against the exact customer-accepted quotation. Payment and production remain separately held.",
    }


def paypal_invoice_readiness(case: dict[str, Any]) -> dict[str, Any]:
    """Expose the provider currency boundary without pretending a local invoice is PayPal."""
    from commerce.paypal_local import PAYPAL_TWO_DECIMAL_CURRENCIES

    quote = (((case.get("commercial") or {}).get("quote_result") or {}).get("quote") or {})
    currency = str(quote.get("currency") or "").upper()
    if not (case.get("final_order") or {}).get("accepted_quote_id"):
        state, reason = "AWAITING_EXACT_ACCEPTANCE", "The customer must accept the exact quote first."
    elif currency not in PAYPAL_TWO_DECIMAL_CURRENCIES:
        state, reason = "HELD_UNSUPPORTED_QUOTE_CURRENCY", f"PayPal does not support the accepted {currency} quote currency in this integration. A separately approved and customer-accepted conversion is required."
    else:
        state, reason = "NOT_ISSUED", "A PayPal invoice has not been created or sent."
    return {"state": state, "reason": reason, "quote_currency": currency, "paypal_invoice_id": None, "payment_verified": False, "authority_created": False}


def record_accepted_order_batch(state_root: Path, case_id: str, attachments: list[dict[str, Any]], *, conversation_id: str) -> dict[str, Any]:
    if not conversation_id:
        raise ValueError("bound customer conversation is required")
    if not isinstance(attachments, list) or not attachments:
        raise ValueError("at least one quarantined batch document is required")
    state_root = Path(state_root)
    with file_lock(state_root / "customer_cases" / "CASE_WRITE.lock"):
        case = load_case(state_root, case_id)
        if case is None:
            raise ValueError("canonical accepted order case not found")
        commercial = case.get("commercial") or {}
        quote = ((commercial.get("quote_result") or {}).get("quote") or {})
        acceptance = commercial.get("customer_acceptance") or {}
        order = deepcopy(case.get("final_order") or {})
        if not acceptance.get("accepted_at") or order.get("accepted_quote_id") != quote.get("quote_id") or order.get("quote_truth_sha256") != quote.get("quote_truth_sha256"):
            raise ValueError("exact customer-accepted quote is required for batch intake")
        if case.get("stage") in {"WORK_QUEUED", "PROCESSING", "REVIEW_READY", "RELEASE_APPROVAL", "DELIVERED", "CLOSED"}:
            raise ValueError("batch intake is closed after processing starts")
        batch = deepcopy(order.get("batch_intake") or {})
        expected = int(batch.get("expected_document_count") or 0)
        if expected < 1:
            raise ValueError("accepted quote has no governed document batch scope")
        current_ids = list(batch.get("source_attachment_ids") or [])
        case_attachments = [deepcopy(row) for row in case.get("attachments") or [] if isinstance(row, dict)]
        new_records = []
        for source in attachments:
            if not isinstance(source, dict):
                raise ValueError("batch attachment record is invalid")
            aid = str(source.get("attachment_id") or "").strip()
            digest = str(source.get("sha256") or "").lower()
            name = str(source.get("original_file_name") or "").strip()
            if not aid or not re.fullmatch(r"[a-f0-9]{64}", digest) or not name.lower().endswith(".docx"):
                raise ValueError("batch intake requires a quarantined DOCX with SHA-256 custody")
            if source.get("state") != "quarantined" or source.get("safe_to_parse") is not False or source.get("safe_to_execute") is not False:
                raise ValueError("batch source must remain quarantined and non-executable")
            if aid in current_ids:
                continue
            if aid in {row.get("attachment_id") for row in new_records}:
                raise ValueError("duplicate batch attachment ID")
            if any(row.get("attachment_id") == aid for row in case_attachments):
                raise ValueError("sample attachment cannot silently count as an accepted batch source")
            new_records.append(deepcopy(source))
        if len(current_ids) + len(new_records) > expected:
            raise ValueError("batch upload exceeds the accepted document cap")
        if not new_records:
            return {"case": case, "batch_intake": batch, "new_attachment_ids": [], "authority_created": False}
        for record in new_records:
            record["review_state"] = "BATCH_QUARANTINED"
            record["safe_to_parse"] = False
            record["safe_to_execute"] = False
            case_attachments.append(record)
            current_ids.append(str(record["attachment_id"]))
        batch.update({
            "state": "QUARANTINED_PENDING_OPERATOR_REVIEW" if len(current_ids) == expected else "AWAITING_CUSTOMER_FILES",
            "source_attachment_ids": current_ids,
            "received_document_count": len(current_ids),
            "last_received_at": datetime.now(timezone.utc).isoformat(),
            "conversation_id": conversation_id,
            "custody_review_approved": False,
            "verified_page_count": None,
            "processing_authority_created": False,
            "authority_created": False,
        })
        order["batch_intake"] = batch
        updated = update_case(state_root, case, patch={"attachments": case_attachments, "final_order": order}, evidence_ref=f"accepted_order_batch:{order.get('order_id')}:{','.join(row['attachment_id'] for row in new_records)}")
        return {"case": updated, "batch_intake": batch, "new_attachment_ids": [row["attachment_id"] for row in new_records], "authority_created": False}
