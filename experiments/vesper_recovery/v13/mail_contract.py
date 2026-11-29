"""Staged DIO Brevo mail-intent contract validation.

No network, production mutation, or sending authority.
"""
import hashlib
import json
import re

from experiments.vesper_recovery.v11.brevo_transport import compose


class MailContractRefused(ValueError):
    pass


def reviewed_snapshot(intent):
    if not isinstance(intent, dict):
        raise MailContractRefused("mail intent must be an object")

    if intent.get("schema") != "dio.mail_intent.v1":
        raise MailContractRefused("unsupported mail intent schema")

    mid = intent.get("mail_intent_id")
    if not isinstance(mid, str) or not re.fullmatch(
        r"MAIL-[A-Za-z0-9_-]{4,100}", mid
    ):
        raise MailContractRefused("invalid mail intent ID")

    if intent.get("direction") != "outbound":
        raise MailContractRefused("not outbound mail")

    if intent.get("send_state") != "draft":
        raise MailContractRefused("review requires a draft")

    approval = intent.get("approval") or {}
    if approval.get("state") != "pending":
        raise MailContractRefused("review must precede approval")

    if intent.get("attachments"):
        raise MailContractRefused(
            "attachment transport not yet implemented"
        )

    if intent.get("body_path") or intent.get("body_html"):
        raise MailContractRefused(
            "external or HTML body not yet supported"
        )

    recipient = intent.get("recipient")
    subject = intent.get("subject")
    body = intent.get("body")

    if not all(isinstance(x, str) for x in (
        recipient, subject, body
    )):
        raise MailContractRefused("text fields required")

    if not body.strip() or len(body.encode()) > 128 * 1024:
        raise MailContractRefused("invalid message body size")

    try:
        compose(recipient, subject, body)
    except Exception as exc:
        raise MailContractRefused(
            "invalid mail address or headers"
        ) from exc

    content = {
        "mail_intent_id": mid,
        "recipient": recipient,
        "subject": subject,
        "body": body,
        "branded_render_sha256": __import__(
            "experiments.vesper_recovery.v11.dio_email_brand",
            fromlist=["brand_digest"]
        ).brand_digest(body),
        "body_html": None,
        "body_path": None,
        "attachments": [],
        "purpose": intent.get("purpose"),
        "risk": intent.get("risk"),
        "case_id": intent.get("case_id"),
        "quote_id": intent.get("quote_id"),
        "order_id": intent.get("order_id"),
        "conversation_id": intent.get("conversation_id"),
    }

    digest = hashlib.sha256(
        json.dumps(
            content, sort_keys=True,
            separators=(",", ":"), ensure_ascii=False
        ).encode("utf-8")
    ).hexdigest()

    return {
        "schema": "dio.brevo.review_snapshot.v1",
        "mail_intent_id": mid,
        "content_sha256": digest,
        "provider": "brevo",
        "requires_operator_approval": True,
        "external_send_authorized": False,
    }


def verify_review(snapshot, approved_intent):
    candidate = dict(approved_intent)
    candidate["send_state"] = "draft"
    candidate["approval"] = {"state": "pending"}
    current = reviewed_snapshot(candidate)

    if (
        snapshot.get("mail_intent_id")
        != current["mail_intent_id"]
        or snapshot.get("content_sha256")
        != current["content_sha256"]
    ):
        raise MailContractRefused(
            "approved mail differs from reviewed content"
        )

    return True
