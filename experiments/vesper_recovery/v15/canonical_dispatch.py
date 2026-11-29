"""Staged canonical Brevo dispatch for DIO mail intents.

No public endpoint or autonomous send permission.
All tests must use an isolated intent directory and fake sender.
"""
from __future__ import annotations

from scripts.mail_dispatch_lock import mail_dispatch_lock
import json
from contextlib import contextmanager
from pathlib import Path

from scripts.manage_mail_intent import (
    approve_intent, create_intent_from_payload,
    intent_path, read_json, write_json,
)
from experiments.vesper_recovery.v12.dispatch_governor import (
    DispatchGovernor,
)
from experiments.vesper_recovery.v13.mail_contract import (
    reviewed_snapshot, verify_review,
)


class CanonicalMailDispatch:
    def __init__(self, root: Path):
        self.root = Path(root)
        self.intents = self.root / "mail_intents"
        self.intents.mkdir(parents=True, exist_ok=True)
        self.events = self.root / "mail_events.jsonl"
        self.governor = DispatchGovernor(
            self.root / "brevo_dispatch.sqlite3"
        )

    @contextmanager
    def locked(self, mid):
        with mail_dispatch_lock(self.intents, mid):
            yield

    def load(self, mid):
        return read_json(intent_path(self.intents, mid))

    def prepare(self, payload):
        intent = create_intent_from_payload(
            payload, self.intents, self.events
        )
        mid = intent["mail_intent_id"]
        with self.locked(mid):
            intent = self.load(mid)
            review = reviewed_snapshot(intent)
            self.governor.prepare_review(intent)
            intent["brevo_review"] = review
            write_json(intent_path(self.intents, mid), intent)
        return mid

    def approve(self, mid):
        with self.locked(mid):
            intent = self.load(mid)
            if not intent.get("brevo_review"):
                raise ValueError("Brevo review missing")
            _, token = approve_intent(
                mid, self.intents, self.events, 5
            )
            return token

    def dispatch_reviewed_once(self, mid, expected_sha, expected_recipient, send):
        """Approve and reserve one reviewed message under the shared lock.

        The caller must independently authenticate the human operator.
        `send` is an injected transport; this method grants no HTTP authority.
        """
        with self.locked(mid):
            intent = self.load(mid)

            if intent.get("send_state") != "draft":
                raise ValueError("REFUSE: mail is no longer a draft")
            if (intent.get("approval") or {}).get("state") != "pending":
                raise ValueError("REFUSE: approval is not pending")
            if intent.get("provider_draft_id"):
                raise ValueError("REFUSE: Outlook provider already selected")

            review = intent.get("brevo_review")
            if not isinstance(review, dict):
                raise ValueError("REFUSE: Brevo review missing")
            if review.get("content_sha256") != expected_sha:
                raise ValueError("REFUSE: reviewed fingerprint mismatch")
            if intent.get("recipient") != expected_recipient:
                raise ValueError("REFUSE: reviewed recipient mismatch")

            verify_review(review, intent)

            # Register an existing dashboard review in the durable
            # SQLite governor before granting submission authority.
            self.governor.prepare_review(intent)

            _, token = approve_intent(
                mid, self.intents, self.events, 5
            )
            approved = self.load(mid)

            def guarded_send(recipient, subject, body):
                # The governor has already committed its one-shot
                # reservation before invoking this function.
                current = self.load(mid)
                current["send_state"] = "submission_uncertain"
                current["brevo_submission"] = {
                    "state": "submission_uncertain",
                    "delivery_state": "unconfirmed",
                    "automatic_retry": False,
                }
                current["approval"]["state"] = "consumed"
                current["approval"]["token_sha256"] = None
                current["approval"]["expires_at"] = None
                write_json(intent_path(self.intents, mid), current)

                # Never retry a failed or ambiguous provider call.
                return send(recipient, subject, body)

            receipt = self.governor.dispatch(
                approved, token, guarded_send
            )

            current = self.load(mid)
            current["send_state"] = "sent"
            current["brevo_submission"] = {
                **receipt,
                "state": "smtp_accepted",
                "delivery_state": "unconfirmed",
                "automatic_retry": False,
            }
            current["approval"]["state"] = "consumed"
            current["approval"]["token_sha256"] = None
            current["approval"]["expires_at"] = None
            write_json(intent_path(self.intents, mid), current)
            return receipt

    def dispatch(self, mid, token, send):
        with self.locked(mid):
            intent = self.load(mid)
            review = intent.get("brevo_review")
            if not isinstance(review, dict):
                raise ValueError("Brevo review missing")
            verify_review(review, intent)

            def guarded_send(recipient, subject, body):
                # This is persisted BEFORE external network I/O.
                current = self.load(mid)
                current["send_state"] = "submission_uncertain"
                current["brevo_submission"] = {
                    "state": "submission_uncertain",
                    "delivery_state": "unconfirmed",
                    "automatic_retry": False,
                }
                write_json(
                    intent_path(self.intents, mid), current
                )
                return send(recipient, subject, body)

            receipt = self.governor.dispatch(
                intent, token, guarded_send
            )

            # SMTP accepted, not recipient delivery confirmed.
            current = self.load(mid)
            current["send_state"] = "sent"
            current["brevo_submission"] = {
                **receipt,
                "delivery_state": "unconfirmed",
                "automatic_retry": False,
            }
            current["approval"]["state"] = "consumed"
            current["approval"]["token_sha256"] = None
            current["approval"]["expires_at"] = None
            write_json(intent_path(self.intents, mid), current)
            return receipt
