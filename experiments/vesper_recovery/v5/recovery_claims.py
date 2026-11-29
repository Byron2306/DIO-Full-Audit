"""Vesper v5: exclusive recovery claims.

STAGING ONLY. No credential issuance or production mutation.
"""
import hashlib
import hmac
import sqlite3
import time

from products import vesper_web_chat as web


class ClaimRefused(Exception):
    pass


SCHEMA = """
CREATE TABLE IF NOT EXISTS recovery_claims (
    authorization_id TEXT PRIMARY KEY,
    conversation_digest TEXT NOT NULL,
    expected_token_hash TEXT NOT NULL,
    expires_at INTEGER NOT NULL,
    status TEXT NOT NULL CHECK (
        status IN ('CLAIMED', 'REVOKED', 'EXPIRED')
    )
);

CREATE UNIQUE INDEX IF NOT EXISTS one_active_recovery
ON recovery_claims(conversation_digest)
WHERE status='CLAIMED';
"""


class RecoveryClaims:
    def __init__(self, database, state_root, verifier):
        self.database = database
        self.state_root = state_root
        self.verifier = verifier

        with self.connect() as db:
            db.executescript(SCHEMA)

    def connect(self):
        db = sqlite3.connect(self.database, timeout=10)
        db.execute("PRAGMA busy_timeout=10000")
        return db

    def claim(self, authorization_id, cid, *, now=None):
        now = int(time.time()) if now is None else int(now)
        digest = self.verifier.digest(cid)

        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")

            authorization = db.execute(
                """SELECT a.conversation_digest, a.expires_at,
                          a.status, r.outcome
                   FROM recovery_authorizations a
                   JOIN receipts r ON r.receipt_id=a.receipt_id
                   WHERE a.authorization_id=?""",
                (authorization_id,)
            ).fetchone()

            if not authorization:
                raise ClaimRefused("authorization unavailable")

            bound, expiry, status, receipt = authorization

            if (
                not hmac.compare_digest(bound, digest)
                or status != "PREPARED"
                or receipt != "RECOVERY_AUTH_RESERVED"
                or now >= expiry
            ):
                raise ClaimRefused("authorization refused")

            existing = db.execute(
                """SELECT status FROM recovery_claims
                   WHERE authorization_id=?""",
                (authorization_id,)
            ).fetchone()

            if existing:
                raise ClaimRefused("authorization already claimed")

            db.execute(
                """UPDATE recovery_claims
                   SET status='EXPIRED'
                   WHERE status='CLAIMED'
                     AND expires_at<=?""",
                (now,)
            )

            # The real session lock ensures that custody is read
            # consistently while preparing the claim.
            with web._session_lock(self.state_root, cid):
                session = web.load_session(
                    cid, state_root=self.state_root
                )
                expected = str(
                    session.get("public_web_token_sha256") or ""
                )

                if len(expected) != 64:
                    raise ClaimRefused("existing custody unavailable")

                try:
                    db.execute(
                        """INSERT INTO recovery_claims
                           VALUES (?, ?, ?, ?, 'CLAIMED')""",
                        (authorization_id, digest, expected, expiry)
                    )
                except sqlite3.IntegrityError as exc:
                    raise ClaimRefused(
                        "another recovery already controls conversation"
                    ) from exc

        return {
            "authorization_id": authorization_id,
            "status": "CLAIMED",
            "credential_issued": False
        }

    def preflight(self, authorization_id, cid, *, now=None):
        """Validate ownership and unchanged custody before issuance."""
        now = int(time.time()) if now is None else int(now)
        digest = self.verifier.digest(cid)

        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")

            row = db.execute(
                """SELECT c.conversation_digest,
                          c.expected_token_hash,
                          c.expires_at, c.status,
                          a.status, r.outcome
                   FROM recovery_claims c
                   JOIN recovery_authorizations a
                     ON a.authorization_id=c.authorization_id
                   JOIN receipts r ON r.receipt_id=a.receipt_id
                   WHERE c.authorization_id=?""",
                (authorization_id,)
            ).fetchone()

            if not row:
                raise ClaimRefused("claim unavailable")

            bound, expected, expiry, state, auth_state, receipt = row

            if (
                not hmac.compare_digest(bound, digest)
                or state != "CLAIMED"
                or auth_state != "PREPARED"
                or receipt != "RECOVERY_AUTH_RESERVED"
                or now >= expiry
            ):
                raise ClaimRefused("claim inactive or expired")

            with web._session_lock(self.state_root, cid):
                session = web.load_session(
                    cid, state_root=self.state_root
                )
                current = str(
                    session.get("public_web_token_sha256") or ""
                )

                if not hmac.compare_digest(current, expected):
                    raise ClaimRefused(
                        "custody changed since claim was reserved"
                    )

        return {
            "status": "VALIDATED",
            "credential_issued": False
        }

    def revoke(self, authorization_id):
        """Revoke an unissued claim and its authorization."""
        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")

            updated = db.execute(
                """UPDATE recovery_claims
                   SET status='REVOKED'
                   WHERE authorization_id=?
                     AND status='CLAIMED'""",
                (authorization_id,)
            )

            if updated.rowcount != 1:
                raise ClaimRefused("claim cannot be revoked")

            db.execute(
                """UPDATE recovery_authorizations
                   SET status='CANCELLED'
                   WHERE authorization_id=?
                     AND status='PREPARED'""",
                (authorization_id,)
            )

        return {"revoked": True, "credential_issued": False}

    def issue_credential(self, *args, **kwargs):
        raise ClaimRefused(
            "production custody issuance remains disabled"
        )
