from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from copy import deepcopy
from pathlib import Path
from typing import Any

from products.commercial_pricing_registry import (
    build_commercial_pricing_registry,
    canonical_product_name,
)

from .customer_cases import load_case, update_case, serialized_case_write
from .journey_core import transition_case


INTAKE_REQUIREMENT_SCHEMA = "dio.intake_requirement.v1"
SCOPE_RECEIPT_SCHEMA = "dio.scope_receipt.v1"
QUOTE_REQUEST_SCHEMA = "dio.quote_request.v1"
QUOTE_RESULT_SCHEMA = "dio.quote_result.v1"
CANONICAL_QUOTE_SCHEMA = "dio.customer_quote.v2"


def _canonical_hash(value: dict[str, Any]) -> str:
    payload = json.dumps(
        value,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=True,
    ).encode("utf-8")
    return hashlib.sha256(payload).hexdigest()


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _product(dio_root: Path, product_ref: str | None) -> dict[str, Any]:
    root = Path(dio_root)
    canonical = canonical_product_name(root, product_ref)
    if canonical is None:
        raise ValueError("product is not an exact 68-product commercial reference")

    registry = build_commercial_pricing_registry(root)
    row = next(
        (
            product
            for product in registry.get("products") or []
            if str(product.get("name") or "") == canonical
        ),
        None,
    )
    if row is None:
        raise ValueError("canonical product is missing from commercial pricing registry")
    return deepcopy(row)


def _field_definitions(product: dict[str, Any]) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    required = [
        {
            "field_id": "requested_outcome",
            "kind": "text",
            "required": True,
            "source": "customer_or_operator",
            "inference_allowed": False,
        },
        {
            "field_id": "buyer_class",
            "kind": "enum",
            "required": True,
            "allowed_values": list(product.get("buyer_classes") or []),
            "labels": list(product.get("buyer_class_labels") or []),
            "source": "customer_or_operator",
            "inference_allowed": False,
        },
        {
            "field_id": "scope_quantity",
            "kind": "integer",
            "required": True,
            "minimum": 1,
            "semantic_unit": product.get("primary_scope_unit"),
            "source": "customer_or_operator_or_verified_artifact",
            "inference_allowed": False,
        },
    ]

    optional = [
        {
            "field_id": f"scope_dimension__{unit}",
            "kind": "scope_dimension",
            "required": False,
            "semantic_unit": unit,
            "source": "customer_or_operator_or_verified_artifact",
            "inference_allowed": False,
        }
        for unit in product.get("secondary_scope_units") or []
    ]
    return required, optional


def _valid_requested_outcome(value: Any) -> bool:
    return isinstance(value, str) and bool(value.strip())


def _valid_scope_quantity(value: Any) -> bool:
    if isinstance(value, bool):
        return False
    try:
        return int(value) >= 1 and str(value).strip() != ""
    except (TypeError, ValueError):
        return False


def build_intake_requirement(
    dio_root: Path,
    product_ref: str | None,
    *,
    provided_inputs: dict[str, Any] | None = None,
) -> dict[str, Any]:
    product = _product(Path(dio_root), product_ref)
    required, optional = _field_definitions(product)
    provided = deepcopy(provided_inputs or {})

    invalid: list[str] = []
    missing: list[str] = []

    requested_outcome = provided.get("requested_outcome")
    if "requested_outcome" not in provided:
        missing.append("requested_outcome")
    elif not _valid_requested_outcome(requested_outcome):
        invalid.append("requested_outcome")

    buyer_class = str(provided.get("buyer_class") or "").strip()
    if "buyer_class" not in provided:
        missing.append("buyer_class")
    elif buyer_class not in set(product.get("buyer_classes") or []):
        invalid.append("buyer_class")

    if "scope_quantity" not in provided:
        missing.append("scope_quantity")
    elif not _valid_scope_quantity(provided.get("scope_quantity")):
        invalid.append("scope_quantity")

    requirement = {
        "schema": INTAKE_REQUIREMENT_SCHEMA,
        "product_id": product.get("product_id"),
        "product_name": product.get("name"),
        "required_inputs": required,
        "optional_inputs": optional,
        "accepted_input_classes": [
            "conversation_fact",
            "document",
            "structured_record",
            "url_reference",
        ],
        "provided_input_ids": sorted(
            field_id
            for field_id in provided
            if field_id in {row["field_id"] for row in required + optional}
        ),
        "missing_input_ids": missing,
        "invalid_input_ids": invalid,
        "scope": {
            "primary_unit": product.get("primary_scope_unit"),
            "secondary_units": list(product.get("secondary_scope_units") or []),
            "sufficient_when": [
                "requested_outcome_nonempty",
                "buyer_class_supported",
                "scope_quantity_positive_integer",
            ],
        },
        "pricing": {
            "model": product.get("pricing_model"),
            "reference_band_zar": deepcopy(product.get("reference_band_zar") or {}),
            "pricing_state": product.get("pricing_state"),
            "commercial_validation": product.get("commercial_validation"),
        },
        "quote_policy": {
            "mode": (product.get("quote_authority") or {}).get("mode"),
            "autonomous_ceiling_zar": (product.get("quote_authority") or {}).get(
                "autonomous_ceiling_zar"
            ),
            "invoice_issue_authority": False,
            "external_send_authority": False,
        },
        "scope_sufficient": not missing and not invalid,
        "authority_created": False,
        "external_effects": False,
    }
    requirement["requirement_sha256"] = _canonical_hash(requirement)
    return requirement


def open_intake(
    dio_root: Path,
    state_root: Path,
    case_id: str,
) -> dict[str, Any]:
    state_root = Path(state_root)
    case = load_case(state_root, str(case_id))
    if case is None:
        raise ValueError(f"customer case not found: {case_id}")

    product_ref = str(case.get("product_id") or "").strip()
    if not product_ref:
        raise ValueError("customer case must select a product before intake")

    current = str(case.get("stage") or "NEW_LEAD")
    if current in {"NEW_LEAD", "QUALIFIED"}:
        case = transition_case(
            state_root,
            str(case_id),
            "INTAKE_OPEN",
            evidence_ref="journey_core:intake_opened",
        )
    elif current not in {"INTAKE_OPEN", "FILES_RECEIVED_QUARANTINED"}:
        raise ValueError(f"intake cannot open from customer journey stage: {current}")

    provided = deepcopy((case.get("intake") or {}).get("provided_inputs") or {})
    requirement = build_intake_requirement(
        Path(dio_root),
        product_ref,
        provided_inputs=provided,
    )
    canonical_name = str(requirement["product_name"])

    update_case(
        state_root,
        case,
        patch={
            "product_id": canonical_name,
            "intake": {
                "schema": "dio.case_intake.v1",
                "product_name": canonical_name,
                "provided_inputs": provided,
                "input_evidence": deepcopy(
                    (case.get("intake") or {}).get("input_evidence") or {}
                ),
                "requirement": requirement,
            },
        },
        evidence_ref="journey_core:intake_requirement",
    )
    return requirement


def record_intake_inputs(
    dio_root: Path,
    state_root: Path,
    case_id: str,
    inputs: dict[str, Any],
    *,
    evidence_ref: str | None = None,
) -> dict[str, Any]:
    state_root = Path(state_root)
    case = load_case(state_root, str(case_id))
    if case is None:
        raise ValueError(f"customer case not found: {case_id}")
    if str(case.get("stage") or "") not in {"INTAKE_OPEN", "FILES_RECEIVED_QUARANTINED"}:
        raise ValueError("typed intake input requires an open or quarantined-file intake")
    if not isinstance(inputs, dict) or not inputs:
        raise ValueError("typed intake inputs are required")

    product_ref = str(case.get("product_id") or "").strip()
    base_requirement = build_intake_requirement(Path(dio_root), product_ref)
    allowed = {
        row["field_id"]
        for row in base_requirement["required_inputs"] + base_requirement["optional_inputs"]
    }

    unknown = sorted(set(inputs) - allowed)
    if unknown:
        raise ValueError("unknown intake field: " + ", ".join(unknown))

    product = _product(Path(dio_root), product_ref)
    for field_id, value in inputs.items():
        if field_id == "requested_outcome" and not _valid_requested_outcome(value):
            raise ValueError("requested_outcome must be non-empty typed text")
        if field_id == "buyer_class":
            buyer_class = str(value or "").strip()
            if buyer_class not in set(product.get("buyer_classes") or []):
                raise ValueError("buyer_class is not supported by the selected product")
        if field_id == "scope_quantity" and not _valid_scope_quantity(value):
            raise ValueError("scope_quantity must be an integer >= 1")

    intake = deepcopy(case.get("intake") or {})
    provided = deepcopy(intake.get("provided_inputs") or {})
    evidence = deepcopy(intake.get("input_evidence") or {})

    for field_id, value in inputs.items():
        if field_id == "scope_quantity":
            value = int(value)
        elif field_id in {"requested_outcome", "buyer_class"}:
            value = str(value).strip()
        provided[field_id] = deepcopy(value)
        evidence[field_id] = evidence_ref

    requirement = build_intake_requirement(
        Path(dio_root),
        product_ref,
        provided_inputs=provided,
    )

    updated = update_case(
        state_root,
        case,
        patch={
            "intake": {
                "schema": "dio.case_intake.v1",
                "product_name": requirement["product_name"],
                "provided_inputs": provided,
                "input_evidence": evidence,
                "requirement": requirement,
            }
        },
        evidence_ref=evidence_ref,
    )
    return updated


def assess_scope(
    dio_root: Path,
    state_root: Path,
    case_id: str,
) -> dict[str, Any]:
    state_root = Path(state_root)
    case = load_case(state_root, str(case_id))
    if case is None:
        raise ValueError(f"customer case not found: {case_id}")
    if str(case.get("stage") or "") not in {"INTAKE_OPEN", "FILES_RECEIVED_QUARANTINED", "SCOPE_ASSESSED"}:
        raise ValueError("scope assessment requires an open intake or quarantined-file case")

    product_ref = str(case.get("product_id") or "").strip()
    provided = deepcopy((case.get("intake") or {}).get("provided_inputs") or {})
    requirement = build_intake_requirement(
        Path(dio_root),
        product_ref,
        provided_inputs=provided,
    )
    product = _product(Path(dio_root), product_ref)

    receipt = {
        "schema": SCOPE_RECEIPT_SCHEMA,
        "case_id": str(case_id),
        "product_id": product.get("product_id"),
        "product_name": product.get("name"),
        "state": "SUFFICIENT" if requirement["scope_sufficient"] else "INCOMPLETE",
        "missing_input_ids": list(requirement["missing_input_ids"]),
        "invalid_input_ids": list(requirement["invalid_input_ids"]),
        "primary_scope_unit": product.get("primary_scope_unit"),
        "scope_quantity": (
            int(provided["scope_quantity"])
            if _valid_scope_quantity(provided.get("scope_quantity"))
            else None
        ),
        "buyer_class": str(provided.get("buyer_class") or "").strip() or None,
        "requested_outcome": (
            str(provided.get("requested_outcome") or "").strip() or None
        ),
        "requirement_sha256": requirement["requirement_sha256"],
        "authority_created": False,
        "external_effects": False,
    }
    receipt["scope_receipt_sha256"] = _canonical_hash(receipt)

    if receipt["state"] != "SUFFICIENT":
        update_case(
            state_root,
            case,
            patch={
                "intake": {"requirement": requirement},
                "scope_receipt": receipt,
            },
            evidence_ref="journey_core:scope_incomplete",
        )
        return receipt

    if str(case.get("stage") or "") in {"INTAKE_OPEN", "FILES_RECEIVED_QUARANTINED"}:
        case = transition_case(
            state_root,
            str(case_id),
            "SCOPE_ASSESSED",
            evidence_ref=f"scope_receipt:{receipt['scope_receipt_sha256']}",
        )

    secondary = {
        row["field_id"]: deepcopy(provided[row["field_id"]])
        for row in requirement["optional_inputs"]
        if row["field_id"] in provided
    }
    update_case(
        state_root,
        case,
        patch={
            "requested_outcome": receipt["requested_outcome"],
            "scope": {
                "primary_scope_unit": receipt["primary_scope_unit"],
                "quantity": receipt["scope_quantity"],
                "buyer_class": receipt["buyer_class"],
                "secondary_dimensions": secondary,
                "scope_receipt_sha256": receipt["scope_receipt_sha256"],
            },
            "commercial": {
                "buyer_class": receipt["buyer_class"],
                "pricing_mode": product.get("pricing_model"),
            },
            "intake": {"requirement": requirement},
            "scope_receipt": receipt,
        },
        evidence_ref=f"scope_receipt:{receipt['scope_receipt_sha256']}",
    )
    return receipt


def _quote_request(case: dict[str, Any], product: dict[str, Any], receipt: dict[str, Any]) -> dict[str, Any]:
    attachments = [
        {
            "attachment_id": str(row.get("attachment_id") or ""),
            "file_name": str(row.get("original_file_name") or ""),
            "sha256": str(row.get("sha256") or ""),
            "state": str(row.get("state") or "quarantined"),
        }
        for row in case.get("attachments") or []
        if isinstance(row, dict)
    ]
    request = {
        "schema": QUOTE_REQUEST_SCHEMA,
        "case_id": case.get("case_id"),
        "product_id": product.get("product_id"),
        "product_name": product.get("name"),
        "buyer_class": receipt.get("buyer_class"),
        "scope_receipt_sha256": receipt.get("scope_receipt_sha256"),
        "primary_scope_unit": receipt.get("primary_scope_unit"),
        "scope_quantity": receipt.get("scope_quantity"),
        "requested_outcome": receipt.get("requested_outcome"),
        "scope_dimensions": deepcopy(
            (case.get("scope") or {}).get("secondary_dimensions") or {}
        ),
        "source_attachments": attachments,
        "pricing_model": product.get("pricing_model"),
        "quote_authority_mode": (product.get("quote_authority") or {}).get("mode"),
        "authority_created": False,
        "external_effects": False,
    }
    request["quote_request_sha256"] = _canonical_hash(request)
    request["quote_request_id"] = f"QREQ-{request['quote_request_sha256'][:20].upper()}"
    return request


def operator_quote_amount_bounds(
    case: dict[str, Any],
    product: dict[str, Any],
    request: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Scale governed per-unit pricing bands using customer-stated secondary units."""
    band = deepcopy(product.get("reference_band_zar") or {})
    unit_min = int(band.get("min") or 0)
    unit_max = int(band.get("max") or 0)
    if unit_min < 1 or unit_max < unit_min:
        raise ValueError("operator quote requires a valid governed reference band")
    model = str((request or {}).get("pricing_model") or product.get("pricing_model") or "").casefold()
    unit = "job"
    quantity = 1
    if model in {"per_document", "per_page", "per_unit"}:
        unit = {"per_document": "document", "per_page": "page", "per_unit": str(product.get("primary_scope_unit") or "unit")}[model]
        dimensions = (request or {}).get("scope_dimensions") or (case.get("scope") or {}).get("secondary_dimensions") or {}
        raw_quantity = None
        for key in (unit, f"{unit}s", "report", "reports", "document", "documents"):
            if dimensions.get(key) not in (None, ""):
                raw_quantity = dimensions[key]
                break
        if raw_quantity is None:
            accepted_units = {unit, f"{unit}s"}
            if unit == "document":
                accepted_units.update({"report", "reports", "docx", "word_document", "word_documents"})
            for observation in ((case.get("scope") or {}).get("customer_stated") or {}).get("observations") or []:
                for row in observation.get("quantities") or []:
                    if isinstance(row, dict) and str(row.get("unit") or "").casefold() in accepted_units:
                        raw_quantity = row.get("value")
                        break
                if raw_quantity is not None:
                    break
        if raw_quantity is None and unit == str((case.get("scope_receipt") or {}).get("primary_scope_unit") or "").casefold():
            raw_quantity = (case.get("scope_receipt") or {}).get("scope_quantity")
        if isinstance(raw_quantity, bool):
            raise ValueError(f"operator quote requires a customer-stated {unit} count")
        try:
            quantity = int(raw_quantity)
        except (TypeError, ValueError) as exc:
            raise ValueError(f"operator quote requires a customer-stated {unit} count") from exc
        if quantity < 1:
            raise ValueError(f"operator quote requires a positive customer-stated {unit} count")
    return {
        "pricing_model": model,
        "unit": unit,
        "unit_quantity": quantity,
        "unit_reference_band_zar": {"min": unit_min, "max": unit_max},
        "total_reference_band_zar": {"min": unit_min * quantity, "max": unit_max * quantity},
        "basis": "GOVERNED_UNIT_REFERENCE_MULTIPLIED_BY_CUSTOMER_STATED_UNIT_COUNT",
        "authority_created": False,
        "external_effects": False,
    }


def _pricing_reference(product: dict[str, Any], buyer_class: str) -> dict[str, Any]:
    tier = next(
        (
            row
            for row in product.get("commercial_tiers") or []
            if buyer_class in set(row.get("eligible_buyer_classes") or [])
        ),
        None,
    )
    if tier is None or tier.get("reference_amount_zar") is None:
        raise ValueError("selected buyer class has no governed commercial tier reference")

    return {
        "tier_id": tier.get("tier_id"),
        "amount_zar": int(tier["reference_amount_zar"]),
        "currency": "ZAR",
        "pricing_truth": tier.get("pricing_truth") or "GOVERNED_REFERENCE_POINT",
        "commercial_validation": product.get("commercial_validation") or "UNPROVED",
        "customers_will_pay": product.get("customers_will_pay") or "UNPROVED",
        "customer_presentable": False,
        "source": "products.commercial_pricing_registry.v1",
        "authority_created": False,
        "external_effects": False,
    }


def prepare_quote(
    dio_root: Path,
    state_root: Path,
    case_id: str,
) -> dict[str, Any]:
    state_root = Path(state_root)
    case = load_case(state_root, str(case_id))
    if case is None:
        raise ValueError(f"customer case not found: {case_id}")

    receipt = deepcopy(case.get("scope_receipt") or {})
    if receipt.get("schema") != SCOPE_RECEIPT_SCHEMA or receipt.get("state") != "SUFFICIENT":
        raise ValueError("scope receipt is not sufficient")
    if str(case.get("stage") or "") != "SCOPE_ASSESSED":
        raise ValueError("quote preparation requires SCOPE_ASSESSED stage")

    product = _product(Path(dio_root), str(case.get("product_id") or ""))
    buyer_class = str(receipt.get("buyer_class") or "").strip()
    request = _quote_request(case, product, receipt)
    pricing_reference = _pricing_reference(product, buyer_class)
    quote_policy = deepcopy(product.get("quote_authority") or {})
    amount = int(pricing_reference["amount_zar"])
    ceiling = int(quote_policy.get("autonomous_ceiling_zar") or 0)
    mode = str(quote_policy.get("mode") or "operator_review")

    # Document Studio Edit is scoped in pages while its current pricing rule is
    # per-document and commercially unvalidated. Do not turn a tier reference
    # into an automatic 12-report quote; route the sample and bounded scope to
    # an operator for a reviewed amount.
    if product.get("name") == "Document Studio Edit":
        mode = "operator_review"

    if mode != "bounded_estimate" or ceiling < 1 or amount > ceiling:
        reason = (
            "quote_authority_requires_operator_review"
            if mode != "bounded_estimate"
            else "quote_amount_exceeds_autonomous_ceiling"
        )
        result = {
            "schema": QUOTE_RESULT_SCHEMA,
            "decision": "NEEDS_YOU",
            "reason": reason,
            "case_id": str(case_id),
            "product_id": product.get("product_id"),
            "quote_request": request,
            "pricing_reference": pricing_reference,
            "quote": None,
            "authority_created": False,
            "external_effects": False,
        }
        result["quote_result_sha256"] = _canonical_hash(result)
        case = transition_case(
            state_root,
            str(case_id),
            "NEEDS_YOU",
            evidence_ref=f"quote_result:{result['quote_result_sha256']}",
        )
        case = update_case(
            state_root,
            case,
            patch={
                "commercial": {
                    "quote_request": request,
                    "quote_result": result,
                    "recommended_amount_zar": amount,
                    "governed_reference_band_zar": deepcopy(
                        product.get("reference_band_zar") or {}
                    ),
                    "quote_state": "needs_operator_review",
                    "operator_review_required": True,
                    "quote_issue_authority": False,
                    "currency": "ZAR",
                }
            },
            evidence_ref=f"quote_result:{result['quote_result_sha256']}",
        )
        # NEEDS_YOU must be actionable in the operator queue, not only a stage
        # label visible to the customer. The case remains the source of truth.
        from .state import create_needs_you
        conversation_ids = list(case.get("conversation_ids") or [])
        needs = create_needs_you(
            state_root,
            reason="customer_quote_review",
            conversation_id=str(conversation_ids[-1] if conversation_ids else case_id),
            product=str(product.get("name") or "") or None,
            summary=(
                f"Review quote request {request['quote_request_id']} for "
                f"{product.get('name')} · governed reference R{amount:,} · "
                f"case {case_id}. Review the attached sample and page-bounded scope, "
                "then confirm or decline pricing before any invoice or checkout."
            ),
        )
        needs_ids = list(case.get("needs_you_ids") or [])
        if needs["needs_you_id"] not in needs_ids:
            needs_ids.append(needs["needs_you_id"])
        update_case(
            state_root,
            case,
            patch={"needs_you_ids": needs_ids,
                   "commercial": {"quote_review_needs_you_id": needs["needs_you_id"]}},
            evidence_ref=f"needs_you:{needs['needs_you_id']}",
        )
        return result

    quote_basis = {
        "case_id": str(case_id),
        "product_id": product.get("product_id"),
        "scope_receipt_sha256": receipt.get("scope_receipt_sha256"),
        "quote_request_sha256": request.get("quote_request_sha256"),
        "amount": amount,
        "currency": "ZAR",
        "tier_id": pricing_reference.get("tier_id"),
    }
    quote_basis_sha = _canonical_hash(quote_basis)
    quote = {
        "schema": CANONICAL_QUOTE_SCHEMA,
        "quote_id": f"QUOTE-{quote_basis_sha[:20].upper()}",
        "case_id": str(case_id),
        "product_id": product.get("product_id"),
        "product_name": product.get("name"),
        "scope_receipt_sha256": receipt.get("scope_receipt_sha256"),
        "quote_request_sha256": request.get("quote_request_sha256"),
        "buyer_class": buyer_class,
        "scope_quantity": receipt.get("scope_quantity"),
        "scope_unit": receipt.get("primary_scope_unit"),
        "amount": amount,
        "currency": "ZAR",
        "pricing_truth": pricing_reference["pricing_truth"],
        "commercial_validation": pricing_reference["commercial_validation"],
        "customers_will_pay": pricing_reference["customers_will_pay"],
        "quote_authority_mode": mode,
        "presentation_authority": True,
        "invoice_issue_authority": False,
        "external_send_authority": False,
        "payment_collection_authority": False,
        "fulfilment_authority_created": False,
        "release_authority_created": False,
        "authority_created": False,
        "external_effects": False,
    }
    quote["quote_truth_sha256"] = _canonical_hash(quote)

    pricing_reference["customer_presentable"] = True
    result = {
        "schema": QUOTE_RESULT_SCHEMA,
        "decision": "ALLOW_PRESENTATION",
        "reason": "bounded_estimate_policy_satisfied",
        "case_id": str(case_id),
        "product_id": product.get("product_id"),
        "quote_request": request,
        "pricing_reference": pricing_reference,
        "quote": quote,
        "authority_created": False,
        "external_effects": False,
    }
    result["quote_result_sha256"] = _canonical_hash(result)

    case = transition_case(
        state_root,
        str(case_id),
        "QUOTE_READY",
        evidence_ref=f"quote:{quote['quote_id']}",
    )
    update_case(
        state_root,
        case,
        patch={
            "commercial": {
                "quote_request": request,
                "quote_result": result,
                "quote_id": quote["quote_id"],
                "quote_state": "ready_for_presentation",
                "quote_recommendation": amount,
                "recommended_amount_zar": amount,
                "governed_reference_band_zar": deepcopy(
                    product.get("reference_band_zar") or {}
                ),
                "quote_issue_authority": True,
                "operator_review_required": False,
                "currency": "ZAR",
                "amount": amount,
            }
        },
        evidence_ref=f"quote:{quote['quote_id']}",
    )
    return result


def approve_operator_review_quote(
    dio_root: Path,
    state_root: Path,
    case_id: str,
    *,
    approved_by: str,
    approved_amount_zar: int,
    evidence_ref: str,
    operator_terms: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Resume a canonical operator-review quote without granting downstream authority."""

    state_root = Path(state_root)
    case = load_case(state_root, str(case_id))
    if case is None:
        raise ValueError(f"customer case not found: {case_id}")
    if str(case.get("stage") or "") != "NEEDS_YOU":
        raise ValueError("operator quote approval requires NEEDS_YOU stage")

    approved_by = str(approved_by or "").strip()
    evidence_ref = str(evidence_ref or "").strip()
    if not approved_by:
        raise ValueError("approved_by is required")
    if not evidence_ref:
        raise ValueError("operator quote approval evidence_ref is required")
    terms_supplied = operator_terms is not None
    terms = deepcopy(operator_terms or {})
    payment_terms_days = terms.get("payment_terms_days")
    if terms_supplied and payment_terms_days is not None:
        if isinstance(payment_terms_days, bool):
            raise ValueError("operator quote payment terms must be an explicit number of calendar days")
        try:
            payment_terms_days = int(payment_terms_days)
        except (TypeError, ValueError) as exc:
            raise ValueError("operator quote payment terms must be an explicit number of calendar days") from exc
        if payment_terms_days < 1 or payment_terms_days > 90:
            raise ValueError("operator quote payment terms must be between 1 and 90 calendar days")
        terms["payment_terms_days"] = payment_terms_days
    for key in ("scope_summary", "delivery_schedule", "valid_until"):
        terms[key] = str(terms.get(key) or "").strip()
    for key in ("included_services", "exclusions", "assumptions"):
        value = terms.get(key) or []
        terms[key] = [str(item).strip() for item in value if str(item).strip()] if isinstance(value, list) else [item.strip() for item in str(value).splitlines() if item.strip()]
    if terms_supplied and any(not terms[key] for key in ("scope_summary", "delivery_schedule", "valid_until")):
        raise ValueError("operator quote terms require scope summary, delivery schedule, and validity date")
    if terms_supplied:
        try:
            validity_date = datetime.fromisoformat(terms["valid_until"]).date()
        except ValueError as exc:
            raise ValueError("operator quote validity date must be an ISO date") from exc
        if validity_date <= datetime.now(timezone.utc).date():
            raise ValueError("operator quote validity date must be in the future")
    if terms_supplied and not terms["included_services"]:
        raise ValueError("operator quote must list included services")
    if isinstance(approved_amount_zar, bool):
        raise ValueError("approved_amount_zar must be a positive integer")
    try:
        amount = int(approved_amount_zar)
    except (TypeError, ValueError) as exc:
        raise ValueError("approved_amount_zar must be a positive integer") from exc
    if amount < 1:
        raise ValueError("approved_amount_zar must be a positive integer")

    commercial = deepcopy(case.get("commercial") or {})
    pending = deepcopy(commercial.get("quote_result") or {})
    if (
        pending.get("schema") != QUOTE_RESULT_SCHEMA
        or pending.get("decision") != "NEEDS_YOU"
        or pending.get("quote") is not None
    ):
        raise ValueError("canonical operator-review quote request is required")

    request = deepcopy(pending.get("quote_request") or {})
    if request.get("schema") != QUOTE_REQUEST_SCHEMA:
        raise ValueError("canonical quote request is required")
    request_hash = str(request.get("quote_request_sha256") or "")
    request_basis = deepcopy(request)
    request_basis.pop("quote_request_id", None)
    request_basis.pop("quote_request_sha256", None)
    if not request_hash or _canonical_hash(request_basis) != request_hash:
        raise ValueError("canonical quote request hash mismatch")
    if str(request.get("case_id") or "") != str(case_id):
        raise ValueError("quote request case lineage mismatch")

    receipt = deepcopy(case.get("scope_receipt") or {})
    if (
        receipt.get("schema") != SCOPE_RECEIPT_SCHEMA
        or receipt.get("state") != "SUFFICIENT"
        or str(receipt.get("scope_receipt_sha256") or "")
        != str(request.get("scope_receipt_sha256") or "")
    ):
        raise ValueError("canonical sufficient scope truth is required")

    product = _product(Path(dio_root), str(case.get("product_id") or ""))
    if str(request.get("product_id") or "") != str(product.get("product_id") or ""):
        raise ValueError("quote request product lineage mismatch")

    mode = str((product.get("quote_authority") or {}).get("mode") or "")
    pending_reason = str(pending.get("reason") or "")
    if mode != "operator_review" and pending_reason not in {
        "quote_amount_exceeds_autonomous_ceiling",
        "document_sample_and_unit_price_review_required",
    } and not (product.get("name") == "Document Studio Edit" and pending_reason == "quote_authority_requires_operator_review"):
        raise ValueError("quote request does not require operator approval")

    pricing_reference = deepcopy(pending.get("pricing_reference") or {})
    if not pricing_reference or pricing_reference.get("currency") != "ZAR":
        raise ValueError("governed ZAR pricing reference is required")
    governed_reference = int(pricing_reference.get("amount_zar") or 0)
    if governed_reference < 1:
        raise ValueError("governed pricing reference amount is required")

    band = deepcopy(product.get("reference_band_zar") or {})
    amount_bounds = operator_quote_amount_bounds(case, product, request)
    total_band = amount_bounds["total_reference_band_zar"]
    band_min = int(total_band.get("min") or 0)
    band_max = int(total_band.get("max") or 0)
    if band_min > 0 and band_max >= band_min:
        if amount < band_min or amount > band_max:
            raise ValueError(
                "operator-approved total quote amount is outside the governed total band "
                f"ZAR {band_min}–{band_max} for {amount_bounds['unit_quantity']} {amount_bounds['unit']}(s)"
            )
    elif amount != governed_reference:
        raise ValueError("operator-approved quote amount must equal governed reference amount")

    operator_approval = {
        "approved_by": approved_by,
        "evidence_ref": evidence_ref,
        "approved_amount_zar": amount,
        "governed_reference_amount_zar": governed_reference,
        "reference_band_zar": band,
        "amount_bounds": amount_bounds,
        "customer_stated_pricing_dimensions": amount_bounds,
        "operator_terms_sha256": _canonical_hash(terms),
    }
    operator_approval["approval_sha256"] = _canonical_hash(operator_approval)

    quote_basis = {
        "case_id": str(case_id),
        "product_id": product.get("product_id"),
        "scope_receipt_sha256": receipt.get("scope_receipt_sha256"),
        "quote_request_sha256": request_hash,
        "amount": amount,
        "currency": "ZAR",
        "tier_id": pricing_reference.get("tier_id"),
        "pricing_basis": amount_bounds,
        "operator_approval_sha256": operator_approval["approval_sha256"],
    }
    quote_basis_sha = _canonical_hash(quote_basis)
    quote = {
        "schema": CANONICAL_QUOTE_SCHEMA,
        "quote_id": f"QUOTE-{quote_basis_sha[:20].upper()}",
        "case_id": str(case_id),
        "product_id": product.get("product_id"),
        "product_name": product.get("name"),
        "scope_receipt_sha256": receipt.get("scope_receipt_sha256"),
        "quote_request_sha256": request_hash,
        "buyer_class": receipt.get("buyer_class"),
        "scope_quantity": receipt.get("scope_quantity"),
        "scope_unit": receipt.get("primary_scope_unit"),
        "amount": amount,
        "currency": "ZAR",
        "scope_summary": terms["scope_summary"],
        "included_services": terms["included_services"],
        "exclusions": terms["exclusions"],
        "assumptions": terms["assumptions"],
        "delivery_schedule": terms["delivery_schedule"],
        "valid_until": terms["valid_until"],
        "payment_terms_days": terms.get("payment_terms_days"),
        "pricing_basis": amount_bounds,
        "pricing_truth": pricing_reference.get("pricing_truth") or "GOVERNED_REFERENCE_POINT",
        "commercial_validation": pricing_reference.get("commercial_validation") or "UNPROVED",
        "customers_will_pay": pricing_reference.get("customers_will_pay") or "UNPROVED",
        "quote_authority_mode": "operator_review",
        "operator_approval": operator_approval,
        "presentation_authority": True,
        "invoice_issue_authority": False,
        "external_send_authority": False,
        "payment_collection_authority": False,
        "fulfilment_authority_created": False,
        "release_authority_created": False,
        "authority_created": False,
        "external_effects": False,
    }
    quote["quote_truth_sha256"] = _canonical_hash(quote)

    pricing_reference["customer_presentable"] = True
    pricing_reference["operator_approved_amount_zar"] = amount
    result = {
        "schema": QUOTE_RESULT_SCHEMA,
        "decision": "ALLOW_PRESENTATION",
        "reason": "operator_review_approved",
        "case_id": str(case_id),
        "product_id": product.get("product_id"),
        "quote_request": request,
        "pricing_reference": pricing_reference,
        "quote": quote,
        "operator_approval": operator_approval,
        "authority_created": False,
        "external_effects": False,
    }
    result["quote_result_sha256"] = _canonical_hash(result)

    resumed = transition_case(
        state_root,
        str(case_id),
        "QUOTE_READY",
        evidence_ref=f"operator-quote:{operator_approval['approval_sha256']}",
    )
    update_case(
        state_root,
        resumed,
        patch={
            "commercial": {
                "quote_request": request,
                "quote_result": result,
                "quote_id": quote["quote_id"],
                "quote_state": "ready_for_presentation",
                "quote_recommendation": amount,
                "recommended_amount_zar": governed_reference,
                "governed_reference_band_zar": band,
                "quote_issue_authority": True,
                "operator_review_required": False,
                "operator_quote_approval": operator_approval,
                "currency": "ZAR",
                "amount": amount,
            }
        },
        evidence_ref=f"quote:{quote['quote_id']}",
    )
    return result


@serialized_case_write
def record_customer_quote_acceptance(
    state_root: Path,
    case_id: str,
    *,
    quote_id: str,
    quote_truth_sha256: str,
    accepted_via: str,
) -> dict[str, Any]:
    """Record explicit acceptance of the exact presented quote as final order intake."""
    state_root = Path(state_root)
    case = load_case(state_root, str(case_id))
    if case is None:
        raise ValueError(f"customer case not found: {case_id}")
    if str(case.get("stage") or "") != "QUOTE_READY":
        raise ValueError("quote acceptance requires an issued, customer-presentable quote")
    commercial = deepcopy(case.get("commercial") or {})
    result = deepcopy(commercial.get("quote_result") or {})
    quote = deepcopy(result.get("quote") or {})
    exact_quote_id = str(quote.get("quote_id") or "")
    if (
        result.get("decision") != "ALLOW_PRESENTATION"
        or quote.get("presentation_authority") is not True
        or not exact_quote_id
    ):
        raise ValueError("no issued customer-presentable quote is available")
    if str(quote_id or "").strip() != exact_quote_id:
        raise ValueError("acceptance must reference the exact issued quote ID")
    expected_quote_hash = str(quote.get("quote_truth_sha256") or "")
    if not expected_quote_hash or _canonical_hash({key: value for key, value in quote.items() if key != "quote_truth_sha256"}) != expected_quote_hash:
        raise ValueError("issued quote hash integrity check failed")
    if str(quote_truth_sha256 or "").strip() != expected_quote_hash:
        raise ValueError("acceptance must reference the exact issued quote hash")
    if (commercial.get("customer_acceptance") or {}).get("accepted_at"):
        existing = deepcopy(case.get("final_order") or {})
        if existing.get("accepted_quote_id") != exact_quote_id:
            raise ValueError("a different quote has already been accepted for this case")
        return existing

    accepted_via = str(accepted_via or "").strip()
    if not accepted_via:
        raise ValueError("customer acceptance source is required")
    accepted_at = _utc_now()
    order_basis = {
        "case_id": str(case_id),
        "quote_id": exact_quote_id,
        "quote_truth_sha256": str(quote.get("quote_truth_sha256") or ""),
        "accepted_at": accepted_at,
        "accepted_via": accepted_via,
    }
    order_id = "ORD-" + _canonical_hash(order_basis)[:20].upper()
    receipt = deepcopy(case.get("scope_receipt") or {})
    final_order = {
        "schema": "dio.customer_final_order_intake.v1",
        "order_id": order_id,
        "case_id": str(case_id),
        "accepted_quote_id": exact_quote_id,
        "quote_truth_sha256": str(quote.get("quote_truth_sha256") or ""),
        "scope_receipt_sha256": str(receipt.get("scope_receipt_sha256") or ""),
        "requested_outcome": str(receipt.get("requested_outcome") or case.get("requested_outcome") or ""),
        "scope_quantity": receipt.get("scope_quantity"),
        "scope_unit": str(receipt.get("primary_scope_unit") or ""),
        "buyer_class": str(receipt.get("buyer_class") or ""),
        "source_attachment_ids": [str(row.get("attachment_id") or "") for row in case.get("attachments") or [] if isinstance(row, dict)],
        "accepted_at": accepted_at,
        "accepted_via": accepted_via,
        "state": "CUSTOMER_ACCEPTED_PENDING_INVOICE_AND_FULFILMENT_REVIEW",
        "invoice_issue_authority": False,
        "payment_collection_authority": False,
        "fulfilment_authority_created": False,
        "release_authority_created": False,
        "authority_created": False,
        "external_effects": False,
    }
    pricing_basis = quote.get("pricing_basis") or {}
    if case.get("product_id") == "Document Studio Edit" and pricing_basis.get("pricing_model") == "per_document":
        expected_documents = int(pricing_basis.get("unit_quantity") or 0)
        if expected_documents < 1:
            raise ValueError("accepted document quote lacks its document count")
        final_order["batch_intake"] = {
            "state": "AWAITING_CUSTOMER_FILES",
            "expected_document_count": expected_documents,
            "page_cap": int(receipt.get("scope_quantity") or 0),
            "source_attachment_ids": [],
            "verified_page_count": None,
            "custody_review_approved": False,
            "processing_authority_created": False,
            "authority_created": False,
        }
    order_ids = list(dict.fromkeys([*(case.get("order_ids") or []), order_id]))
    acceptance = {
        "state": "CUSTOMER_ACCEPTED_UNVERIFIED_IDENTITY",
        "quote_id": exact_quote_id,
        "accepted_at": accepted_at,
        "accepted_via": accepted_via,
        "order_id": order_id,
        "customer_identity_verified": False,
        "authority_created": False,
        "external_effects": False,
    }
    updated = update_case(
        state_root,
        case,
        patch={"commercial": {"customer_acceptance": acceptance}, "final_order": final_order, "order_ids": order_ids},
        evidence_ref=f"customer_quote_acceptance:{order_id}",
    )
    final_order["case_stage"] = str(updated.get("stage") or "")
    return final_order
