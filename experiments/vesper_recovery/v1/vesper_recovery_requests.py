
"""Staged Vesper recovery intake. No credential-issuance authority."""
import hashlib
import hmac
import re
import secrets
import sqlite3
import time
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS recovery_requests (
    request_id TEXT PRIMARY KEY,
    conversation_digest TEXT NOT NULL,
    created_at INTEGER NOT NULL,
    expires_at INTEGER NOT NULL,
    status TEXT NOT NULL CHECK (
        status IN ('PENDING_VERIFICATION', 'EXPIRED', 'CANCELLED')
    )
);
CREATE INDEX IF NOT EXISTS recovery_lookup
ON recovery_requests(conversation_digest, status, expires_at);
"""

CID_PATTERN = re.compile(r"^VWC-[A-F0-9]{16}$")
TTL_SECONDS = 15 * 60


class RecoveryRefused(Exception):
    pass


class RecoveryRequestStore:
    def __init__(self, db_path, secret):
        self.db_path = Path(db_path)
        if not isinstance(secret, bytes) or len(secret) < 32:
            raise RecoveryRefused("strong ledger secret required")
        self.secret = secret
        self.db_path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        with self._connect() as db:
            db.executescript(SCHEMA)

    def _connect(self):
        db = sqlite3.connect(self.db_path, timeout=5)
        db.execute("PRAGMA busy_timeout=5000")
        return db

    def _digest(self, cid):
        return hmac.new(
            self.secret, cid.encode(), hashlib.sha256
        ).hexdigest()

    def request(self, conversation_id, *, now=None):
        """Create one pending request. Never confirm case existence."""
        if not isinstance(conversation_id, str) or not CID_PATTERN.fullmatch(
            conversation_id
        ):
            raise RecoveryRefused("invalid request format")

        now = int(time.time()) if now is None else int(now)
        digest = self._digest(conversation_id)

        with self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            db.execute(
                """UPDATE recovery_requests
                   SET status='EXPIRED'
                   WHERE status='PENDING_VERIFICATION'
                     AND expires_at <= ?""",
                (now,)
            )
            existing = db.execute(
                """SELECT request_id, expires_at
                   FROM recovery_requests
                   WHERE conversation_digest=?
                     AND status='PENDING_VERIFICATION'
                     AND expires_at>?
                   ORDER BY created_at DESC LIMIT 1""",
                (digest, now)
            ).fetchone()

            if existing:
                return {
                    "request_id": existing[0],
                    "expires_at": existing[1],
                    "status": "PENDING_VERIFICATION",
                    "credential_issued": False
                }

            request_id = "VRR-" + secrets.token_hex(16).upper()
            expires_at = now + TTL_SECONDS
            db.execute(
                """INSERT INTO recovery_requests
                   (request_id, conversation_digest,
                    created_at, expires_at, status)
                   VALUES (?, ?, ?, ?, 'PENDING_VERIFICATION')""",
                (request_id, digest, now, expires_at)
            )

        return {
            "request_id": request_id,
            "expires_at": expires_at,
            "status": "PENDING_VERIFICATION",
            "credential_issued": False
        }

    def cancel(self, request_id):
        with self._connect() as db:
            cursor = db.execute(
                """UPDATE recovery_requests SET status='CANCELLED'
                   WHERE request_id=? AND status='PENDING_VERIFICATION'""",
                (request_id,)
            )
        return cursor.rowcount == 1

    def issue_credential(self, *args, **kwargs):
        raise RecoveryRefused(
            "customer verification and issuance are not implemented"
        )
