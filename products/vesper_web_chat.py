from __future__ import annotations

import base64
import hashlib
import json
import mimetypes
import os
import re
import secrets
import shutil
from contextlib import contextmanager
from functools import lru_cache
from pathlib import Path
from typing import Any

from portfolio_runtime import ROOT, load_portfolio
from products.attachment_intake import MAX_ATTACHMENTS, quarantine_attachments
from presence_core.config import state_path
from presence_core.local_ingress import LocalIngressLedger


SESSION_SCHEMA = "dio.vesper.web_chat.session.v1"
MESSAGE_RECEIPT_SCHEMA = "dio.vesper.web_chat.message_receipt.v1"
PROFESSIONAL_BINDING_SCHEMA = "dio.vesper.web_chat.professional_binding.v1"
DEFAULT_STATE_ROOT = state_path("vesper", "web_chat", dio_root=ROOT)
# Includes the bounded structured intake fields compiled into the customer
# message envelope (up to 3 x 1200 context chars plus semantic labels).
MAX_MESSAGE_CHARS = 20000
ROUTE_STOPWORDS = {
    "the", "and", "for", "with", "from", "this", "that", "into", "your", "their", "our", "you", "please",
    "need", "want", "help", "make", "give", "show", "review", "prepare", "build", "work", "ready", "human",
    "product", "studio", "proof", "dio", "one", "two", "all", "not", "but", "before", "after", "about",
}


class VesperWebChatError(RuntimeError):
    pass


class VesperWebChatValidationError(VesperWebChatError):
    """Input was refused before canonical processing began."""


def utc_now() -> str:
    from datetime import datetime, timezone

    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def _canonical(value: Any) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def _fingerprint(value: Any) -> str:
    return "sha256:" + hashlib.sha256(_canonical(value)).hexdigest()


def _sha(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _write_json(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    with temporary.open("w", encoding="utf-8") as stream:
        stream.write(json.dumps(value, indent=2, sort_keys=True, ensure_ascii=False) + "\n")
        stream.flush()
        os.fsync(stream.fileno())
    temporary.replace(path)


@contextmanager
def _session_lock(state_root: Path, conversation_id: str):
    """Serialize the complete session update across threads and local workers."""
    path = _session_path(state_root, conversation_id)
    if not path.is_file():
        raise VesperWebChatError("Vesper web-chat conversation was not found")
    from presence_core.state import file_lock
    with file_lock(path.parent / "MESSAGE.lock"):
        yield


def _presence_root(state_root: Path) -> Path:
    state_root = state_root.resolve()
    if state_root.name == "web_chat" and state_root.parent.name == "vesper":
        return state_root.parent.parent / "presence"
    # Explicit professional-packet/test sessions remain isolated from live state.
    return state_root / "presence"


def _process_web_turn(session: dict[str, Any], payload: dict[str, Any], *,
                      state_root: Path, quarantine_manifest: dict[str, Any] | None,
                      quarantine_root: Path, message_id: str,
                      trusted_voice_context: dict[str, Any] | None = None) -> tuple[dict[str, Any], dict[str, Any]]:
    from presence_core.config import load_config
    from presence_core.engine import process_envelope
    from presence_core.state import conversation_id as canonical_id
    from presence_core.customer_cases import find_case_for_conversation

    presence_root = _presence_root(state_root)
    cfg = load_config(ROOT / "config" / "presence.json")
    cfg["state_root"] = str(presence_root)
    cfg["event_log"] = str(presence_root.parent / "telemetry" / "dio_events.jsonl")
    cfg["lingua_state_root"] = str(presence_root.parent / "lingua")
    expected_id = canonical_id("webchat", session["conversation_id"])
    previous_id = session.get("canonical_conversation_id")
    if previous_id and previous_id != expected_id:
        raise VesperWebChatError("canonical identity changed; manual reconciliation required")

    quarantined = []
    clamav_by_sha256: dict[str, dict[str, Any]] = {}
    for row in (quarantine_manifest or {}).get("attachments", []):
        blob = Path(row["quarantine_path"]).resolve()
        if quarantine_root.resolve() not in blob.parents or not blob.is_file():
            raise VesperWebChatError("web attachment escaped its quarantine")
        if _sha(blob) != row["sha256"] or blob.stat().st_size != row["bytes"]:
            raise VesperWebChatError("web attachment custody changed")
        digest = str(row["sha256"])
        if digest not in clamav_by_sha256:
            from presence_core.clamav_docker_scanner import scan_bytes_with_seraph_clamav

            clamav_by_sha256[digest] = scan_bytes_with_seraph_clamav(blob.read_bytes())
        aid = "ATT-WEB-" + hashlib.sha256((expected_id + "\0" + row["source_ref"]).encode()).hexdigest()[:20].upper()
        record = {
            "schema": "dio.presence_attachment.v2", "attachment_id": aid,
            "conversation_id": expected_id, "state": "quarantined",
            "quarantine_only": True, "safe_to_parse": False, "safe_to_execute": False,
            "original_file_name": row["filename"], "extension": blob.suffix.lower(),
            "mime_type": row["declared_mime_type"], "size_bytes": row["bytes"],
            "sha256": row["sha256"], "blob_path": str(blob),
            "source_ref": row["source_ref"], "web_attachment_id": row["attachment_id"],
            "created_at": utc_now(),
            "clamav_scan": dict(clamav_by_sha256[digest]),
            "authority": {"automatic_processing": False, "operator_review_required": True},
        }
        _write_json(presence_root / "quarantine" / aid / "ATTACHMENT.json", record)
        quarantined.append(record)

    # An accepted Document Studio batch belongs to the accepted order. Sending
    # the full batch through generic discovery would create a successor case
    # when source hashes differ from the sample and strand the order lineage.
    from presence_core.customer_cases import load_case as load_bound_case
    accepted_case_id = str(session.get("canonical_case_id") or "")
    accepted_case = load_bound_case(presence_root, accepted_case_id) if accepted_case_id else None
    accepted_order = (accepted_case or {}).get("final_order") or {}
    if accepted_order.get("accepted_quote_id") and isinstance(accepted_order.get("batch_intake"), dict):
        from presence_core.customer_batch_intake import paypal_invoice_readiness
        if quarantined:
            from presence_core.customer_batch_intake import record_accepted_order_batch
            recorded = record_accepted_order_batch(presence_root, accepted_case_id, quarantined, conversation_id=expected_id)
            accepted_case = recorded["case"]
            accepted_order = accepted_case.get("final_order") or {}
        batch = accepted_order.get("batch_intake") or {}
        commercial = (accepted_case or {}).get("commercial") or {}
        count = len(batch.get("source_attachment_ids") or [])
        expected = int(batch.get("expected_document_count") or 0)
        page_cap = int(batch.get("page_cap") or 0)
        quote = ((commercial.get("quote_result") or {}).get("quote") or {})
        paypal = paypal_invoice_readiness(accepted_case)
        answer = (
            f"Your accepted {accepted_case.get('product_id')} order {accepted_order.get('order_id')} covers "
            f"{expected} DOCX reports with a maximum of {page_cap} pages under quote {quote.get('quote_id')}. "
            f"I have {count} of {expected} batch documents recorded. "
            + ("Please upload the remaining reports in this chat. " if count < expected else (f"The full batch passed operator custody review at {batch.get('verified_page_count')} pages; settlement and processing are still separate gates. " if batch.get("custody_review_approved") else "The full batch is held for operator custody and page-count review. "))
            + "Every uploaded source remains quarantined; a sample feasibility review is not malware clearance. "
            + (f"DIO invoice {commercial.get('invoice_id')} is recorded. " if commercial.get("invoice_id") else "Invoice issue remains a separate gate. ")
            + ("PayPal invoice remains held pending a separately approved currency conversion and customer acceptance. " if paypal["state"] == "HELD_UNSUPPORTED_QUOTE_CURRENCY" else "")
            + "Processing requires verified payment and separate authority; delivery requires release approval. "
            + "Changes to scope or price require operator review and a new customer-accepted quote."
        )
        return {
            "conversation_id": expected_id,
            "reply": {"text": answer, "voice_eligible": False},
            "decision": {"intent": "accepted_order_batch_progress", "product": accepted_case.get("product_id"), "source": "canonical_accepted_order"},
            "web_case": {"case_id": accepted_case_id, "stage": accepted_case.get("stage"), "product_id": accepted_case.get("product_id")},
            "authority": {"executed_external_action": False, "fulfilment_released": False, "attachment_processed": False},
        }, dict(session.get("route") or {"state": "RESOLVED", "incarnation": accepted_case.get("product_id")})

    hint = str(payload.get("incarnation_hint") or session.get("incarnation_hint") or "").strip() or None
    # A repeated initial site hint must not pin every subsequent customer turn.
    if (previous_id and len(session.get("messages") or []) > 1 and hint == session.get("incarnation_hint")
            and payload.get("product_context_changed") is not True):
        hint = None
    if hint:
        if hint not in set(supported_customer_products()):
            raise VesperWebChatError(f"unknown routed customer product hint: {hint}")
        session["incarnation_hint"] = hint
    message_text = str(payload.get("message") or "").strip()
    intake_context = payload.get("intake_context") or {}
    semantic_labels = {
        "desired_outcome": "Customer-stated desired outcome (unverified)",
        "needed_by": "Customer-stated requested date (unverified)",
        "work_context": "Customer-stated use context (unverified)",
    }
    semantic_parts = [message_text] if message_text else []
    for key, label in semantic_labels.items():
        value = str(intake_context.get(key) or "").strip()
        if value:
            semantic_parts.append(f"{label}: {value}")
    semantic_text = "\n\n".join(semantic_parts)
    envelope = {
        "channel": "webchat", "external_user_id": session["conversation_id"],
        "source_message_id": message_id, "message_type": "text",
        "text": semantic_text,
        "metadata": {"provider": "vesper_web", "incarnation_hint": hint,
                     "email": str((session.get("contact") or {}).get("email") or ""),
                     "contact_identity_verified": False,
                     "contact": dict(session.get("contact") or {}),
                     "intake_contract": str(payload.get("intake_contract") or "dio.vesper.public_intake.v1"),
                     "customer_intake_context": dict(intake_context),
                     "attachment_count_held_in_quarantine": len(quarantined),
                     "attachment_processing_authorized": False},
    }
    if trusted_voice_context is not None:
        envelope['message_type'] = 'voice'
        envelope['metadata']['voice_source'] = dict(trusted_voice_context)
        envelope['metadata']['voice_transcription_is_untrusted_customer_input'] = True
    result = process_envelope(envelope, ROOT, cfg, quarantined_attachments=quarantined)
    authority = result.get("authority") or {}
    if (result.get("role") != "public" or result.get("conversation_id") != expected_id
            or authority.get("executed_external_action") is not False
            or any(authority.get(key) is True for key in (
                "send_authorized", "submission_authorized", "spend_authorized",
                "financial_commitment_authorized", "fulfilment_released", "attachment_processed",
                "delivery_authorized", "attachment_processing_authorized"))):
        raise VesperWebChatError("canonical web response violated its authority boundary")
    case = find_case_for_conversation(presence_root, expected_id)
    commercial = result.get("commercial")
    product = str(((commercial or {}).get("product") or {}).get("name") or "").strip() or None
    if commercial is None and case:
        product = str(case.get("product_id") or "").strip() or None
    site_product = str(session.get("incarnation_hint") or "").strip()
    first_site_intake = session.get("surface") == "product_site" and len(session.get("messages") or []) <= 2
    site_context_resolved = first_site_intake and site_product in set(supported_customer_products())
    if site_context_resolved:
        product = site_product
    resolved = bool(site_context_resolved or (product and product in set(supported_customer_products())
                    and (commercial is None or commercial.get("state") == "RESOLVED")))
    route = {"state": "RESOLVED" if resolved else "NEEDS_YOU",
             "incarnation": product if resolved else None,
             "basis": "exact_product_site_context" if site_context_resolved else "canonical_presence_journey",
             "candidates": [{"incarnation": name, "score": None}
                            for name in (commercial or {}).get("candidates", [])],
             "authority_created": False}
    result["web_case"] = {key: case.get(key) for key in ("case_id", "stage", "product_id")} if case else None
    return result, route


def _safe_conversation_id(value: str) -> str:
    text = str(value or "").strip().upper()
    if not re.fullmatch(r"VWC-[A-Z0-9][A-Z0-9-]{7,63}", text):
        raise VesperWebChatError("invalid Vesper web-chat conversation id")
    return text


def _session_path(state_root: Path, conversation_id: str) -> Path:
    return state_root.resolve() / _safe_conversation_id(conversation_id) / "SESSION.json"


def _normalize_contact(value: dict[str, Any] | None) -> dict[str, str]:
    contact = dict(value or {})
    if set(contact) - {"name", "email", "organisation"}:
        raise VesperWebChatValidationError("contact may contain only name, email and organisation")
    normalized = {}
    for key, limit in (("name", 160), ("email", 254), ("organisation", 240)):
        raw = contact.get(key, "")
        if raw is None:
            raw = ""
        if not isinstance(raw, str) or len(raw) > limit:
            raise VesperWebChatValidationError(f"contact {key} is invalid")
        normalized[key] = raw.strip()
    if normalized["email"] and not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", normalized["email"]):
        raise VesperWebChatValidationError("contact email is invalid")
    return normalized


def _tokens(value: Any) -> set[str]:
    return {
        token
        for token in re.findall(r"[a-z0-9]+", str(value or "").casefold())
        if len(token) > 2 and token not in ROUTE_STOPWORDS
    }


def canonical_incarnations() -> list[str]:
    return sorted(str(row.get("Incarnation") or "") for row in load_portfolio()["incarnations"] if row.get("Incarnation"))


@lru_cache(maxsize=1)
def supported_customer_products() -> list[str]:
    """Return all routed customer products without changing the frozen 53 census."""
    routes_path = ROOT / "config" / "professional_evidence_portfolio" / "v1" / "routes.json"
    routes = json.loads(routes_path.read_text(encoding="utf-8")).get("routes") or {}
    names = sorted(str(name).strip() for name in routes if str(name).strip())
    if len(names) != 68:
        raise VesperWebChatError(f"expected 68 supported customer product routes, found {len(names)}")
    return names


@lru_cache(maxsize=1)
def _route_surfaces() -> list[dict[str, Any]]:
    from semantic_marketing import semantic_marketing_brief

    rows = []
    for incarnation in load_portfolio()["incarnations"]:
        name = str(incarnation.get("Incarnation") or "").strip()
        if not name:
            continue
        semantic_text = " ".join(
            str(incarnation.get(key) or "")
            for key in ("Incarnation", "Suite", "Product Family", "source_work_patterns", "atlas_domain_ids")
        )
        try:
            brief = semantic_marketing_brief(name).get("brief") or {}
        except Exception:
            brief = {}
        semantic_text += " " + " ".join(str(brief.get(key) or "") for key in ("audience_name", "pain", "outcome", "marketing_statement"))
        rows.append(
            {
                "incarnation": name,
                "name_tokens": _tokens(name),
                "semantic_tokens": _tokens(semantic_text),
                "suite": incarnation.get("Suite"),
                "family": incarnation.get("Product Family"),
            }
        )
    from products.professional_evidence_corpus import SUPPLEMENTAL_CASES
    known = {row["incarnation"] for row in rows}
    for name, case in SUPPLEMENTAL_CASES.items():
        if name in known:
            continue
        semantic_text = " ".join([name, str(case.get("request") or ""), str(case.get("context") or ""), *[str(value) for value in case.get("facts") or []]])
        rows.append({"incarnation": name, "name_tokens": _tokens(name), "semantic_tokens": _tokens(semantic_text), "suite": "DIO Customer Products", "family": "Supplemental routed product"})
    return rows


def resolve_incarnation(message: str, *, incarnation_hint: str | None = None) -> dict[str, Any]:
    names = set(supported_customer_products())
    hint = str(incarnation_hint or "").strip()
    if hint:
        if hint not in names:
            raise VesperWebChatError(f"unknown canonical incarnation hint: {hint}")
        return {
            "state": "RESOLVED",
            "incarnation": hint,
            "basis": "exact_product_site_context",
            "candidates": [{"incarnation": hint, "score": 1000}],
            "authority_created": False,
        }

    text = str(message or "").strip()
    if not text:
        return {"state": "NEEDS_YOU", "incarnation": None, "basis": "message_required", "candidates": [], "authority_created": False}
    lowered = text.casefold()
    message_tokens = _tokens(text)
    scored = []
    for row in _route_surfaces():
        exact = 120 if row["incarnation"].casefold() in lowered else 0
        name_overlap = len(message_tokens & row["name_tokens"]) * 12
        semantic_overlap = len(message_tokens & row["semantic_tokens"]) * 2
        score = exact + name_overlap + semantic_overlap
        if score:
            scored.append({"incarnation": row["incarnation"], "score": score})
    scored.sort(key=lambda row: (-int(row["score"]), str(row["incarnation"])))
    candidates = scored[:3]
    if not candidates:
        return {"state": "NEEDS_YOU", "incarnation": None, "basis": "no_semantic_route", "candidates": [], "authority_created": False}
    top = int(candidates[0]["score"])
    second = int(candidates[1]["score"]) if len(candidates) > 1 else -999
    if top < 4 or top - second < 3:
        return {
            "state": "NEEDS_YOU",
            "incarnation": None,
            "basis": "ambiguous_semantic_route",
            "candidates": candidates,
            "authority_created": False,
        }
    return {
        "state": "RESOLVED",
        "incarnation": candidates[0]["incarnation"],
        "basis": "portfolio_semantic_route",
        "candidates": candidates,
        "authority_created": False,
    }


def _public_session(session: dict[str, Any]) -> dict[str, Any]:
    return {
        "schema": session["schema"],
        "conversation_id": session["conversation_id"],
        "identity": session["identity"],
        "channel": session["channel"],
        "surface": session["surface"],
        "canonical_conversation_id": session.get("canonical_conversation_id"),
        "canonical_case_id": session.get("canonical_case_id"),
        "canonical_case_stage": session.get("canonical_case_stage"),
        "incarnation_hint": session.get("incarnation_hint"),
        "contact": dict(session.get("contact") or {}),
        "route": session.get("route") or {},
        "state": session["state"],
        "messages": session["messages"],
        "attachment_count": len(session.get("attachments") or []),
        "handoff": session.get("handoff") or {},
        "human_gate": session["human_gate"],
        "external_send": session["external_send"],
        "external_release": session["external_release"],
        "authority_created": False,
        "external_effects": False,
    }


def create_session(
    payload: dict[str, Any] | None = None,
    *,
    state_root: Path = DEFAULT_STATE_ROOT,
    conversation_id: str | None = None,
    now: str | None = None,
) -> dict[str, Any]:
    payload = dict(payload or {})
    now = now or utc_now()
    hint = str(payload.get("incarnation_hint") or "").strip() or None
    if hint and hint not in set(supported_customer_products()):
        raise VesperWebChatError(f"unknown routed customer product hint: {hint}")
    if conversation_id is None:
        conversation_id = "VWC-" + secrets.token_hex(8).upper()
    conversation_id = _safe_conversation_id(conversation_id)
    path = _session_path(state_root, conversation_id)
    if path.exists():
        raise VesperWebChatError("Vesper web-chat conversation already exists")
    contact = _normalize_contact({key: payload.get(key, "") for key in ("name", "email", "organisation")})
    surface = str(payload.get("surface") or ("product_site" if hint else "dio_web")).strip() or "dio_web"
    greeting = (
        f"You are speaking with Vesper, DIO Presence Core, in the {hint} workflow. "
        "Tell me what you need and attach the source material you want DIO to work from."
        if hint
        else "You are speaking with Vesper, DIO Presence Core. Tell me what you need done and I will route the work to the bounded DIO product that best fits."
    )
    greeting += " Nothing is sent, published, paid, or externally released from this chat without a separate authorised gate."
    route = resolve_incarnation("", incarnation_hint=hint) if hint else {"state": "UNRESOLVED", "incarnation": None, "basis": "awaiting_customer_message", "candidates": [], "authority_created": False}
    session = {
        "schema": SESSION_SCHEMA,
        "conversation_id": conversation_id,
        "identity": "Vesper, DIO Presence Core",
        "channel": "web_chat",
        "surface": surface,
        "incarnation_hint": hint,
        "created_at": now,
        "updated_at": now,
        "contact": {
            **contact,
        },
        "messages": [{"message_id": "MSG-0001", "role": "vesper", "text": greeting, "created_at": now, "attachment_ids": []}],
        "attachments": [],
        "route": route,
        "state": "open",
        "handoff": {"state": "NOT_READY", "product_execution_started": False},
        "human_gate": "NEEDS_YOU",
        "external_send": "REFUSE",
        "external_release": "REFUSE",
        "payment": "REFUSE",
        "authority_created": False,
        "external_effects": False,
        "whatsapp_used": False,
        "telegram_used": False,
    }
    session["session_fingerprint"] = _fingerprint({key: value for key, value in session.items() if key != "session_fingerprint"})
    _write_json(path, session)
    return _public_session(session)


def load_session(conversation_id: str, *, state_root: Path = DEFAULT_STATE_ROOT) -> dict[str, Any]:
    path = _session_path(state_root, conversation_id)
    if not path.is_file():
        raise VesperWebChatError("Vesper web-chat conversation was not found")
    payload = json.loads(path.read_text(encoding="utf-8"))
    if payload.get("schema") != SESSION_SCHEMA:
        raise VesperWebChatError("unsupported Vesper web-chat session schema")
    return payload


def post_message(
    conversation_id: str,
    payload: dict[str, Any],
    *,
    state_root: Path = DEFAULT_STATE_ROOT,
    quarantine_output_root: Path | None = None,
    now: str | None = None,
    trusted_voice_context: dict[str, Any] | None = None,
) -> dict[str, Any]:
    payload = dict(payload)
    event = str(payload.get("message_id") or payload.get("client_message_id") or "").strip()
    if event and not re.fullmatch(r"[A-Za-z0-9._:-]{1,128}", event):
        raise VesperWebChatValidationError("invalid web message id")
    text = str(payload.get("message") or "").strip()
    attachments = payload.get("attachments") or []
    if not isinstance(attachments, list):
        raise VesperWebChatValidationError("attachments must be a list")
    if not text and not attachments:
        raise VesperWebChatValidationError("send a message or attach at least one source file")
    if len(text) > MAX_MESSAGE_CHARS:
        raise VesperWebChatValidationError(f"message exceeds {MAX_MESSAGE_CHARS} characters")
    if "contact_update" in payload:
        if not isinstance(payload.get("contact_update"), dict):
            raise VesperWebChatValidationError("contact update must be an object")
        payload["contact_update"] = _normalize_contact(payload["contact_update"])
    if len(attachments) > MAX_ATTACHMENTS:
        raise VesperWebChatValidationError(f"a single chat message may contain at most {MAX_ATTACHMENTS} attachments")
    hint = str(payload.get("incarnation_hint") or "").strip()
    if hint and hint not in set(supported_customer_products()):
        raise VesperWebChatValidationError(f"unknown routed customer product hint: {hint}")
    event = event or "WEB-" + secrets.token_hex(16).upper()
    key = f"web:{_safe_conversation_id(conversation_id)}:{event}"
    body = _canonical(payload)
    if trusted_voice_context is not None:
        body = _canonical({'payload': payload, 'voice_source': trusted_voice_context})
    with _session_lock(state_root, conversation_id):
        session = load_session(conversation_id, state_root=state_root)
        if attachments and session.get("canonical_case_id"):
            from presence_core.customer_cases import load_case as load_bound_case
            bound = load_bound_case(_presence_root(state_root), str(session["canonical_case_id"]))
            batch = ((bound or {}).get("final_order") or {}).get("batch_intake") or {}
            if batch.get("expected_document_count"):
                if (bound or {}).get("stage") in {"WORK_QUEUED", "PROCESSING", "REVIEW_READY", "RELEASE_APPROVAL", "DELIVERED", "CLOSED"}:
                    raise VesperWebChatValidationError("accepted batch intake is closed after processing starts")
                if len(batch.get("source_attachment_ids") or []) + len(attachments) > int(batch["expected_document_count"]):
                    raise VesperWebChatValidationError("batch upload exceeds the accepted document cap")
        if len(session.get("messages", [])) > 1 and not session.get("canonical_conversation_id"):
            raise VesperWebChatError("legacy web session requires canonical history reconciliation")
        ledger = LocalIngressLedger(_session_path(state_root, conversation_id).parent / "INGRESS.sqlite")
        try:
            cached = ledger.claim(key, body, reject_other_pending=True)
        except ValueError as exc:
            raise VesperWebChatError(str(exc)) from exc
        if cached is not None:
            if cached.get("rejected_no_canonical_effect"):
                raise VesperWebChatValidationError(cached["error"])
            return {**cached, "session": _public_session(session)}
        try:
            response = _post_message(conversation_id, payload, state_root=state_root,
                                     quarantine_output_root=quarantine_output_root, now=now,
                                     canonical_message_id=key, trusted_voice_context=trusted_voice_context)
            ledger.complete(key, body, response)
            return response
        except VesperWebChatValidationError as exc:
            ledger.complete(key, body, {"rejected_no_canonical_effect": True, "error": str(exc)})
            raise
        except Exception as exc:
            raise VesperWebChatError("canonical web processing failed; event is in doubt and requires reconciliation") from exc


def _post_message(
    conversation_id: str,
    payload: dict[str, Any],
    *,
    state_root: Path = DEFAULT_STATE_ROOT,
    quarantine_output_root: Path | None = None,
    now: str | None = None,
    canonical_message_id: str,
    trusted_voice_context: dict[str, Any] | None = None,
) -> dict[str, Any]:
    now = now or utc_now()
    session = load_session(conversation_id, state_root=state_root)
    text = str(payload.get("message") or "").strip()
    attachments = list(payload.get("attachments") or [])
    if not text and not attachments:
        raise VesperWebChatError("send a message or attach at least one source file")
    if len(text) > MAX_MESSAGE_CHARS:
        raise VesperWebChatError(f"message exceeds {MAX_MESSAGE_CHARS} characters")
    if len(attachments) > MAX_ATTACHMENTS:
        raise VesperWebChatError(f"a single chat message may contain at most {MAX_ATTACHMENTS} attachments")

    message_number = len(session["messages"]) + 1
    attachment_ids: list[str] = []
    quarantine_manifest = None
    if attachments:
        intake_id = f"{conversation_id}-M{message_number:04d}"
        try:
            quarantine_manifest = quarantine_attachments(
                attachments, output_dir=quarantine_output_root or ROOT, intake_id=intake_id,
                state_root=_presence_root(state_root).parent if quarantine_output_root is None else None,
            )
        except Exception as exc:
            raise VesperWebChatValidationError("attachment intake refused; correct the source files before retrying") from exc
        for row in quarantine_manifest["attachments"]:
            attachment_ids.append(str(row["attachment_id"]))
            session["attachments"].append(
                {
                    "attachment_id": row["attachment_id"],
                    "filename": row["filename"],
                    "role": row["role"],
                    "bytes": row["bytes"],
                    "sha256": row["sha256"],
                    "source_ref": row["source_ref"],
                    "extraction_state": row["extraction_state"],
                    "trust_state": row["trust_state"],
                    "freshness_state": row["freshness_state"],
                }
            )

    session["messages"].append(
        {
            "message_id": f"MSG-{message_number:04d}",
            "role": "customer",
            "text": text,
            "intake_context": dict(payload.get("intake_context") or {}),
            "created_at": now,
            "attachment_ids": attachment_ids,
        }
    )
    if "contact_update" in payload:
        if not isinstance(payload.get("contact_update"), dict):
            raise VesperWebChatValidationError("contact update must be an object")
        session["contact"] = _normalize_contact(payload["contact_update"])
    quarantine_root = ((quarantine_output_root / "state") if quarantine_output_root is not None
                       else _presence_root(state_root).parent) / "vesper" / "quarantine"
    presence, route = _process_web_turn(session, payload, state_root=state_root,
                                       quarantine_manifest=quarantine_manifest,
                                       quarantine_root=quarantine_root,
                                       message_id=canonical_message_id, trusted_voice_context=trusted_voice_context)
    session["canonical_conversation_id"] = presence["conversation_id"]
    case = presence.get("web_case") or {}
    session["canonical_case_id"] = case.get("case_id")
    session["canonical_case_stage"] = case.get("stage")
    session["route"] = route
    session["state"] = "ready_for_handoff" if route["state"] == "RESOLVED" else "needs_route_clarification"
    session["handoff"] = {
        "state": "READY_FOR_PRODUCT_EXECUTION" if route["state"] == "RESOLVED" else "NOT_READY",
        "incarnation": route["incarnation"], "product_execution_started": False,
        "canonical_conversation_id": presence["conversation_id"],
        "canonical_case_id": case.get("case_id"), "canonical_case_stage": case.get("stage"),
        "source_attachment_ids": [row["attachment_id"] for row in session["attachments"]],
        "external_effects": False,
    }
    answer = str((presence.get("reply") or {}).get("text") or "").strip()
    if not answer:
        raise VesperWebChatError("canonical Presence returned no reply")

    # Presentation gate: after canonical governance, before text/audio.
    # Never grant authority or alter the underlying case decision.
    from presence_core.vesper_granite_conversation import present
    from presence_core.vesper_response_integrity import evaluate_reply

    presentation = present(
        customer_text=text,
        canonical_reply=answer,
        case_id=str(case.get("case_id") or ""),
        use_granite=False,  # Live inference must not block session locks.
    )

    answer = str(presentation["text"])

    # Product-intake presentation only.
    # Use existing canonical case/profile facts, never model authority.
    # Do not alter canonical Presence decisions or commercial state.
    import re as _intake_re
    _intake_question = bool(_intake_re.search(
        r"\b(?:what do you need|what information|what details|nonprofit|non-profit|npo|ngo)\b",
        text, _intake_re.I,
    ))
    if _intake_question and not attachment_ids and case.get("case_id"):
        from presence_core.customer_cases import load_case as _load_intake_case
        from presence_core.engine import (
            _case_intake_reply,
            compile_product_journey_binding,
        )

        _bound_case = _load_intake_case(
            _presence_root(state_root), str(case["case_id"])
        )
        _product = str((_bound_case or {}).get("product_id") or "")
        if _product:
            _profile = compile_product_journey_binding(
                ROOT, _product
            )["intake_profile"]
            answer = _case_intake_reply(
                _product,
                _profile,
                _bound_case,
                buyer_context_refined=bool(_intake_re.search(
                    r"\b(?:nonprofit|non-profit|npo|ngo)\b",
                    text, _intake_re.I,
                )),
            )

    checked = evaluate_reply(
        customer_message="",  # Intent already resolved by presentation.
        candidate_reply=answer,
        case_id=str(case.get("case_id") or ""),
        verified_custody=False,  # No native custody proof supplied here.
    )
    answer = checked.customer_text

    assistant_number = len(session["messages"]) + 1
    assistant_message = {"message_id": f"MSG-{assistant_number:04d}", "role": "vesper", "text": answer, "created_at": now, "attachment_ids": []}
    reply = presence.get("reply") or {}
    if reply.get("voice_eligible") and (reply.get("voice_plan") or {}).get("state") == "ready_for_internal_render":
        from presence_core.voice import synthesize_voice
        from presence_core.telegram_transport import normalize_spoken_text
        try:
            voice_receipt = synthesize_voice(
                text=normalize_spoken_text(answer),
                output_path=_presence_root(state_root) / "voice_outbox" / f"{conversation_id}-{assistant_number}.wav",
                plan=reply["voice_plan"], timeout=30.0,
            )
            audio = Path(voice_receipt["audio_path"]).read_bytes()
            if len(audio) > int(os.getenv("DIO_PRESENCE_WEB_VOICE_REPLY_MAX_BYTES", "3145728")):
                raise ValueError("voice_reply_exceeds_web_limit")
            assistant_message["audio"] = {
                "state": "ready", "mime_type": "audio/wav", "content_b64": base64.b64encode(audio).decode("ascii"),
                "profile_id": voice_receipt.get("profile_id"), "backend": voice_receipt.get("backend"),
                "audio_sha256": voice_receipt.get("audio_sha256"), "presentation_only": True, "authority_created": False,
            }
        except Exception:
            # Audio availability must not discard an already accepted canonical text response.
            assistant_message["audio"] = {"state": "text_only", "reason": "voice_render_unavailable",
                                          "presentation_only": True, "authority_created": False}
    session["messages"].append(assistant_message)
    session["updated_at"] = now
    session["session_fingerprint"] = _fingerprint({key: value for key, value in session.items() if key != "session_fingerprint"})
    _write_json(_session_path(state_root, conversation_id), session)
    receipt = {
        "schema": MESSAGE_RECEIPT_SCHEMA,
        "conversation_id": conversation_id,
        "message_id": f"MSG-{message_number:04d}",
        "route": route,
        "canonical_conversation_id": presence["conversation_id"],
        "canonical_case_id": case.get("case_id"),
        "canonical_case_stage": case.get("stage"),
        "decision": presence.get("decision") or {},
        "lingua_object_id": (presence.get("lingua") or {}).get("object_id"),
        "source_message_id": canonical_message_id,
        "attachment_count": len(attachment_ids),
        "quarantine_manifest_schema": (quarantine_manifest or {}).get("schema"),
        "handoff_state": session["handoff"]["state"],
        "channel": "web_chat",
        "intake_contract": str(payload.get("intake_contract") or "dio.vesper.public_intake.v1"),
        "intake_context_fields": sorted(key for key, value in (payload.get("intake_context") or {}).items() if value),
        "whatsapp_used": False,
        "telegram_used": False,
        "human_gate": "NEEDS_YOU",
        "external_send": "REFUSE",
        "external_release": "REFUSE",
        "authority_created": False,
        "external_effects": False,
    }
    receipt["receipt_fingerprint"] = _fingerprint(receipt)
    _write_json(_session_path(state_root, conversation_id).parent / f"MESSAGE_RECEIPT_{message_number:04d}.json", receipt)
    return {"session": _public_session(session), "assistant_message": answer, "receipt": receipt}


def customer_journey(conversation_id: str, *, state_root: Path = DEFAULT_STATE_ROOT) -> dict[str, Any]:
    """Return only the canonical lifecycle projection for this chat's bound case."""
    from presence_core.customer_cases import load_case
    from presence_core.vesper_journey_runtime import build_vesper_journey_view

    session = load_session(conversation_id, state_root=state_root)
    case_id = str(session.get("canonical_case_id") or "").strip()
    if not case_id:
        return {"state": "NOT_STARTED", "case_id": None, "view": None,
                "authority_created": False, "external_effects": False}
    case = load_case(_presence_root(state_root), case_id)
    if case is None:
        raise VesperWebChatError("canonical customer case needs reconciliation")
    return {"state": "ACTIVE", "case_id": case_id,
            "view": build_vesper_journey_view(case),
            "authority_created": False, "external_effects": False}


def append_operator_quote_message(
    case_id: str,
    quote: dict[str, Any],
    *,
    state_root: Path = DEFAULT_STATE_ROOT,
) -> dict[str, Any]:
    """Present an operator-issued quote in its existing Vesper conversation, idempotently."""
    state_root = Path(state_root)
    quote_id = str((quote or {}).get("quote_id") or "").strip()
    if not quote_id or (quote or {}).get("presentation_authority") is not True:
        raise VesperWebChatValidationError("a customer-presentable issued quote is required")
    presence_root = _presence_root(state_root)
    if state_root.name == "web_chat" and state_root.parent.name == "vesper":
        sessions_root = state_root
    else:
        sessions_root = state_root / "vesper" / "web_chat"
    paths = sorted(sessions_root.glob("VWC-*/SESSION.json"))
    targets = []
    for path in paths:
        try:
            current = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        if current.get("schema") == SESSION_SCHEMA and str(current.get("canonical_case_id") or "") == str(case_id):
            targets.append(str(current.get("conversation_id") or path.parent.name))
    if not targets:
        return {"case_id": str(case_id), "quote_id": quote_id, "state": "NO_BOUND_WEBCHAT_SESSION", "message_appended": False, "authority_created": False, "external_effects": False}

    lines = [
        f"Your written quotation {quote_id} is ready for review.",
        f"Scope: {str(quote.get('scope_summary') or 'See the accepted case scope.')}",
        f"Price: {str(quote.get('currency') or 'ZAR')} {int(quote.get('amount') or 0):,} total.",
        f"Included: {'; '.join(str(item) for item in quote.get('included_services') or []) or 'as listed in the quotation scope'}.",
        f"Excluded: {'; '.join(str(item) for item in quote.get('exclusions') or []) or 'no additional exclusions listed'}.",
        f"Assumptions: {'; '.join(str(item) for item in quote.get('assumptions') or []) or 'none listed'}.",
        f"Delivery schedule: {str(quote.get('delivery_schedule') or 'to be agreed')}. Valid until: {str(quote.get('valid_until') or 'see quotation terms')}.",
        f"Payment terms: invoice due within {int(quote['payment_terms_days'])} calendar days after issue." if quote.get("payment_terms_days") else "Payment terms: not set.",
        f"Exact quote SHA-256: {str(quote.get('quote_truth_sha256') or 'not recorded')}.",
        f"To accept this exact quotation and submit the final order intake, use the Accept quote {quote_id} control below. No invoice, payment, or production is started by this message.",
    ]
    text = "\n".join(lines)
    receipts = []
    for conversation_id in targets:
        with _session_lock(sessions_root, conversation_id):
            session = load_session(conversation_id, state_root=sessions_root)
            prior = next((row for row in session.get("messages") or [] if row.get("quote_id") == quote_id and row.get("message_kind") == "operator_quote_issued"), None)
            if prior:
                receipts.append({"conversation_id": conversation_id, "message_id": prior.get("message_id"), "state": "ALREADY_PRESENTED"})
                continue
            number = len(session.get("messages") or []) + 1
            message_id = f"MSG-{number:04d}"
            session.setdefault("messages", []).append({
                "message_id": message_id,
                "role": "vesper",
                "text": text,
                "created_at": utc_now(),
                "attachment_ids": [],
                "message_kind": "operator_quote_issued",
                "quote_id": quote_id,
                "customer_visible": True,
            })
            session["canonical_case_stage"] = "QUOTE_READY"
            session["updated_at"] = utc_now()
            session["session_fingerprint"] = _fingerprint({key: value for key, value in session.items() if key != "session_fingerprint"})
            _write_json(_session_path(sessions_root, conversation_id), session)
            receipt = {
                "schema": MESSAGE_RECEIPT_SCHEMA,
                "conversation_id": conversation_id,
                "message_id": message_id,
                "canonical_case_id": str(case_id),
                "source_message_id": f"operator_quote:{quote_id}",
                "journey_action": "PRESENT_OPERATOR_QUOTE",
                "quote_id": quote_id,
                "presentation_authority": True,
                "external_send": "REFUSE",
                "external_release": "QUOTE_PRESENTED_IN_EXISTING_WEBCHAT",
                "authority_created": False,
                "external_effects": True,
            }
            # Public-web reply polling resolves message position N through receipt N-1.
            _write_json(_session_path(sessions_root, conversation_id).parent / f"MESSAGE_RECEIPT_{number - 1:04d}.json", receipt)
            receipts.append({"conversation_id": conversation_id, "message_id": message_id, "state": "PRESENTED"})
    return {"case_id": str(case_id), "quote_id": quote_id, "state": "PRESENTED", "messages": receipts, "authority_created": False, "external_effects": True}


def append_operator_invoice_message(
    case_id: str,
    invoice: dict[str, Any],
    *,
    state_root: Path = DEFAULT_STATE_ROOT,
) -> dict[str, Any]:
    """Return an issued invoice to every existing web chat bound to its case."""
    state_root = Path(state_root)
    if state_root.name == "web_chat" and state_root.parent.name == "vesper":
        sessions_root = state_root
    else:
        sessions_root = state_root / "vesper" / "web_chat"
    invoice_id = str(invoice.get("invoice_id") or "").strip()
    if invoice.get("state") != "issued" or not invoice_id:
        raise VesperWebChatValidationError("only an issued invoice can be returned to chat")
    targets = []
    for path in sessions_root.glob("VWC-*/SESSION.json"):
        try:
            current = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        if str(current.get("canonical_case_id") or "") == str(case_id):
            targets.append(str(current.get("conversation_id") or path.parent.name))
    if not targets:
        return {"case_id": str(case_id), "invoice_id": invoice_id, "state": "NO_BOUND_WEBCHAT_SESSION", "message_appended": False}
    receipts = []
    amount = f"{invoice.get('currency') or 'ZAR'} {int(invoice.get('total_minor') or 0) / 100:,.2f}"
    for conversation_id in targets:
        with _session_lock(sessions_root, conversation_id):
            session = load_session(conversation_id, state_root=sessions_root)
            prior = next((row for row in session.get("messages") or [] if row.get("invoice_id") == invoice_id and row.get("message_kind") == "operator_invoice_issued"), None)
            if prior:
                receipts.append({"conversation_id": conversation_id, "message_id": prior.get("message_id"), "state": "ALREADY_PRESENTED"})
                continue
            number = len(session.get("messages") or []) + 1
            message_id = f"MSG-{number:04d}"
            token = secrets.token_urlsafe(32)
            invoice_dir = Path(str(invoice.get("document_path") or "")).resolve().parent
            # Keep one credential per bound conversation. A single token file
            # silently invalidated links already returned to other chats.
            token_dir = invoice_dir / "RETURN_TOKENS"
            token_dir.mkdir(parents=True, exist_ok=True)
            token_key = hashlib.sha256(conversation_id.encode("utf-8")).hexdigest()
            token_path = token_dir / f"{token_key}.sha256"
            temporary = token_path.with_suffix(".tmp")
            temporary.write_text(hashlib.sha256(token.encode("utf-8")).hexdigest(), encoding="ascii")
            os.replace(temporary, token_path)
            invoice_url = f"/api/vesper/chat/invoice?conversation_id={conversation_id}&invoice_id={invoice_id}&token={token}"
            paypal_boundary = (" This is a DIO invoice; no PayPal invoice or payment request has been sent. PayPal billing in a different currency requires a separately approved conversion and your acceptance." if invoice.get("currency") == "ZAR" else " No PayPal invoice or payment request has been sent.")
            text = (f"Your invoice {invoice_id} has been issued for {amount}, due {invoice.get('due_date')}. "
                    f"Open or download the invoice: {invoice_url} Email delivery has not been sent; you can review the invoice here in this chat.{paypal_boundary}")
            session.setdefault("messages", []).append({
                "message_id": message_id, "role": "vesper", "text": text,
                "created_at": utc_now(), "attachment_ids": [],
                "message_kind": "operator_invoice_issued", "invoice_id": invoice_id,
                "invoice_url": invoice_url, "customer_visible": True,
            })
            session["updated_at"] = utc_now()
            session["session_fingerprint"] = _fingerprint({key: value for key, value in session.items() if key != "session_fingerprint"})
            _write_json(_session_path(sessions_root, conversation_id), session)
            receipt = {
                "schema": MESSAGE_RECEIPT_SCHEMA, "conversation_id": conversation_id,
                "message_id": message_id, "canonical_case_id": str(case_id),
                "source_message_id": f"operator_invoice:{invoice_id}",
                "journey_action": "PRESENT_ISSUED_INVOICE", "invoice_id": invoice_id,
                "invoice_issue_state": "issued", "email_sent": False,
                "authority_created": False, "external_effects": True,
            }
            _write_json(_session_path(sessions_root, conversation_id).parent / f"MESSAGE_RECEIPT_{number - 1:04d}.json", receipt)
            receipts.append({"conversation_id": conversation_id, "message_id": message_id, "state": "PRESENTED"})
    return {"case_id": str(case_id), "invoice_id": invoice_id, "state": "PRESENTED", "messages": receipts, "message_appended": True, "email_sent": False}


def _auto_issue_accepted_quote_invoice(
    case_id: str,
    *,
    session: dict[str, Any],
    state_root: Path = DEFAULT_STATE_ROOT,
) -> dict[str, Any]:
    from presence_core.state import file_lock

    lock_name = hashlib.sha256(str(case_id).encode("utf-8")).hexdigest() + ".lock"
    lock_path = Path(state_root).parent / "invoice_automation" / lock_name
    with file_lock(lock_path):
        return _auto_issue_accepted_quote_invoice_locked(
            case_id, session=session, state_root=state_root,
        )


def _auto_issue_accepted_quote_invoice_locked(
    case_id: str,
    *,
    session: dict[str, Any],
    state_root: Path = DEFAULT_STATE_ROOT,
) -> dict[str, Any]:
    """Issue and return an invoice after exact customer acceptance, when BUSINESS allows it.

    The invoice authority switch is the standing operator gate. The customer must
    still accept the exact presented quote, and a billing name must be supplied.
    This helper never sends email or creates payment/fulfilment authority.
    """
    from commerce.invoices import create_invoice, list_invoices, load_invoice
    from presence_core.customer_batch_intake import accepted_order_invoice_spec
    from presence_core.customer_cases import load_case as load_customer_case, update_case
    from scripts.serve_control_deck_ms10 import load_policy

    presence_root = _presence_root(state_root)
    case = load_customer_case(presence_root, str(case_id))
    if case is None:
        raise VesperWebChatError("accepted order case was not found for invoice automation")
    commercial = dict(case.get("commercial") or {})
    quote_result = dict(commercial.get("quote_result") or {})
    quote = dict(quote_result.get("quote") or {})
    acceptance = dict(commercial.get("customer_acceptance") or {})
    order = dict(case.get("final_order") or {})
    if (
        quote_result.get("decision") != "ALLOW_PRESENTATION"
        or quote.get("presentation_authority") is not True
        or not quote.get("quote_id")
        or acceptance.get("accepted_at") is None
        or order.get("accepted_quote_id") != quote.get("quote_id")
    ):
        return {"state": "awaiting_exact_customer_quote_acceptance", "invoice_id": None}
    if load_policy().get("invoice_authority") != "issue":
        return {"state": "operator_invoice_authority_required", "invoice_id": None}
    try:
        payment_terms_days = int(quote.get("payment_terms_days"))
    except (TypeError, ValueError):
        payment_terms_days = 0
    if not 1 <= payment_terms_days <= 90:
        return {"state": "awaiting_operator_payment_terms", "invoice_id": None}

    contact = dict(session.get("contact") or {})
    supplied = dict(commercial.get("invoice_customer_details") or {})
    customer_name = str(supplied.get("name") or contact.get("name") or "").strip()
    customer_email = str(supplied.get("email") or contact.get("email") or case.get("contact_email") or "").strip()
    customer_organisation = str(supplied.get("organisation") or contact.get("organisation") or "").strip()
    if not customer_name:
        if commercial.get("invoice_state") != "awaiting_billing_details":
            update_case(
                presence_root,
                case,
                patch={"commercial": {"invoice_state": "awaiting_billing_details", "invoice_return_state": "AWAITING_CUSTOMER_BILLING_NAME"}},
                evidence_ref=f"accepted_quote_invoice_waiting_billing_name:{quote.get('quote_id')}",
            )
        return {"state": "awaiting_billing_details", "invoice_id": None}

    invoice = None
    invoice_id = str(commercial.get("invoice_id") or "").strip()
    if not invoice_id:
        # Recover the exact invoice if the process stopped after invoice creation
        # but before the canonical case link was persisted.
        prior = next((row for row in list_invoices(ROOT)
                      if row.get("state") == "issued"
                      and row.get("lineage", {}).get("case_id") == str(case_id)
                      and row.get("lineage", {}).get("quote_id") == str(quote.get("quote_id"))), None)
        if prior:
            invoice = prior
            invoice_id = str(prior.get("invoice_id") or "")
            case = update_case(
                presence_root,
                case,
                patch={"commercial": {
                    "invoice_id": invoice_id,
                    "invoice_state": "issued",
                    "invoice_total_minor": invoice.get("total_minor"),
                    "invoice_issue_authority": False,
                }},
                evidence_ref=f"vesper_auto_invoice_recovered:{invoice_id}",
            )
    if invoice_id:
        if invoice is None:
            invoice = load_invoice(ROOT, invoice_id)
        if invoice.get("state") != "issued" or invoice.get("lineage", {}).get("quote_id") != quote.get("quote_id"):
            raise VesperWebChatError("existing case invoice does not match the accepted quote")
    else:
        spec = accepted_order_invoice_spec(case, customer_name=customer_name, customer_email=customer_email, customer_organisation=customer_organisation)
        invoice = create_invoice(
            ROOT,
            spec,
            issue=True,
            operator="BUSINESS invoice authority · customer-accepted Vesper order",
        )
        case = update_case(
            presence_root,
            case,
            patch={"commercial": {
                "invoice_id": invoice["invoice_id"],
                "invoice_state": "issued",
                "invoice_total_minor": invoice["total_minor"],
                "invoice_issue_authority": False,
            }},
            evidence_ref=f"vesper_auto_invoice:{invoice['invoice_id']}",
        )

    presentation = append_operator_invoice_message(case_id, invoice, state_root=state_root)
    if not presentation.get("message_appended"):
        return {"state": "issued_return_pending", "invoice_id": invoice.get("invoice_id"), "presentation": presentation}
    update_case(
        presence_root,
        case,
        patch={"commercial": {
            "invoice_id": invoice["invoice_id"],
            "invoice_state": "issued",
            "invoice_total_minor": invoice["total_minor"],
            "invoice_return_state": "PRESENTED_IN_BOUND_WEBCHAT",
            "invoice_returned_at": invoice.get("issued_at"),
            "invoice_issue_authority": False,
            "payment_state": "awaiting_payment",
        }},
        evidence_ref=f"vesper_auto_invoice_return:{invoice['invoice_id']}",
    )
    return {"state": "issued_and_returned", "invoice_id": invoice.get("invoice_id"), "presentation": presentation}


def reconcile_accepted_quote_invoices(
    *,
    state_root: Path = DEFAULT_STATE_ROOT,
    limit: int = 500,
) -> dict[str, Any]:
    """Recover accepted, invoice-ready Vesper orders and return invoices to chat.

    The exact quote acceptance, BUSINESS invoice authority, approved payment
    terms, and billing name checks remain enforced by the shared invoice path.
    This reconciler only resumes interrupted eligible work; it never sends email.
    """
    from presence_core.customer_cases import list_cases

    state_root = Path(state_root)
    presence_root = _presence_root(state_root)
    sessions_by_case: dict[str, dict[str, Any]] = {}
    session_root = state_root if state_root.name == "web_chat" else state_root / "vesper" / "web_chat"
    for path in session_root.glob("VWC-*/SESSION.json"):
        try:
            row = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        case_id = str(row.get("canonical_case_id") or "").strip()
        if case_id and case_id not in sessions_by_case:
            sessions_by_case[case_id] = row

    inspected = 0
    resumed = 0
    waiting = 0
    failures = 0
    for case in list_cases(presence_root, limit=max(1, int(limit))):
        inspected += 1
        case_id = str(case.get("case_id") or "").strip()
        commercial = case.get("commercial") or {}
        quote = ((commercial.get("quote_result") or {}).get("quote") or {})
        acceptance = commercial.get("customer_acceptance") or {}
        order = case.get("final_order") or {}
        if (
            not case_id
            or not acceptance.get("accepted_at")
            or not quote.get("quote_id")
            or order.get("accepted_quote_id") != quote.get("quote_id")
            or commercial.get("invoice_return_state") == "PRESENTED_IN_BOUND_WEBCHAT"
        ):
            continue
        session = sessions_by_case.get(case_id)
        if not session:
            waiting += 1
            continue
        try:
            outcome = _auto_issue_accepted_quote_invoice(
                case_id, session=session, state_root=state_root,
            )
        except (OSError, RuntimeError, ValueError, TypeError) as exc:
            failures += 1
            print(f"VESPER_INVOICE_RECONCILE case={case_id} state=retryable_error reason={type(exc).__name__}", flush=True)
            continue
        if outcome.get("state") == "issued_and_returned":
            resumed += 1
        elif outcome.get("state") in {"issued_return_pending", "awaiting_billing_details", "awaiting_operator_payment_terms", "operator_invoice_authority_required"}:
            waiting += 1
    return {
        "schema": "dio.vesper.invoice_reconciliation.v1",
        "cases_inspected": inspected,
        "invoices_returned": resumed,
        "cases_waiting_on_existing_gates": waiting,
        "retryable_failures": failures,
        "email_sent": False,
        "authority_created": False,
    }


def _perform_customer_journey_action_locked(
    conversation_id: str,
    *,
    action: str,
    action_ref: str,
    payload: dict[str, Any] | None = None,
    state_root: Path = DEFAULT_STATE_ROOT,
) -> dict[str, Any]:
    """Apply a typed customer step and any policy-gated invoice return it triggers."""
    from presence_core.intake_scope_quote import (
        assess_scope, open_intake, prepare_quote, record_intake_inputs,
    )
    from presence_core.vesper_journey_runtime import execute_vesper_action

    session = load_session(conversation_id, state_root=state_root)
    case_id = str(session.get("canonical_case_id") or "").strip()
    if not case_id:
        raise VesperWebChatValidationError("send a request and resolve its product before opening a commercial intake")
    state = _presence_root(state_root)
    request = dict(payload or {})
    action = str(action or "").strip().upper()
    action_ref = str(action_ref or "").strip().upper()
    if not re.fullmatch(r"JACT-[A-F0-9]{24}", action_ref):
        raise VesperWebChatValidationError("current journey action reference is required")
    if action not in {"OPEN_INTAKE", "RECORD_INTAKE_INPUTS", "ASSESS_SCOPE", "PREPARE_QUOTE", "REQUEST_OPERATOR", "ACCEPT_QUOTE", "SUBMIT_BILLING_DETAILS"}:
        raise VesperWebChatValidationError("this customer action is not available through web chat")
    if action == "ACCEPT_QUOTE":
        if set(request) != {"quote_id", "quote_truth_sha256"} or not str(request.get("quote_id") or "").strip() or not re.fullmatch(r"[a-f0-9]{64}", str(request.get("quote_truth_sha256") or "")):
            raise VesperWebChatValidationError("acceptance must identify the exact issued quote and hash")
    elif action == "RECORD_INTAKE_INPUTS":
        if set(request) != {"inputs"} or not isinstance(request.get("inputs"), dict):
            raise VesperWebChatValidationError("submit only the typed order intake fields")
        inputs = request["inputs"]
        if set(inputs) - {"requested_outcome", "buyer_class", "scope_quantity"}:
            raise VesperWebChatValidationError("web intake accepts only the required typed order fields")
        if len(str(inputs.get("requested_outcome") or "")) > 4000:
            raise VesperWebChatValidationError("requested outcome exceeds 4000 characters")
        if len(str(inputs.get("buyer_class") or "")) > 120:
            raise VesperWebChatValidationError("buyer class is invalid")
        if len(str(inputs.get("scope_quantity") or "")) > 12:
            raise VesperWebChatValidationError("scope quantity is too large")
    elif action == "SUBMIT_BILLING_DETAILS":
        if set(request) - {"customer_name", "customer_organisation", "customer_email"}:
            raise VesperWebChatValidationError("submit only the requested invoice billing details")
        if not str(request.get("customer_name") or "").strip():
            raise VesperWebChatValidationError("billing name is required to issue the invoice")
        if len(str(request.get("customer_name") or "")) > 180 or len(str(request.get("customer_organisation") or "")) > 180:
            raise VesperWebChatValidationError("billing name or organisation exceeds 180 characters")
        if len(str(request.get("customer_email") or "")) > 254:
            raise VesperWebChatValidationError("billing email exceeds 254 characters")
    elif request:
        raise VesperWebChatValidationError("this journey action does not accept additional fields")

    from presence_core.customer_cases import load_case
    from presence_core.vesper_journey_runtime import build_vesper_journey_view
    existing_case = load_case(state, case_id)
    if existing_case is None:
        raise VesperWebChatError("canonical customer case needs reconciliation")
    repeated = next((event for event in existing_case.get("journey_events") or []
                    if event.get("event_type") == "VESPER_ACTION_EXECUTED"
                    and (event.get("payload") or {}).get("action_ref") == action_ref
                    and (event.get("payload") or {}).get("action") == action
                    and (event.get("payload") or {}).get("payload_sha256") == _fingerprint(request)), None)
    if repeated:
        fresh = load_session(conversation_id, state_root=state_root)
        view = build_vesper_journey_view(existing_case)
        invoice_automation = None
        answer = "That order step is already recorded. Here is the current order status."
        if action in {"ACCEPT_QUOTE", "SUBMIT_BILLING_DETAILS"}:
            invoice_automation = _auto_issue_accepted_quote_invoice(
                case_id, session=fresh, state_root=state_root,
            )
            states = {
                "issued_and_returned": f"Your invoice {invoice_automation.get('invoice_id')} has been issued and returned in this chat. Email was not sent and payment was not collected.",
                "issued_return_pending": f"Invoice {invoice_automation.get('invoice_id')} is issued, but its return to this chat needs retry. No email was sent and payment was not collected.",
                "awaiting_billing_details": "Your accepted order is saved. Add a billing name to issue and return the invoice here.",
                "operator_invoice_authority_required": "Your accepted order is saved, but invoice issuance is held by the BUSINESS invoice authority setting.",
                "awaiting_operator_payment_terms": "Your accepted order is saved, but the quotation does not state approved payment terms. An operator must resolve the invoice due date before it can be issued.",
            }
            answer = states.get(invoice_automation.get("state"), answer)
            if invoice_automation.get("state") in {"issued_and_returned", "issued_return_pending"}:
                fresh = load_session(conversation_id, state_root=state_root)
                action_message = next((row for row in reversed(fresh.get("messages") or [])
                                       if row.get("role") == "vesper"
                                       and row.get("journey_action_ref") == action_ref
                                       and row.get("journey_payload_sha256") == _fingerprint(request)), None)
                if action_message:
                    action_message["text"] = answer
                    fresh["updated_at"] = utc_now()
                    fresh["session_fingerprint"] = _fingerprint({k: v for k, v in fresh.items() if k != "session_fingerprint"})
                    _write_json(_session_path(state_root, conversation_id), fresh)
            existing_case = load_case(state, case_id) or existing_case
            view = build_vesper_journey_view(existing_case)
        return {"execution": {"case_id": case_id, "action": action, "decision": {"decision": "ALLOW", "reason": "idempotent_action_replay"},
                               "after": view, "journey_event_id": repeated.get("event_id"), "authority_created": False},
                "journey": {"state": "ACTIVE", "case_id": case_id, "view": view,
                            "authority_created": False, "external_effects": False},
                "assistant_message": answer,
                "session": _public_session(fresh), "invoice_automation": invoice_automation,
                "authority_created": False,
                "external_effects": bool(invoice_automation and invoice_automation.get("state") == "issued_and_returned")}

    def _open(*, state_root: Path, case: dict[str, Any], payload: dict[str, Any]):
        return open_intake(ROOT, state_root, case_id)

    def _assess(*, state_root: Path, case: dict[str, Any], payload: dict[str, Any]):
        return assess_scope(ROOT, state_root, case_id)

    def _quote(*, state_root: Path, case: dict[str, Any], payload: dict[str, Any]):
        return prepare_quote(ROOT, state_root, case_id)

    def _accept_quote(*, state_root: Path, case: dict[str, Any], payload: dict[str, Any]):
        from presence_core.intake_scope_quote import record_customer_quote_acceptance
        return record_customer_quote_acceptance(
            state_root,
            case_id,
            quote_id=str(payload.get("quote_id") or ""),
            quote_truth_sha256=str(payload.get("quote_truth_sha256") or ""),
            accepted_via=str(session.get("canonical_conversation_id") or conversation_id),
        )

    def _submit_billing_details(*, state_root: Path, case: dict[str, Any], payload: dict[str, Any]):
        from presence_core.customer_cases import load_case as load_customer_case, update_case
        current = load_customer_case(state_root, case_id)
        if current is None:
            raise ValueError("customer case not found")
        commercial = dict(current.get("commercial") or {})
        acceptance = dict(commercial.get("customer_acceptance") or {})
        order = dict(current.get("final_order") or {})
        quote = (((commercial.get("quote_result") or {}).get("quote")) or {})
        if not acceptance.get("accepted_at") or order.get("accepted_quote_id") != quote.get("quote_id"):
            raise ValueError("accept the exact issued quotation before submitting invoice billing details")
        details = {
            "name": str(payload.get("customer_name") or "").strip(),
            "organisation": str(payload.get("customer_organisation") or "").strip(),
            "email": str(payload.get("customer_email") or "").strip(),
            "submitted_at": utc_now(),
            "submitted_via": str(session.get("canonical_conversation_id") or conversation_id),
        }
        return update_case(
            state_root,
            current,
            patch={"commercial": {"invoice_customer_details": details}},
            evidence_ref=f"customer_invoice_billing_details:{case_id}",
        )

    def _operator_followup(*, state_root: Path, case: dict[str, Any], payload: dict[str, Any]):
        from presence_core.customer_cases import update_case
        from presence_core.journey_core import transition_case
        from presence_core.state import create_needs_you
        current = load_case(state_root, case_id)
        if current is None:
            raise ValueError("customer case not found")
        if str(current.get("stage") or "") != "NEEDS_YOU":
            current = transition_case(state_root, case_id, "NEEDS_YOU", evidence_ref="vesper:customer_requested_operator_followup")
        quote = (((current.get("commercial") or {}).get("quote_result") or {}).get("quote") or {})
        conversation_ids = list(current.get("conversation_ids") or [])
        needs = create_needs_you(
            state_root, reason="customer_order_followup",
            conversation_id=str(conversation_ids[-1] if conversation_ids else case_id),
            product=str(current.get("product_id") or "") or None,
            summary=(f"Customer requested an operator follow-up for case {case_id}; "
                     f"quote {quote.get('quote_id') or 'not yet prepared'}. Review invoice, payment, and email next steps; do not send without approval."),
        )
        ids = list(current.get("needs_you_ids") or [])
        ids.append(needs["needs_you_id"])
        return update_case(state_root, current, patch={
            "needs_you_ids": ids,
            "commercial": {"operator_followup_needs_you_id": needs["needs_you_id"]},
        }, evidence_ref=f"needs_you:{needs['needs_you_id']}")

    def _record(*, state_root: Path, case: dict[str, Any], payload: dict[str, Any]):
        inputs = payload.get("inputs")
        if not isinstance(inputs, dict):
            raise ValueError("typed intake inputs are required")
        return record_intake_inputs(ROOT, state_root, case_id, inputs,
                                    evidence_ref=f"vesper_web_chat:{conversation_id}")

    handlers = {
        "OPEN_INTAKE": _open,
        "RECORD_INTAKE_INPUTS": _record,
        "ASSESS_SCOPE": _assess,
        "PREPARE_QUOTE": _quote,
        "ACCEPT_QUOTE": _accept_quote,
        "SUBMIT_BILLING_DETAILS": _submit_billing_details,
        "REQUEST_OPERATOR": _operator_followup,
    }
    execution = execute_vesper_action(
        state, case_id, action=action, action_ref=action_ref,
        actor_class="customer", handlers=handlers, payload=request,
    )
    fresh = load_session(conversation_id, state_root=state_root)
    fresh["canonical_case_stage"] = execution["after"]["stage"]
    if fresh.get("handoff"):
        fresh["handoff"]["canonical_case_stage"] = execution["after"]["stage"]
    fresh["updated_at"] = utc_now()
    facts = execution["after"].get("facts") or {}
    intake = facts.get("intake") or {}
    if action == "OPEN_INTAKE":
        missing = intake.get("missing_input_ids") or []
        if missing:
            labels = {
                "requested_outcome": "the outcome you need",
                "buyer_class": "who the work is for",
                "scope_quantity": "the number of units in scope",
            }
            outstanding = ", ".join(labels.get(item, str(item).replace("_", " ")) for item in missing)
            answer = f"I’ve opened the order intake for this case. The saved details remain attached; please add only the missing information: {outstanding}."
        else:
            answer = "I’ve reopened the order intake for this case. The required details are already saved, so you do not need to enter them again. Review the recorded scope and continue to quote review."
    elif action == "RECORD_INTAKE_INPUTS":
        missing = intake.get("missing_input_ids") or []
        answer = ("I’ve saved those details on this case. I still need: " + ", ".join(missing) + "." if missing
                  else "I’ve saved the required order details on this case. The next step is to review the scope before preparing a quote.")
    elif action == "ASSESS_SCOPE":
        if (facts.get("scope") or {}).get("state") == "SUFFICIENT":
            answer = "The recorded scope is sufficient. You can request a written quotation for operator review. No quotation is issued until the pricing and required review are complete."
        else:
            missing = intake.get("missing_input_ids") or []
            answer = ("The scope still needs: " + ", ".join(missing) + ". Add only those fields in the order panel; previously saved case details are retained."
                      if missing else "The scope needs operator review before a quotation can be prepared. Your saved case details are retained; no information needs to be re-entered now.")
    elif action == "REQUEST_OPERATOR":
        if execution["before"]["stage"] == "QUOTE_READY":
            answer = "I’ve placed your request in the operator follow-up queue for invoice and payment next steps. Nothing has been sent or charged; a person must review and approve any external action."
        else:
            answer = "I’ve placed your scope question in the operator review queue. No quote, invoice, payment link, or email has been issued."
    elif action == "ACCEPT_QUOTE":
        order = facts.get("order") or {}
        answer = (f"I’ve recorded your acceptance of quote {request.get('quote_id')} as final order intake {order.get('order_id')}. "
                  "The accepted scope is linked to this case. If BUSINESS invoice authority is enabled and your billing name is available, I’ll issue and return the invoice here automatically. No email is sent, payment is not collected, and work does not start.")
    elif action == "SUBMIT_BILLING_DETAILS":
        answer = "I’ve saved the billing name to this accepted order. I’m checking the invoice authority setting and will return the issued invoice in this chat if it is enabled. No email or payment is sent."
    else:
        quote = facts.get("quote") or {}
        if quote.get("presentation_authority") and quote.get("amount") is not None:
            answer = f"A bounded estimate is ready: {quote.get('currency') or 'ZAR'} {quote['amount']}. It is for presentation only; no invoice, payment link, or work order has been issued."
        else:
            request_id = quote.get("quote_request_id")
            reference = f" Quote request reference: {request_id}." if request_id else ""
            answer = "Your scope is recorded, but pricing and sample review need an operator. This is a quote request, not an issued quotation; no price, validity period, delivery schedule, invoice, or payment link has been issued." + reference
    message_number = len(fresh.get("messages") or []) + 1
    fresh.setdefault("messages", []).append({
        "message_id": f"MSG-{message_number:04d}", "role": "vesper", "text": answer,
        "created_at": fresh["updated_at"], "attachment_ids": [], "journey_action_ref": action_ref,
        "journey_payload_sha256": _fingerprint(request),
    })
    fresh["session_fingerprint"] = _fingerprint({k: v for k, v in fresh.items() if k != "session_fingerprint"})
    _write_json(_session_path(state_root, conversation_id), fresh)
    receipt = {
        "schema": MESSAGE_RECEIPT_SCHEMA, "conversation_id": conversation_id,
        "message_id": f"MSG-{message_number:04d}", "canonical_conversation_id": fresh.get("canonical_conversation_id"),
        "canonical_case_id": case_id, "canonical_case_stage": execution["after"]["stage"],
        "source_message_id": f"journey_action:{action_ref}", "journey_action": action,
        "human_gate": "NEEDS_YOU", "external_send": "REFUSE", "external_release": "REFUSE",
        "authority_created": False, "external_effects": False,
    }
    receipt["receipt_fingerprint"] = _fingerprint(receipt)
    _write_json(_session_path(state_root, conversation_id).parent / f"MESSAGE_RECEIPT_{message_number - 1:04d}.json", receipt)
    invoice_automation = None
    if action in {"ACCEPT_QUOTE", "SUBMIT_BILLING_DETAILS"}:
        invoice_automation = _auto_issue_accepted_quote_invoice(
            case_id, session=fresh, state_root=state_root,
        )
        if invoice_automation.get("state") == "awaiting_billing_details":
            answer = "Your exact quote acceptance and final order are recorded. To issue and return your invoice, enter the billing name in the invoice details below. The sample remains quarantined; production has not started."
        elif invoice_automation.get("state") == "operator_invoice_authority_required":
            answer = "Your exact quote acceptance and final order are recorded. Invoice issue is currently held by BUSINESS policy, so an operator must enable invoice authority before I can return an invoice."
        elif invoice_automation.get("state") == "awaiting_operator_payment_terms":
            answer = "Your exact quote acceptance and final order are recorded. The quotation is missing approved payment terms, so an operator must resolve the invoice due date before issue."
        elif invoice_automation.get("state") == "issued_and_returned":
            answer = f"Your exact quote acceptance and final order are recorded. Invoice {invoice_automation.get('invoice_id')} has been issued and returned in this chat. Email was not sent and payment was not collected."
        elif invoice_automation.get("state") == "issued_return_pending":
            answer = f"Invoice {invoice_automation.get('invoice_id')} has been issued, but Vesper could not confirm its return to this chat. The business dashboard now has a retry action. No email was sent and payment was not collected."
        # Keep the visible confirmation in sync with the actual governed outcome.
        fresh = load_session(conversation_id, state_root=state_root)
        recorded_message = next((row for row in reversed(fresh.get("messages") or []) if row.get("journey_action_ref") == action_ref), None)
        if recorded_message:
            recorded_message["text"] = answer
            fresh["updated_at"] = utc_now()
            fresh["session_fingerprint"] = _fingerprint({k: v for k, v in fresh.items() if k != "session_fingerprint"})
            _write_json(_session_path(state_root, conversation_id), fresh)
        fresh = load_session(conversation_id, state_root=state_root)
    invoice_returned = bool(invoice_automation and invoice_automation.get("state") == "issued_and_returned")
    return {"execution": execution, "journey": customer_journey(conversation_id, state_root=state_root),
            "assistant_message": answer, "session": _public_session(fresh), "invoice_automation": invoice_automation, "authority_created": False,
            "external_effects": invoice_returned}


def perform_customer_journey_action(
    conversation_id: str,
    *,
    action: str,
    action_ref: str,
    payload: dict[str, Any] | None = None,
    state_root: Path = DEFAULT_STATE_ROOT,
) -> dict[str, Any]:
    with _session_lock(state_root, conversation_id):
        return _perform_customer_journey_action_locked(
            conversation_id, action=action, action_ref=action_ref,
            payload=payload, state_root=state_root,
        )


def _source_files(packet: dict[str, Any]) -> list[Path]:
    packet_dir = Path(packet["packet_dir"]).resolve()
    files = []
    for row in packet["manifest"].get("files") or []:
        relative = str(row.get("path") or "")
        if not relative.startswith("SOURCES/"):
            continue
        path = (packet_dir / relative).resolve()
        if packet_dir not in path.parents or not path.is_file():
            raise VesperWebChatError(f"professional customer source path is invalid: {relative}")
        if _sha(path) != str(row.get("sha256") or ""):
            raise VesperWebChatError(f"professional customer source hash drifted: {relative}")
        files.append(path)
    if not files:
        raise VesperWebChatError("professional customer packet has no source files for Vesper")
    return files


def bind_professional_customer_packet(
    packet: dict[str, Any],
    incarnation: str,
    *,
    output_dir: Path,
    now: str | None = None,
) -> dict[str, Any]:
    now = now or utc_now()
    output_dir = output_dir.resolve()
    if output_dir.exists():
        shutil.rmtree(output_dir)
    output_dir.mkdir(parents=True, exist_ok=False)
    packet_fingerprint = str(packet.get("packet_fingerprint") or "")
    if not packet_fingerprint.startswith("sha256:"):
        raise VesperWebChatError("professional packet fingerprint is missing")
    conversation_id = "VWC-PRO-" + hashlib.sha256((packet_fingerprint + "\n" + incarnation).encode()).hexdigest()[:16].upper()
    state_root = output_dir / "sessions"
    create_session(
        {
            "surface": "product_site",
            "incarnation_hint": incarnation,
            "organisation": str((packet.get("intake") or {}).get("customer", {}).get("organisation") or ""),
            "name": str((packet.get("intake") or {}).get("customer", {}).get("buyer_role") or ""),
        },
        state_root=state_root,
        conversation_id=conversation_id,
        now=now,
    )
    sources = _source_files(packet)
    message = str((packet.get("intake") or {}).get("request") or "").strip()
    manifests = []
    final = None
    for batch_index in range(0, len(sources), MAX_ATTACHMENTS):
        batch = sources[batch_index : batch_index + MAX_ATTACHMENTS]
        encoded = [
            {
                "filename": path.name,
                "mime_type": mimetypes.guess_type(path.name)[0] or "application/octet-stream",
                "role": "customer_source",
                "content_base64": base64.b64encode(path.read_bytes()).decode("ascii"),
            }
            for path in batch
        ]
        final = post_message(
            conversation_id,
            {
                "message": message if batch_index == 0 else "Additional customer source files for the same governed request.",
                "attachments": encoded,
                "incarnation_hint": incarnation,
            },
            state_root=state_root,
            quarantine_output_root=output_dir,
            now=now,
        )
        manifest_paths = sorted((output_dir / "state" / "vesper" / "quarantine").glob("*/ATTACHMENT_INTAKE.json"))
        manifests = [{"path": str(path.relative_to(output_dir)), "sha256": _sha(path)} for path in manifest_paths]
    if final is None:
        raise VesperWebChatError("professional Vesper binding produced no chat message")
    session = load_session(conversation_id, state_root=state_root)
    route = session.get("route") or {}
    if route.get("state") != "RESOLVED" or route.get("incarnation") != incarnation:
        raise VesperWebChatError("Vesper product-site route did not resolve to the intended canonical incarnation")
    if session.get("handoff", {}).get("state") != "READY_FOR_PRODUCT_EXECUTION":
        raise VesperWebChatError("Vesper web-chat handoff did not reach READY_FOR_PRODUCT_EXECUTION")
    session_path = _session_path(state_root, conversation_id)
    receipt = {
        "schema": PROFESSIONAL_BINDING_SCHEMA,
        "identity": "Vesper, DIO Presence Core",
        "conversation_id": conversation_id,
        "channel": "web_chat",
        "surface": "product_site",
        "resolved_incarnation": incarnation,
        "route_basis": route.get("basis"),
        "packet_fingerprint": packet_fingerprint,
        "customer_message_bound": bool(message),
        "source_attachment_count": len(sources),
        "session_sha256": _sha(session_path),
        "quarantine_manifests": manifests,
        "handoff_state": "READY_FOR_PRODUCT_EXECUTION",
        "sequence": ["VESPER_WEB_CHAT_INTAKE", "PRODUCT_EXECUTION"],
        "product_execution_started": False,
        "examiner_data_used": False,
        "golden_fixture_used": False,
        "whatsapp_used": False,
        "telegram_used": False,
        "human_gate": "NEEDS_YOU",
        "external_send": "REFUSE",
        "external_release": "REFUSE",
        "authority_created": False,
        "external_effects": False,
    }
    receipt["binding_fingerprint"] = _fingerprint(receipt)
    _write_json(output_dir / "VESPER_WEB_CHAT_BINDING.json", receipt)
    return receipt


__all__ = [
    "DEFAULT_STATE_ROOT",
    "MESSAGE_RECEIPT_SCHEMA",
    "PROFESSIONAL_BINDING_SCHEMA",
    "SESSION_SCHEMA",
    "VesperWebChatError",
    "bind_professional_customer_packet",
    "append_operator_quote_message",
    "canonical_incarnations",
    "create_session",
    "load_session",
    "post_message",
    "resolve_incarnation",
    "supported_customer_products",
]
