"""Source-bound partial custody review for an accepted DIO order.

Does not grant processing, fulfilment, payment or delivery authority.
Does not release quarantined sources.
"""
from __future__ import annotations

import hashlib
import json
from copy import deepcopy
from datetime import datetime, timezone
from pathlib import Path

from presence_core.customer_cases import load_case, update_case
from presence_core.customer_batch_intake import verify_accepted_batch_source
from presence_core.customer_intake_workbench import _version
from presence_core.state import file_lock


SCHEMA = "dio.customer_partial_batch_custody.v1"


def digest(value: dict) -> str:
    return hashlib.sha256(
        json.dumps(
            value, sort_keys=True, separators=(",", ":"),
            ensure_ascii=False,
        ).encode("utf-8")
    ).hexdigest()


def validate_receipt(case: dict, receipt: dict) -> None:
    """Validate exact snapshot binding, not editing authority."""
    if receipt.get("schema") != SCHEMA:
        raise ValueError("REFUSE: partial custody schema mismatch")

    basis = deepcopy(receipt)
    expected = basis.pop("receipt_sha256", None)
    if expected != digest(basis):
        raise ValueError("REFUSE: partial custody receipt hash mismatch")

    order = case.get("final_order") or {}
    batch = order.get("batch_intake") or {}
    commercial = case.get("commercial") or {}
    quote = (commercial.get("quote_result") or {}).get("quote") or {}

    ids = list(batch.get("source_attachment_ids") or [])

    if (
        receipt.get("case_id") != case.get("case_id")
        or receipt.get("order_id") != order.get("order_id")
        or receipt.get("quote_truth_sha256")
           != order.get("quote_truth_sha256")
        or receipt.get("quote_truth_sha256")
           != quote.get("quote_truth_sha256")
        or receipt.get("source_attachment_ids") != ids
        or receipt.get("expected_document_count")
           != batch.get("expected_document_count")
        or receipt.get("page_cap") != batch.get("page_cap")
    ):
        raise ValueError("REFUSE: partial custody scope changed")

    rows = receipt.get("source_evidence")
    if not isinstance(rows, list) or len(rows) != len(ids):
        raise ValueError("REFUSE: partial custody evidence incomplete")

    if [r.get("attachment_id") for r in rows] != ids:
        raise ValueError("REFUSE: custody attachment identity changed")

    current = {
        r.get("attachment_id"): r
        for r in case.get("attachments") or []
        if isinstance(r, dict)
    }

    for row in rows:
        attachment = current.get(row["attachment_id"]) or {}
        scan = attachment.get("clamav_scan") or {}
        if (
            attachment.get("sha256") != row.get("sha256")
            or scan.get("result") != "NO_DETECTION"
            or scan.get("source_sha256") != row.get("sha256")
            or scan.get("scanner_copy_sha256") != row.get("sha256")
            or attachment.get("state") != "quarantined"
            or attachment.get("safe_to_parse") is not False
            or attachment.get("safe_to_execute") is not False
        ):
            raise ValueError("REFUSE: source custody changed")

    if (
        receipt.get("processing_authority_created") is not False
        or receipt.get("release_authority_created") is not False
        or receipt.get("external_effects") is not False
    ):
        raise ValueError("REFUSE: custody may not create authority")


def review_partial_batch(
    state_root: Path,
    case_id: str,
    *,
    operator: str,
    expected_version: str,
    verified_page_count: int,
    evidence_note: str,
) -> dict:
    """Record operator-reviewed partial custody without authorizing work."""
    state_root = Path(state_root)

    operator = str(operator or "").strip()
    evidence_note = str(evidence_note or "").strip()

    if not operator or not evidence_note or not expected_version:
        raise ValueError("REFUSE: operator, case version and evidence required")

    if (
        isinstance(verified_page_count, bool)
        or not isinstance(verified_page_count, int)
        or verified_page_count < 1
    ):
        raise ValueError("REFUSE: verified positive page count required")

    with file_lock(
        state_root / "customer_cases" / "CASE_WRITE.lock"
    ):
        case = load_case(state_root, case_id)
        if not isinstance(case, dict):
            raise ValueError("REFUSE: canonical case missing")

        if _version(case) != expected_version:
            raise ValueError("REFUSE: stale case version")

        if case.get("stage") in {
            "WORK_QUEUED", "PROCESSING", "REVIEW_READY",
            "RELEASE_APPROVAL", "DELIVERED", "CLOSED",
        }:
            raise ValueError("REFUSE: processing already started")

        order = deepcopy(case.get("final_order") or {})
        batch = deepcopy(order.get("batch_intake") or {})
        commercial = case.get("commercial") or {}
        quote = (commercial.get("quote_result") or {}).get("quote") or {}
        acceptance = commercial.get("customer_acceptance") or {}

        if (
            not acceptance.get("accepted_at")
            or not order.get("accepted_quote_id")
            or order.get("accepted_quote_id") != quote.get("quote_id")
            or not order.get("quote_truth_sha256")
            or order.get("quote_truth_sha256")
               != quote.get("quote_truth_sha256")
        ):
            raise ValueError("REFUSE: accepted quote binding missing")

        ids = list(batch.get("source_attachment_ids") or [])
        expected = int(batch.get("expected_document_count") or 0)
        cap = int(batch.get("page_cap") or 0)

        if not (0 < len(ids) < expected):
            raise ValueError("REFUSE: not an incomplete accepted batch")
        if len(ids) != len(set(ids)):
            raise ValueError("REFUSE: duplicate attachment IDs")
        if cap < 1 or verified_page_count > cap:
            raise ValueError("REFUSE: page cap exceeded")

        if batch.get("partial_custody_review"):
            raise ValueError(
                "REFUSE: existing partial review requires explicit revision"
            )

        sources = {
            row.get("attachment_id"): row
            for row in case.get("attachments") or []
            if isinstance(row, dict)
        }

        evidence = []

        for aid in ids:
            source = sources.get(aid)
            if not isinstance(source, dict):
                raise ValueError("REFUSE: missing accepted attachment")

            scan = source.get("clamav_scan") or {}

            if (
                source.get("state") != "quarantined"
                or source.get("safe_to_parse") is not False
                or source.get("safe_to_execute") is not False
                or scan.get("result") != "NO_DETECTION"
                or scan.get("source_sha256") != source.get("sha256")
                or scan.get("scanner_copy_sha256")
                   != source.get("sha256")
            ):
                raise ValueError("REFUSE: invalid quarantine/scan evidence")

            # Original DIO verifier checks the held manifest,
            # physical bytes, path confinement, size and SHA-256.
            verify_accepted_batch_source(state_root, source)

            evidence.append({
                "attachment_id": aid,
                "sha256": source["sha256"],
                "scan_result": "NO_DETECTION",
                "scan_ended_at": scan.get("scan_ended_at"),
            })

        receipt = {
            "schema": SCHEMA,
            "case_id": case_id,
            "order_id": order["order_id"],
            "quote_truth_sha256": order["quote_truth_sha256"],
            "source_attachment_ids": ids,
            "source_evidence": evidence,
            "expected_document_count": expected,
            "received_document_count": len(ids),
            "verified_page_count": verified_page_count,
            "page_cap": cap,
            "operator": operator,
            "reviewed_at": datetime.now(timezone.utc).isoformat(),
            "evidence_note": evidence_note,
            "custody_state": "PARTIAL_CUSTODY_REVIEWED",
            "processing_authority_created": False,
            "release_authority_created": False,
            "external_effects": False,
        }
        receipt["receipt_sha256"] = digest(receipt)

        validate_receipt(case, receipt)

        # Preserve the original 12-document batch's state.
        # This review must NOT set custody_review_approved=True.
        batch["partial_custody_review"] = deepcopy(receipt)
        order["batch_intake"] = batch

        updated = update_case(
            state_root,
            case,
            patch={"final_order": order},
            evidence_ref=(
                f"partial_batch_custody:{receipt['receipt_sha256']}"
            ),
        )

        return {
            "case": updated,
            "receipt": receipt,
            "production_authorized": False,
            "release_authorized": False,
        }
