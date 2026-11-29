"""Offline, fail-closed reconciliation of already-captured Microsoft Graph mail ingress.

This module never calls Graph/SMTP, does not inspect DOCX content, and never
modifies canonical Vesper case/order/payment state. It makes a separate review
quarantine and receipt for an operator to reconcile with canonical custody.
"""
from __future__ import annotations

import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import tempfile
from datetime import datetime, timezone
from typing import Any

CASE_RE = re.compile(r"^CASE-[A-F0-9]{16,32}$")
DOCX_LIMIT = 20 * 1024 * 1024
MAX_BATCH = 12

class ReplyHeld(ValueError):
    pass


def _sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def _read_json(path: Path) -> dict[str, Any]:
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise ReplyHeld("Expected JSON object")
    return value


def _write_atomic(path: Path, value: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temp = tempfile.mkstemp(prefix=".pending-", dir=path.parent)
    try:
        os.fchmod(fd, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(value, f, indent=2, sort_keys=True)
            f.write("\n")
            f.flush()
            os.fsync(f.fileno())
        os.replace(temp, path)
    finally:
        if os.path.exists(temp):
            os.unlink(temp)


def _strict_sender(value: str) -> str:
    value = str(value).strip().lower()
    if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", value):
        raise ReplyHeld("Invalid sender")
    return value


def _message_text(ingress: dict[str, Any]) -> str:
    body = ingress.get("body") or {}
    if not isinstance(body, dict):
        body = {}
    return "\n".join(str(x) for x in (ingress.get("subject") or "", ingress.get("body_preview") or "", body.get("content") or ""))


def reconcile_graph_reply(*, state_root: Path, graph_ingress_json: Path,
                          allowed_attachment_root: Path, case_id: str,
                          max_files: int = MAX_BATCH) -> dict[str, Any]:
    """Stage previously Graph-captured DOCX files in a separate held directory.

    Requires a locally verified outbound submission receipt, strict contact/intent
    binding and correlation. Does not imply authenticated sender, scanner clearance,
    canonical custody registration, payment or production authorization.
    """
    if not CASE_RE.fullmatch(case_id):
        raise ReplyHeld("Invalid case ID")
    if not 1 <= max_files <= MAX_BATCH:
        raise ReplyHeld("Invalid approved batch limit")
    state_root = Path(state_root).resolve()
    attachment_root = Path(allowed_attachment_root).resolve(strict=True)
    ingress_path = Path(graph_ingress_json).resolve(strict=True)
    correspondence = state_root / "vesper_order_correspondence" / case_id
    contact = _read_json(correspondence / "contact.json")
    intent = _read_json(correspondence / "mail_intent.json")
    if contact.get("case_id") != case_id or intent.get("case_id") != case_id:
        raise ReplyHeld("Case binding mismatch")
    if contact.get("consent") is not True:
        raise ReplyHeld("Correspondence consent absent")
    for field in ("order_id", "invoice_id"):
        if contact.get(field) != intent.get(field) or not contact.get(field):
            raise ReplyHeld("Order/invoice binding mismatch")
    if _strict_sender(contact.get("customer_email", "")) != _strict_sender(intent.get("to", "")):
        raise ReplyHeld("Outgoing recipient does not match contact")
    if intent.get("sent") is not True or not isinstance(intent.get("send_receipt"), dict):
        raise ReplyHeld("No recorded outbound dispatch receipt")
    if intent["send_receipt"].get("submission_state") not in ("accepted", "smtp_accepted"):
        raise ReplyHeld("Outbound transport acceptance unverified")
    if not intent.get("correlation") or not re.fullmatch(r"DIO-REPLY-[A-Za-z0-9_-]{16,80}", str(intent["correlation"])):
        raise ReplyHeld("Missing trusted correlation")
    ingress = _read_json(ingress_path)
    if ingress.get("provider") != "microsoft_graph" or ingress.get("schema") != "dio.mail_ingress.v1":
        raise ReplyHeld("Not a canonical Graph ingress record")
    if not ingress.get("provider_message_id") or not ingress.get("mail_ingress_id"):
        raise ReplyHeld("Missing provider message identity")
    sender = (ingress.get("sender") or {}).get("address")
    if _strict_sender(sender) != _strict_sender(contact["customer_email"]):
        raise ReplyHeld("Sender mismatch; identity not established")
    if intent["correlation"] not in _message_text(ingress):
        raise ReplyHeld("Order correlation missing")
    rows = ingress.get("attachments")
    if not isinstance(rows, list) or not rows:
        raise ReplyHeld("No Graph-captured attachments")
    # Graph also records inline signature/logo assets as metadata-only evidence.
    # They are never eligible for DOCX intake, and do not count against the
    # customer document allowance. Do NOT silently omit a non-inline attachment
    # that has incomplete capture or an unsupported file type.
    document_rows = []
    for row in rows:
        if not isinstance(row, dict):
            raise ReplyHeld("Malformed Graph attachment receipt")
        if row.get("inline") is True:
            if row.get("capture_state") != "metadata_only":
                raise ReplyHeld("Unexpected inline attachment capture state")
            continue
        document_rows.append(row)
    if not document_rows:
        raise ReplyHeld("No non-inline Graph-captured attachments")
    if len(document_rows) > max_files:
        raise ReplyHeld("Attachment count exceeds approved bound")
    safe = []
    for row in document_rows:
        if not isinstance(row, dict) or row.get("capture_state") != "captured_quarantined":
            raise ReplyHeld("Attachment not fully captured in Graph quarantine")
        name = row.get("name")
        if not isinstance(name, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_. -]{0,139}\.docx", name, flags=re.I):
            raise ReplyHeld("DOCX-only bounded intake; unsupported filename")
        if name.startswith("~$") or name in (".", "..") or "/" in name or "\\" in name:
            raise ReplyHeld("Unsafe DOCX filename")
        path = Path(str(row.get("path") or "")).resolve(strict=True)
        if not path.is_relative_to(attachment_root) or not path.is_file() or path.is_symlink():
            raise ReplyHeld("File outside known Graph quarantine")
        size = path.stat().st_size
        if not 0 < size <= DOCX_LIMIT or size != row.get("size"):
            raise ReplyHeld("Captured attachment size mismatch")
        data = path.read_bytes()
        digest = _sha(data)
        if digest != row.get("sha256"):
            raise ReplyHeld("Captured Graph attachment hash mismatch")
        safe.append((name, data, digest))
    # Per-case lock serializes admission and prevents duplicate receipt races.
    base = correspondence / "graph_reply_review"
    base.mkdir(parents=True, exist_ok=True)
    os.chmod(base, 0o700)
    with (base / ".lock").open("a+b") as lock:
        fcntl.flock(lock.fileno(), fcntl.LOCK_EX)
        message_key = _sha(str(ingress["provider_message_id"]).encode())[:24]
        target = base / message_key
        receipt_file = target / "receipt.json"
        if receipt_file.exists():
            previous = _read_json(receipt_file)
            if previous.get("source_ingress_sha256") != _sha(ingress_path.read_bytes()):
                raise ReplyHeld("Graph ingress mutated after reconciliation")
            return {**previous, "idempotent_replay": True}
        target.mkdir(mode=0o700)
        outputs = []
        for i, (name, data, digest) in enumerate(safe, 1):
            filename = f"{i:02d}-{digest[:12]}.docx"
            path = target / filename
            with path.open("xb") as handle:
                handle.write(data)
            os.chmod(path, 0o600)
            outputs.append({"original_name": name, "staged_name": filename, "size": len(data), "sha256": digest})
        receipt = {
            "schema": "dio.vesper.graph_reply_review.v1",
            "case_id": case_id, "order_id": contact["order_id"], "invoice_id": contact["invoice_id"],
            "mail_ingress_id": ingress["mail_ingress_id"],
            "provider_message_sha256": message_key,
            "source_ingress_sha256": _sha(ingress_path.read_bytes()),
            "created_at": datetime.now(timezone.utc).isoformat(),
            "state": "HELD_OPERATOR_CANONICAL_CUSTODY_REVIEW",
            "attachments": outputs, "attachment_count": len(outputs),
            "identity_verified": False, "scan_clearance": False,
            "canonical_custody_registered": False, "payment_verified": False,
            "production_authorized": False, "external_send": False,
            "idempotent_replay": False,
        }
        _write_atomic(receipt_file, receipt)
        return receipt
