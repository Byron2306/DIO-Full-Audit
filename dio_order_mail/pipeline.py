"""Safe post-invoice contact, invitation and inbound .eml bundle custody.

All inputs that might be customer-originated are treated as untrusted. This module
never sends email, invoices, unlocks production, verifies payment or inspects files.
"""
from __future__ import annotations

import email
from email import policy
from email.utils import parseaddr
from pathlib import Path
from dataclasses import dataclass
from datetime import datetime, timezone
import hashlib
import hmac
import json
import os
import re
import secrets
import tempfile
from typing import Any
from html import escape

MAX_EMAIL_BYTES = 35 * 1024 * 1024
MAX_FILES = 12
MAX_SINGLE_DOCX = 15 * 1024 * 1024
MAX_TOTAL_BYTES = 60 * 1024 * 1024
ID_RE = re.compile(r'^(?:CASE|ORD|INV|VWC)-[A-Z0-9-]{8,45}$')

class OrderMailError(ValueError):
    pass


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def validate_id(value: str) -> str:
    value = str(value).strip()
    if not ID_RE.fullmatch(value):
        raise OrderMailError('invalid order reference')
    return value


def normalize_email(value: str) -> str:
    text = str(value).strip()
    name, addr = parseaddr(text)
    if name or addr != text or len(text) > 254 or text.count('@') != 1:
        raise OrderMailError('invalid customer email address')
    if any(c.isspace() for c in addr) or any(c in addr for c in '\r\n<>'):
        raise OrderMailError('invalid customer email address')
    local, domain = addr.rsplit('@', 1)
    if not local or '.' not in domain or domain.startswith('.') or domain.endswith('.'):
        raise OrderMailError('invalid customer email address')
    return addr.lower()


def safe_name(value: str, limit: int = 140) -> str:
    value = str(value).strip()
    if not value or len(value) > limit or any(ord(c) < 32 for c in value):
        raise OrderMailError('invalid contact name')
    return value


def _atomic_json(path: Path, content: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temp = tempfile.mkstemp(dir=path.parent, prefix='.pending-', suffix='.json')
    try:
        with os.fdopen(fd, 'w', encoding='utf-8') as f:
            json.dump(content, f, indent=2, sort_keys=True)
            f.flush()
            os.fsync(f.fileno())
        os.replace(temp, path)
    finally:
        if os.path.exists(temp):
            os.unlink(temp)


def create_contact_request(root: Path, *, case_id: str, order_id: str,
                           invoice_id: str, customer_name: str, customer_email: str,
                           consent: bool, organisation: str = '') -> dict[str, Any]:
    """Create INTERNAL contact record; outside code must verify canonical case bindings."""
    if consent is not True:
        raise OrderMailError('customer consent to order correspondence is required')
    case_id, order_id, invoice_id = map(validate_id, (case_id, order_id, invoice_id))
    customer_name = safe_name(customer_name)
    customer_email = normalize_email(customer_email)
    if organisation:
        organisation = safe_name(organisation)
    folder = Path(root) / case_id
    path = folder / 'contact.json'
    record = {'schema': 'dio.vesper.order_contact.v1', 'case_id': case_id,
              'order_id': order_id, 'invoice_id': invoice_id,
              'customer_name': customer_name, 'customer_email': customer_email,
              'organisation': organisation, 'consent': True, 'recorded_at': utc_now(),
              'identity_verified': False, 'mail_sent': False, 'payment_verified': False,
              'production_authorized': False, 'stage': 'AWAITING_OPERATOR_EMAIL_APPROVAL'}
    if path.exists():
        previous = json.loads(path.read_text())
        if any(previous.get(x) != record[x] for x in ('case_id', 'order_id', 'invoice_id')):
            raise OrderMailError('contact record belongs to a different order')
    _atomic_json(path, record)
    return record


def prepare_invitation(root: Path, *, case_id: str, order_id: str, invoice_id: str,
                       customer_email: str, resume_url: str, from_email: str,
                       reply_to: str, max_files: int = 12, max_pages: int = 180) -> dict[str, Any]:
    """Prepare content only. Caller must run the existing governed email send flow."""
    for x in (case_id, order_id, invoice_id):
        validate_id(x)
    customer_email, from_email, reply_to = map(normalize_email, (customer_email, from_email, reply_to))
    if not resume_url.startswith('https://dioworkflows.co.za/vesper-intake.html#resume='):
        raise OrderMailError('resume URL must be a canonical HTTPS single-use invitation')
    if max_files != 12 or max_pages != 180:
        raise OrderMailError('graduation invoice scope must remain 12 documents/180 pages')
    contact = json.loads((Path(root) / case_id / 'contact.json').read_text())
    if (contact['order_id'], contact['invoice_id'], contact['customer_email']) != (order_id, invoice_id, customer_email):
        raise OrderMailError('requested invitation does not match customer-approved contact')
    subject = f'DIO Document Studio | Send your DOCX bundle | {order_id}'
    token = secrets.token_urlsafe(24)
    # Correlation token is not an authorization token. It helps locate a reply.
    correlation = 'DIO-REPLY-' + token
    plain = (f'Hello {contact["customer_name"]},\n\n'
             f'Your DIO Document Studio order {order_id} has an issued invoice {invoice_id}.\n'
             f'Please reply to this email with your editable DOCX files attached (up to {max_files} files, '
             f'{max_pages} pages combined). You may also securely resume your original Vesper conversation:\n'
             f'{resume_url}\n\n'
             f'Include this reference in your reply: {correlation}\n'
             'Your documents are quarantined upon receipt. No payment is verified, and no production begins '
             'until separate approval. If your files exceed the email attachment limit, use the secure '
             'upload route or request a governed alternative.\n\nDIO Workflows')
    html = ('<div style="font:16px/1.6 system-ui,Arial,sans-serif;max-width:660px;margin:auto">'
            '<div style="background:#101b22;color:#f4deb0;padding:22px;border-radius:12px 12px 0 0">'
            '<strong style="font-size:25px">DIO Workflows</strong><div>Document Studio · Secure order intake</div></div>'
            '<div style="padding:24px;border:1px solid #d6dde1">'
            f'<p>Hello {escape(contact["customer_name"])},</p>'
            f'<p>Your accepted order <b>{escape(order_id)}</b> is ready for document submission. '
            f'Invoice: <b>{escape(invoice_id)}</b>.</p>'
            f'<p>Simply <b>reply to this email</b> with your editable DOCX files attached. '
            'The accepted scope is up to <b>12 documents and 180 pages combined</b>.</p>'
            f'<p><a href="{escape(resume_url,quote=True)}" style="background:#192c37;color:white;'
            'padding:12px 20px;text-decoration:none;border-radius:6px">Resume secure Vesper conversation</a></p>'
            f'<p>Reply reference: <code>{escape(correlation)}</code></p>'
            '<p><small>Received attachments remain quarantined. Payment and production require separate '
            'verification and authorization.</small></p></div></div>')
    intent = {'schema': 'dio.vesper.order_mail_intent.v1', 'case_id': case_id,
              'order_id': order_id, 'invoice_id': invoice_id, 'to': customer_email,
              'from': from_email, 'reply_to': reply_to, 'subject': subject,
              'body_text': plain, 'body_html': html, 'correlation': correlation,
              'created_at': utc_now(), 'send_approved': False, 'sent': False,
              'send_receipt': None, 'authority_created': False}
    _atomic_json(Path(root) / case_id / 'mail_intent.json', intent)
    return intent


def _safe_docx_filename(name: str) -> str:
    name = str(name)
    if (not name or len(name) > 180 or Path(name).name != name
            or '/' in name or '\\' in name or '\x00' in name
            or not name.lower().endswith('.docx')
            or name.startswith('.') or any(ord(c) < 32 for c in name)):
        raise OrderMailError('unsafe or unsupported attachment filename')
    return name


def stage_reply_eml(root: Path, *, case_id: str, eml_path: Path,
                    sender_email: str | None = None) -> dict[str, Any]:
    """Operator-led .eml import into quarantine. Never parses Office contents.

    Correlation plus sender address must match the approved invitation. Even then,
    message content remains untrusted and only quarantine custody is recorded.
    """
    case_id = validate_id(case_id)
    folder = Path(root) / case_id
    intent = json.loads((folder / 'mail_intent.json').read_text())
    contact = json.loads((folder / 'contact.json').read_text())
    if not intent.get('sent') or not intent.get('send_receipt'):
        raise OrderMailError('the approved email must have a verified send receipt before reply ingest')
    eml_path = Path(eml_path)
    if eml_path.stat().st_size > MAX_EMAIL_BYTES:
        raise OrderMailError('email exceeds custody size limit')
    raw = eml_path.read_bytes()
    message = email.message_from_bytes(raw, policy=policy.default)
    sender = normalize_email(parseaddr(str(message.get('From', '')))[1])
    if sender_email is not None and sender != normalize_email(sender_email):
        raise OrderMailError('reported sender does not match message From')
    if sender != contact['customer_email']:
        raise OrderMailError('sender is not the approved order contact')
    subject = str(message.get('Subject', ''))
    text_parts = [subject]
    for part in message.walk():
        if part.get_content_type() == 'text/plain' and not part.get_filename():
            try:
                text_parts.append(part.get_content())
            except (UnicodeError, ValueError):
                pass
    if not any(intent['correlation'] in piece for piece in text_parts):
        raise OrderMailError('order reply correlation missing')
    staged = []
    total = 0
    for part in message.walk():
        if not part.get_filename():
            continue
        name = _safe_docx_filename(part.get_filename())
        content = part.get_payload(decode=True)
        if not isinstance(content, bytes) or not content or len(content) > MAX_SINGLE_DOCX:
            raise OrderMailError('invalid or oversized DOCX attachment')
        total += len(content)
        if total > MAX_TOTAL_BYTES:
            raise OrderMailError('DOCX bundle too large')
        if not content.startswith(b'PK\x03\x04'):
            raise OrderMailError('file is not a ZIP-based DOCX candidate')
        staged.append((name, content, hashlib.sha256(content).hexdigest()))
    if not staged or len(staged) > MAX_FILES:
        raise OrderMailError('reply must contain 1 to 12 DOCX files')
    # Dedup the same source email by its bytes, not by user-supplied Message-ID.
    receipt_id = hashlib.sha256(raw).hexdigest()
    destination = folder / 'email_quarantine' / receipt_id
    receipt_path = destination / 'receipt.json'
    if receipt_path.exists():
        return json.loads(receipt_path.read_text())
    destination.mkdir(parents=True, exist_ok=True)
    files = []
    for idx, (name, content, digest) in enumerate(staged, 1):
        safe_path = destination / f'{idx:02d}-{digest[:16]}.docx'
        with safe_path.open('xb') as fp:
            fp.write(content)
        os.chmod(safe_path, 0o600)
        files.append({'filename': name, 'quarantine_path': str(safe_path),
                      'sha256': digest, 'size_bytes': len(content),
                      'malware_clearance': False, 'content_inspected': False,
                      'canonical_custody_imported': False})
    receipt = {'schema': 'dio.vesper.email_quarantine_receipt.v1',
               'case_id': case_id, 'order_id': contact['order_id'],
               'invoice_id': contact['invoice_id'], 'source': 'operator_eml_import',
               'received_at': utc_now(), 'email_sha256': receipt_id,
               'files': files, 'file_count': len(files), 'total_bytes': total,
               'canonical_custody_imported': False, 'processing_authorized': False,
               'payment_verified': False, 'page_count_verified': False,
               'state': 'EMAIL_QUARANTINE_PENDING_CANONICAL_CUSTODY_REVIEW'}
    _atomic_json(receipt_path, receipt)
    return receipt
