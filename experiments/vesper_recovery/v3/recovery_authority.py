"""Vesper v3: one-use, conversation-bound recovery authorization.

Uses the v2 verification database. No token issuance or session writes.
"""
import hmac
import secrets
import sqlite3
import time
from pathlib import Path

AUTH_TTL_SECONDS = 900

SCHEMA = """
CREATE TABLE IF NOT EXISTS recovery_authorizations (
    authorization_id TEXT PRIMARY KEY,
    receipt_id TEXT NOT NULL UNIQUE,
    conversation_digest TEXT NOT NULL,
    created_at INTEGER NOT NULL,
    expires_at INTEGER NOT NULL,
    status TEXT NOT NULL CHECK (
        status IN ('PREPARED', 'COMPLETED', 'CANCELLED')
    )
);
CREATE INDEX IF NOT EXISTS recovery_authorization_lookup
ON recovery_authorizations(conversation_digest, status);
"""

class AuthorityRefused(Exception):
    pass


class RecoveryAuthority:
    def __init__(self, database, verifier):
        self.database = Path(database)
        self.verifier = verifier

        # The verifier's database and the authorization database
        # MUST be the same SQLite database.
        if self.database.resolve() != verifier.database.resolve():
            raise AuthorityRefused(
                "verification and authorization must share one database"
            )

        with self.connect() as db:
            db.executescript(SCHEMA)

    def connect(self):
        db = sqlite3.connect(self.database, timeout=5)
        db.execute("PRAGMA busy_timeout=5000")
        return db

    def prepare(self, receipt_id, conversation_id, *, now=None):
        """Atomically consume a verified receipt for its own conversation.

        PREPARED is not an issued credential.
        """
        if not isinstance(receipt_id, str) or not receipt_id.startswith("VRV-"):
            raise AuthorityRefused("invalid verification receipt")

        if not isinstance(conversation_id, str) or not (
            len(conversation_id) == 20
            and conversation_id.startswith("VWC-")
            and all(c in "0123456789ABCDEF" for c in conversation_id[4:])
        ):
            raise AuthorityRefused("invalid conversation identifier")

        now = int(time.time()) if now is None else int(now)
        digest = self.verifier.digest(conversation_id)

        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")

            row = db.execute(
                """SELECT r.request_id, r.verified_at, r.outcome,
                          c.conversation_digest, c.status
                   FROM receipts r
                   JOIN challenges c ON c.request_id = r.request_id
                   WHERE r.receipt_id = ?""",
                (receipt_id,)
            ).fetchone()

            if row is None:
                raise AuthorityRefused("verification unavailable")

            request_id, verified_at, outcome, bound_digest, status = row

            if status != "VERIFIED" or outcome != "VERIFIED_NO_CREDENTIAL":
                raise AuthorityRefused("verification not eligible")

            if not hmac.compare_digest(digest, bound_digest):
                raise AuthorityRefused("conversation binding refused")

            if now < verified_at or now >= verified_at + AUTH_TTL_SECONDS:
                raise AuthorityRefused("verification authorization expired")

            authorization_id = "VRA-" + secrets.token_hex(16).upper()

            # Compare-and-set: exactly one claimant may consume the receipt.
            updated = db.execute(
                """UPDATE receipts
                   SET outcome='RECOVERY_AUTH_RESERVED'
                   WHERE receipt_id=?
                     AND outcome='VERIFIED_NO_CREDENTIAL'""",
                (receipt_id,)
            )

            if updated.rowcount != 1:
                raise AuthorityRefused("receipt already consumed")

            db.execute(
                """INSERT INTO recovery_authorizations
                   (authorization_id, receipt_id, conversation_digest,
                    created_at, expires_at, status)
                   VALUES (?, ?, ?, ?, ?, 'PREPARED')""",
                (
                    authorization_id,
                    receipt_id,
                    digest,
                    now,
                    now + AUTH_TTL_SECONDS
                )
            )

        return {
            "authorization_id": authorization_id,
            "status": "PREPARED",
            "credential_issued": False,
            "conversation_bound": True
        }

    def inspect(self, authorization_id):
        with self.connect() as db:
            row = db.execute(
                """SELECT status, expires_at
                   FROM recovery_authorizations
                   WHERE authorization_id=?""",
                (authorization_id,)
            ).fetchone()

        if not row:
            raise AuthorityRefused("authorization unavailable")

        return {
            "status": row[0],
            "expires_at": row[1],
            "credential_issued": False
        }

    def issue_credential(self, *args, **kwargs):
        raise AuthorityRefused(
            "credential issuance not implemented or authorized"
        )
