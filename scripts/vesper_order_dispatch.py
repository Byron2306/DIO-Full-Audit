#!/usr/bin/env python3
"""Vesper order invitation, operator-only one-shot Brevo transport.

Invoke from DIO repository root. No HTTP endpoint, no automated sending.
The operator must explicitly confirm every real submission.
"""
from __future__ import annotations
import argparse
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import sys
from urllib.parse import urlsplit, parse_qs

CASE_ID = "CASE-53EE6AC50F06020C97D7"
CONVERSATION_ID = "VWC-9612924D87A1632A"
ORDER_ID = "ORD-A230ABAB3F24E526AAD9"
INVOICE_ID = "INV-20261105-96E748CC"
RECIPIENT = "buntbyron1@gmail.com"
REPLY_TO = "dio_workflows@outlook.com"
SENDER = "vesper@dioworkflows.co.za"
LINK_BASE = "https://dioworkflows.co.za/vesper-intake.html#resume="


def read_json(p: Path):
    return json.loads(p.read_text(encoding="utf-8"))


def atomic_json(p: Path, obj: dict):
    from tempfile import NamedTemporaryFile
    p.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile("w", dir=p.parent, prefix=".pending-", delete=False) as f:
        temp = Path(f.name)
        os.fchmod(f.fileno(), 0o600)
        json.dump(obj, f, indent=2, sort_keys=True)
        f.write("\n")
        f.flush()
        os.fsync(f.fileno())
    os.replace(temp, p)


def validate_contact(contact):
    required = {"case_id": CASE_ID, "order_id": ORDER_ID,
                "invoice_id": INVOICE_ID, "customer_email": RECIPIENT}
    for field, expected in required.items():
        if contact.get(field) != expected:
            raise ValueError(f"REFUSE: unexpected {field}")
    if contact.get("consent") is not True or contact.get("mail_sent") is not False:
        raise ValueError("REFUSE: consent missing or an invitation already recorded")
    if contact.get("stage") != "AWAITING_OPERATOR_EMAIL_APPROVAL":
        raise ValueError("REFUSE: correspondence not awaiting operator approval")
    if not str(contact.get("customer_name") or "").strip():
        raise ValueError("REFUSE: customer name missing")


def validate_lineage(repo: Path, state: Path):
    from presence_core.customer_cases import load_case
    from commerce.invoices import load_invoice
    case = load_case(state / "presence", CASE_ID)
    if not case:
        raise ValueError("REFUSE: original case missing")
    comm = case.get("commercial") or {}
    order = case.get("final_order") or {}
    quote = ((comm.get("quote_result") or {}).get("quote") or {})
    if (order.get("order_id") != ORDER_ID or
            order.get("accepted_quote_id") != quote.get("quote_id") or
            comm.get("invoice_id") != INVOICE_ID or
            comm.get("invoice_state") != "issued"):
        raise ValueError("REFUSE: accepted order/invoice binding mismatch")
    invoice = load_invoice(repo, INVOICE_ID)
    lineage = invoice.get("lineage") or {}
    if (invoice.get("state") != "issued" or
            lineage.get("case_id") != CASE_ID or
            lineage.get("order_id") != ORDER_ID or
            lineage.get("quote_id") != quote.get("quote_id") or
            invoice.get("currency") != "ZAR" or
            invoice.get("total_minor") != 180000):
        raise ValueError("REFUSE: invoice is not the exact accepted ZAR 1800 order")
    session_path = state / "vesper" / "web_chat" / CONVERSATION_ID / "SESSION.json"
    session = read_json(session_path)
    if session.get("canonical_case_id") != CASE_ID:
        raise ValueError("REFUSE: original Vesper conversation not bound to case")
    return quote


def verify_resume_link(url):
    if not url.startswith(LINK_BASE):
        raise ValueError("REFUSE: resume URL mismatch")
    parsed = urlsplit(url)
    if (parsed.scheme != "https" or parsed.netloc != "dioworkflows.co.za" or
        parsed.path != "/vesper-intake.html" or parsed.query or
        not re.fullmatch(r"resume=[A-Za-z0-9_-]{40,64}", parsed.fragment)):
        raise ValueError("REFUSE: noncanonical invitation URL")


def load_smtp_secret_file(path: Path):
    import shlex
    if not path.is_file() or (path.stat().st_mode & 0o077):
        raise ValueError("REFUSE: SMTP secret file missing or has unsafe permissions")
    allowed = {"DIO_SMTP_USERNAME", "DIO_SMTP_PASSWORD"}
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("export "):
            line = line[7:]
        key, separator, value = line.partition("=")
        if separator and key.strip() in allowed:
            try:
                decoded = shlex.split(value, comments=False)
            except ValueError as e:
                raise ValueError("REFUSE: unreadable SMTP env value") from e
            if len(decoded) != 1:
                raise ValueError("REFUSE: invalid SMTP env value")
            os.environ.setdefault(key.strip(), decoded[0])
    for key in allowed:
        if not os.environ.get(key):
            raise ValueError("REFUSE: missing SMTP credentials")


def operator_action(repo: Path, *, send: bool, stdin=input):
    from presence_core.config import state_base
    from dio_order_mail.pipeline import prepare_invitation
    from products.vesper_resume_invites import issue
    from experiments.vesper_recovery.v15.canonical_dispatch import CanonicalMailDispatch
    from experiments.vesper_recovery.v11.brevo_transport import submit

    state = state_base(repo)
    case_root = state / "vesper_order_correspondence" / CASE_ID
    contact_path = case_root / "contact.json"
    dispatch_path = case_root / "outbound_dispatch.json"
    intent_path = case_root / "mail_intent.json"
    contact = read_json(contact_path)
    validate_contact(contact)
    validate_lineage(repo, state)
    if dispatch_path.exists() or intent_path.exists():
        raise ValueError("REFUSE: invitation attempt already exists; review previous attempt manually")

    print("ORDER:", ORDER_ID)
    print("INVOICE:", INVOICE_ID)
    print("TO:", RECIPIENT)
    print("FROM:", SENDER)
    print("REPLY-TO:", REPLY_TO)
    print("SCOPE: 12 DOCX, maximum 180 pages; no payment/production authorization")
    print("CONSENT: recorded; identity: unverified")
    if not send:
        print("DRY_RUN_PASS: no invitation issued, no mail intent created, no SMTP")
        return

    # Confirm human authority before minting the expiring token or modifying state.
    phrase = f"SEND {ORDER_ID} TO {RECIPIENT}"
    if stdin(f"Type exactly '{phrase}' to approve real outbound SMTP: ") != phrase:
        raise ValueError("REFUSE: operator did not approve real email")

    load_smtp_secret_file(Path.home() / ".config/dio/brevo-smtp.env")
    os.environ["DIO_VESPER_REPLY_TO"] = REPLY_TO
    # The reservation is persisted BEFORE any token or SMTP action. If any
    # subsequent stage fails, no automatic retry is permitted.
    atomic_json(dispatch_path, {"stage": "RESERVED_UNCERTAIN", "case_id": CASE_ID,
                                "order_id": ORDER_ID, "invoice_id": INVOICE_ID,
                                "recipient": RECIPIENT, "auto_retry": False})
    try:
        token = issue(repo / "state" / "vesper" / "resume_invites.sqlite3",
                      CONVERSATION_ID, RECIPIENT, ttl_seconds=3600)
        url = LINK_BASE + token
        verify_resume_link(url)
        mail = prepare_invitation(state / "vesper_order_correspondence",
                                  case_id=CASE_ID, order_id=ORDER_ID, invoice_id=INVOICE_ID,
                                  customer_email=RECIPIENT, resume_url=url,
                                  from_email=SENDER, reply_to=REPLY_TO)
        dispatcher = CanonicalMailDispatch(state / "vesper_order_dispatch")
        payload = {"purpose": "customer_order_document_submission", "risk": "reviewed_external_send",
                   "case_id": CASE_ID, "order_id": ORDER_ID, "invoice_id": INVOICE_ID,
                   "conversation_id": CONVERSATION_ID, "recipient": RECIPIENT,
                   "subject": mail["subject"], "body": mail["body_text"],
                   "body_html": None, "attachments": []}
        mid = dispatcher.prepare(payload)
        intent = dispatcher.load(mid)
        sha = (intent.get("brevo_review") or {}).get("content_sha256")
        if not sha:
            raise ValueError("REFUSE: governed content review hash missing")
        atomic_json(dispatch_path, {"stage": "DISPATCH_RESERVED_UNCERTAIN",
                                    "mail_intent_id": mid, "review_sha256": sha,
                                    "case_id": CASE_ID, "order_id": ORDER_ID,
                                    "auto_retry": False})
        # Canonical one-shot reservation precedes the injected SMTP call.
        receipt = dispatcher.dispatch_reviewed_once(mid, sha, RECIPIENT, submit)
        if receipt.get("submission_state") != "accepted" or receipt.get("recipient") != RECIPIENT:
            raise ValueError("REFUSE: SMTP receipt did not confirm provider acceptance")
        # This records transport acceptance, NOT actual delivery or identity proof.
        mail.update({"sent": True, "send_approved": True, "send_receipt": receipt,
                     "canonical_mail_intent_id": mid})
        atomic_json(intent_path, mail)
        contact.update({"mail_sent": True, "stage": "AWAITING_DOCUMENT_BUNDLE"})
        atomic_json(contact_path, contact)
        atomic_json(dispatch_path, {"stage": "SMTP_ACCEPTED_DELIVERY_UNCONFIRMED",
                                    "mail_intent_id": mid, "review_sha256": sha,
                                    "case_id": CASE_ID, "order_id": ORDER_ID,
                                    "recipient": RECIPIENT, "auto_retry": False})
        print("SMTP_ACCEPTED=PASS")
        print("DELIVERY_CONFIRMED=NO")
        print("CANONICAL_MAIL_INTENT_ID=", mid)
        print("REPLY_CORRELATION=", mail["correlation"])
        print("RESUME_TOKEN=REDACTED")
        print("PAYMENT_VERIFIED=NO")
        print("PRODUCTION_AUTHORIZED=NO")
    except Exception as exc:
        # Deliberately preserve reserved state, never reissue this email automatically.
        print("DISPATCH_HELD_OR_UNCERTAIN; DO NOT RETRY WITHOUT RECONCILING PROVIDER RECORDS",
              file=sys.stderr)
        raise


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", type=Path, required=True)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--preview", action="store_true", help="read-only preflight, no email")
    group.add_argument("--send", action="store_true", help="explicit operator-approved real Brevo send")
    args = parser.parse_args()
    repo = args.repo.resolve()
    if not (repo / "dio_order_mail/pipeline.py").is_file():
        parser.error("DIO repository with correspondence module required")
    sys.path.insert(0, str(repo))
    from presence_core.config import state_base
    # Single-operator process lock, independent of dispatcher SQLite governor.
    lock_path = state_base(repo) / "vesper_order_correspondence" / CASE_ID / "outbound.lock"
    lock_path.parent.mkdir(parents=True, exist_ok=True)
    with lock_path.open("a+") as lock:
        fcntl.flock(lock.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        operator_action(repo, send=args.send)

if __name__ == "__main__":
    main()
