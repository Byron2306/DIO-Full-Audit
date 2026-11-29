"""Read-only canonical pricing and measured-workload reconciliation.

This is evidence aggregation, not repricing or work authorization.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

from presence_core.customer_cases import load_case
from presence_core.customer_batch_intake import verify_accepted_batch_source
from presence_core.fulfilment_contract import (
    _canonical_scope,
    _canonical_quote,
)
from products.commercial_pricing_registry import (
    build_commercial_pricing_registry,
)


def _hash(value):
    return hashlib.sha256(
        json.dumps(
            value, sort_keys=True, separators=(",", ":")
        ).encode("utf-8")
    ).hexdigest()


def reconcile(
    dio_root: Path,
    state_root: Path,
    case_id: str,
    inspection_path: Path,
) -> dict:
    dio_root = Path(dio_root).resolve()
    state_root = Path(state_root).resolve()

    case = load_case(state_root, case_id)
    if not isinstance(case, dict):
        raise ValueError("REFUSE: canonical customer case missing")

    scope = _canonical_scope(case)
    quote = _canonical_quote(case, scope)

    registry = build_commercial_pricing_registry(dio_root)
    if registry.get("schema") != "dio.commercial_pricing_registry.v1":
        raise ValueError("REFUSE: canonical pricing registry invalid")

    matching = [
        row for row in registry.get("products", [])
        if isinstance(row, dict)
        and row.get("product_name") == case.get("product_id")
    ]

    # Some registry versions use a different product-name field.
    if not matching:
        matching = [
            row for row in registry.get("products", [])
            if isinstance(row, dict)
            and (
                row.get("name") == case.get("product_id")
                or row.get("canonical_name") == case.get("product_id")
            )
        ]

    if len(matching) != 1:
        raise ValueError(
            "REFUSE: canonical pricing product not uniquely resolved"
        )

    product = matching[0]
    order = case.get("final_order") or {}
    batch = order.get("batch_intake") or {}
    commercial = case.get("commercial") or {}

    if (
        order.get("accepted_quote_id") != quote.get("quote_id")
        or order.get("quote_truth_sha256")
           != quote.get("quote_truth_sha256")
        or not (commercial.get("customer_acceptance") or {}).get(
            "accepted_at"
        )
    ):
        raise ValueError("REFUSE: accepted quotation mismatch")

    inspection = json.loads(
        Path(inspection_path).read_text(encoding="utf-8")
    )
    basis = dict(inspection)
    claimed = basis.pop("receipt_sha256", None)

    if claimed != _hash(basis):
        raise ValueError("REFUSE: inspection receipt hash mismatch")

    ids = list(batch.get("source_attachment_ids") or [])
    rows = inspection.get("source_documents")

    if (
        inspection.get("schema")
           != "dio.partial_batch_page_inspection.v1"
        or inspection.get("case_id") != case_id
        or inspection.get("order_id") != order.get("order_id")
        or not isinstance(rows, list)
        or len(ids) == 0
        or len(ids) != len(set(ids))
        or len(rows) != len(ids)
        or [r.get("attachment_id") for r in rows] != ids
        or inspection.get("source_document_count") != len(ids)
        or inspection.get("accepted_order_document_count")
           != batch.get("expected_document_count")
        or inspection.get("accepted_page_cap")
           != batch.get("page_cap")
        or inspection.get("processing_authorized") is not False
        or inspection.get("external_release") != "REFUSE"
    ):
        raise ValueError("REFUSE: inspection and customer order mismatch")

    sources = {
        row.get("attachment_id"): row
        for row in case.get("attachments") or []
        if isinstance(row, dict)
    }

    total_pages = 0
    for index, evidence in enumerate(rows, 1):
        source = sources.get(evidence["attachment_id"])
        pages = evidence.get("rendered_pages")

        if (
            not isinstance(source, dict)
            or evidence.get("document_index") != index
            or evidence.get("source_sha256") != source.get("sha256")
            or evidence.get("inspection") != "ISOLATED_RENDER_PASS"
            or type(pages) is not int
            or pages < 1
            or source.get("state") != "quarantined"
            or source.get("safe_to_parse") is not False
            or source.get("safe_to_execute") is not False
        ):
            raise ValueError("REFUSE: measured source identity changed")

        verify_accepted_batch_source(state_root, source)
        total_pages += pages

    cap = int(batch.get("page_cap") or 0)
    expected = int(batch.get("expected_document_count") or 0)

    if (
        total_pages != inspection.get("verified_rendered_pages")
        or cap <= 0
        or expected < len(ids)
        or inspection.get("within_page_cap") != (total_pages <= cap)
    ):
        raise ValueError("REFUSE: measured workload inconsistency")

    blockers = []
    if total_pages > cap:
        blockers.append("ACCEPTED_PAGE_CAP_EXCEEDED")
    if len(ids) < expected:
        blockers.append("ORDER_DOCUMENTS_OUTSTANDING")
    if not batch.get("partial_custody_review"):
        blockers.append("PARTIAL_CUSTODY_REVIEW_PENDING")

    result = {
        "schema": "dio.customer_workload_reconciliation.v1",
        "case_id": case_id,
        "order_id": order.get("order_id"),
        "pricing_registry_schema": registry["schema"],
        "canonical_product": case["product_id"],
        "accepted_quote_id": quote["quote_id"],
        "accepted_quote_sha256": quote["quote_truth_sha256"],
        "invoice_id": commercial.get("invoice_id"),
        "invoice_total_minor": commercial.get("invoice_total_minor"),
        "invoice_currency": quote.get("currency"),
        "inspection_receipt_sha256": claimed,
        "source_sha256": [
            row["source_sha256"] for row in rows
        ],
        "documents_received": len(ids),
        "documents_expected": expected,
        "documents_outstanding": expected - len(ids),
        "measured_pages": total_pages,
        "accepted_page_cap": cap,
        "within_accepted_page_cap": total_pages <= cap,
        "blockers": blockers,
        "reprice_accepted_order": False,
        "production_authorized": False,
        "external_release": "REFUSE",
        "authority_created": False,
    }
    result["receipt_sha256"] = _hash(result)
    return result
