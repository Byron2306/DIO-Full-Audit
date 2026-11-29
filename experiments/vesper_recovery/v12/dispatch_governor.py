"""Staged DIO outbound mail governor.

No production service registration. No authority to create approvals.
An existing mail intent must already be approved.
"""
from __future__ import annotations

import hashlib
import hmac
import json
import sqlite3
from datetime import datetime, timezone
from contextlib import contextmanager
from pathlib import Path


class DispatchRefused(RuntimeError):
    pass


def content_digest(intent):
    """Bind review to recipient, subject, body, and attachments."""
    fields = {
        "recipient": intent.get("recipient"),
        "subject": intent.get("subject"),
        "body": intent.get("body"),
        "body_html": intent.get("body_html"),
        "body_path": intent.get("body_path"),
        "attachments": intent.get("attachments", []),
        "purpose": intent.get("purpose"),
        "case_id": intent.get("case_id"),
        "quote_id": intent.get("quote_id"),
        "conversation_id": intent.get("conversation_id"),
    }
    raw = json.dumps(
        fields, sort_keys=True, separators=(",", ":")
    ).encode()
    return hashlib.sha256(raw).hexdigest()


class DispatchGovernor:
    def __init__(self, database: Path):
        self.database = Path(database)
        self.database.parent.mkdir(parents=True, exist_ok=True)
        with self._connect() as db:
            db.execute("""
                CREATE TABLE IF NOT EXISTS dispatch (
                    intent_id TEXT PRIMARY KEY,
                    review_sha TEXT NOT NULL,
                    state TEXT NOT NULL,
                    provider_receipt TEXT,
                    updated_at TEXT NOT NULL
                )
            """)

    @contextmanager
    def _connect(self):
        db = sqlite3.connect(
            self.database, timeout=15, isolation_level=None
        )
        try:
            db.execute("PRAGMA busy_timeout=15000")
            with db:
                yield db
        finally:
            db.close()

    @staticmethod
    def _time():
        return datetime.now(timezone.utc).isoformat()

    def prepare_review(self, intent):
        """Register exactly one review snapshot per mail intent."""
        intent_id = str(intent.get("mail_intent_id") or "")
        if not intent_id.startswith("MAIL-"):
            raise DispatchRefused("invalid mail intent identity")
        if intent.get("send_state") not in {"draft", "approved"}:
            raise DispatchRefused("intent cannot enter review")

        digest = content_digest(intent)

        with self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            existing = db.execute(
                "SELECT review_sha FROM dispatch WHERE intent_id=?",
                (intent_id,)
            ).fetchone()

            if existing:
                if existing[0] != digest:
                    raise DispatchRefused("review content changed")
                return digest

            db.execute("""
                INSERT INTO dispatch
                (intent_id, review_sha, state, updated_at)
                VALUES (?, ?, 'reviewed', ?)
            """, (intent_id, digest, self._time()))
            db.commit()
        return digest

    def _check_approval(self, intent, token):
        approval = intent.get("approval") or {}
        if intent.get("send_state") != "approved":
            raise DispatchRefused("intent not approved")
        if approval.get("state") != "approved":
            raise DispatchRefused("approval unavailable")

        expected = str(approval.get("token_sha256") or "")
        actual = hashlib.sha256(token.encode()).hexdigest()

        if not expected or not hmac.compare_digest(expected, actual):
            raise DispatchRefused("approval token invalid")

        try:
            expiry = datetime.fromisoformat(
                str(approval.get("expires_at") or "").replace(
                    "Z", "+00:00"
                )
            )
            if expiry.tzinfo is None:
                raise ValueError("timezone required")
        except ValueError as exc:
            raise DispatchRefused("invalid approval expiry") from exc

        if datetime.now(timezone.utc) >= expiry:
            raise DispatchRefused("approval expired")

    def dispatch(self, intent, approval_token, send):
        """Reserve before network I/O, never automatically retry."""
        self._check_approval(intent, approval_token)
        intent_id = intent["mail_intent_id"]
        digest = content_digest(intent)

        with self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            record = db.execute("""
                SELECT review_sha, state FROM dispatch
                WHERE intent_id=?
            """, (intent_id,)).fetchone()

            if not record:
                raise DispatchRefused("review snapshot missing")
            if record[0] != digest:
                raise DispatchRefused("review content mismatch")
            if record[1] != "reviewed":
                raise DispatchRefused(
                    "dispatch already reserved: " + record[1]
                )

            db.execute("""
                UPDATE dispatch
                SET state='submission_uncertain', updated_at=?
                WHERE intent_id=?
            """, (self._time(), intent_id))
            db.commit()

        # Irreversible external boundary. A failure stays uncertain.
        result = send(
            intent["recipient"],
            intent["subject"],
            intent["body"],
        )

        if result.get("submission_state") != "accepted":
            raise DispatchRefused("provider did not confirm acceptance")

        receipt = {
            "provider": result.get("provider"),
            "submission_state": "accepted",
            "delivery_state": "unconfirmed",
            "intent_id": intent_id,
            "content_sha256": digest,
            "accepted_at": self._time(),
        }

        with self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            db.execute("""
                UPDATE dispatch SET state='smtp_accepted',
                    provider_receipt=?, updated_at=?
                WHERE intent_id=? AND state='submission_uncertain'
            """, (
                json.dumps(receipt, sort_keys=True),
                self._time(), intent_id,
            ))
            db.commit()

        return receipt

    def state(self, intent_id):
        with self._connect() as db:
            row = db.execute("""
                SELECT state FROM dispatch WHERE intent_id=?
            """, (intent_id,)).fetchone()
        return row[0] if row else "not_registered"
