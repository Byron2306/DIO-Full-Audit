"""DIO Brevo transport. Delivery authority belongs to the caller.

This module cannot approve mail, consume a mail intent, or
decide whether customer acceptance or invoicing is permitted.
"""
from __future__ import annotations

import os
import re
import smtplib
import ssl
from email.message import EmailMessage

HOST = "smtp-relay.brevo.com"
PORT = 587
SENDER = "vesper@dioworkflows.co.za"


class BrevoTransportError(RuntimeError):
    pass


def _recipient(value: str) -> str:
    address = str(value).strip()
    if (
        not re.fullmatch(r"[^@\s<>]+@[^@\s<>]+\.[^@\s<>]+", address)
        or "\r" in address
        or "\n" in address
    ):
        raise BrevoTransportError("invalid recipient")
    return address


def compose(recipient: str, subject: str, body: str) -> EmailMessage:
    recipient = _recipient(recipient)
    if not isinstance(subject, str) or not subject.strip():
        raise BrevoTransportError("subject required")
    if "\r" in subject or "\n" in subject:
        raise BrevoTransportError("invalid subject")
    if not isinstance(body, str) or not body.strip():
        raise BrevoTransportError("body required")

    msg = EmailMessage()
    msg["From"] = f"DIO Workflows Vesper <{SENDER}>"
    msg["To"] = recipient
    reply_to = os.environ.get("DIO_VESPER_REPLY_TO", "").strip()
    if reply_to:
        msg["Reply-To"] = _recipient(reply_to)
    msg["Subject"] = subject
    msg.set_content(body)
    from experiments.vesper_recovery.v11.dio_email_brand import LOGO, render_html
    msg.add_alternative(render_html(body), subtype="html")
    msg.get_payload()[-1].add_related(
        LOGO.read_bytes(), maintype="image", subtype="png",
        cid="<dio-logo>", disposition="inline"
    )
    return msg


def submit(
    recipient: str,
    subject: str,
    body: str,
    *,
    smtp_factory=smtplib.SMTP,
) -> dict:
    """Submit only. No guarantee of recipient delivery.

    Caller must first establish exclusive, durable send authority.
    Never automatically retry an exception from this function.
    """
    login = os.environ.get("DIO_SMTP_USERNAME", "").strip()
    key = os.environ.get("DIO_SMTP_PASSWORD", "")
    if not login or not key:
        raise BrevoTransportError("SMTP credentials unavailable")

    msg = compose(recipient, subject, body)

    with smtp_factory(HOST, PORT, timeout=20) as smtp:
        smtp.ehlo()
        smtp.starttls(context=ssl.create_default_context())
        smtp.ehlo()
        smtp.login(login, key)
        refused = smtp.send_message(msg)

    if refused:
        raise BrevoTransportError("SMTP rejected recipient")

    return {
        "provider": "brevo",
        "transport": "smtp_starttls",
        "submission_state": "accepted",
        "delivery_state": "unconfirmed",
        "sender": SENDER,
        "recipient": msg["To"],
        "real_email_submitted": True,
    }
