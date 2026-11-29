"""Vesper v4 isolated, crash-reconcilable custody issuance.

No public endpoints or automatic production authority.
"""
import hashlib
import hmac
import secrets
import sqlite3
import time

from cryptography.fernet import Fernet, InvalidToken
from products import vesper_web_chat as web


SCHEMA = """
CREATE TABLE IF NOT EXISTS recovery_issuances (
    authorization_id TEXT PRIMARY KEY,
    conversation_digest TEXT NOT NULL,
    redemption_digest TEXT NOT NULL,
    previous_token_hash TEXT NOT NULL,
    new_token_hash TEXT NOT NULL,
    encrypted_token BLOB,
    expires_at INTEGER NOT NULL,
    state TEXT NOT NULL CHECK (
        state IN ('PREPARED', 'ISSUED', 'ACKED')
    )
);
"""


class IssuanceRefused(Exception):
    pass


class Issuer:
    def __init__(self, database, state_root, verifier, encryption_key):
        self.database = database
        self.state_root = state_root
        self.verifier = verifier
        self.cipher = Fernet(encryption_key)

        with self.connect() as db:
            db.executescript(SCHEMA)

    def connect(self):
        db = sqlite3.connect(self.database, timeout=5)
        db.execute("PRAGMA busy_timeout=5000")
        return db

    def digest(self, value):
        return self.verifier.digest(value)

    def redeem(self, authorization_id, cid, redemption_secret,
               *, fault=None):
        """One rotation, retriable with the same client-held secret."""
        if (not isinstance(redemption_secret, str)
                or len(redemption_secret) < 40):
            raise IssuanceRefused("strong redemption secret required")

        now = int(time.time())
        cid_digest = self.digest(cid)
        secret_digest = self.digest(redemption_secret)

        # Reserve the exact credential in SQLite BEFORE changing SESSION.json.
        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")

            authorization = db.execute(
                """SELECT a.conversation_digest, a.expires_at, a.status,
                          r.outcome
                   FROM recovery_authorizations a
                   JOIN receipts r ON r.receipt_id=a.receipt_id
                   WHERE a.authorization_id=?""",
                (authorization_id,)
            ).fetchone()

            if not authorization:
                raise IssuanceRefused("authorization unavailable")

            bound_digest, auth_expiry, auth_state, receipt_outcome = authorization

            if not hmac.compare_digest(bound_digest, cid_digest):
                raise IssuanceRefused("conversation mismatch")

            row = db.execute(
                """SELECT redemption_digest, previous_token_hash,
                          new_token_hash, encrypted_token, expires_at, state
                   FROM recovery_issuances
                   WHERE authorization_id=?""",
                (authorization_id,)
            ).fetchone()

            if row is None:
                if (auth_state != "PREPARED"
                        or receipt_outcome != "RECOVERY_AUTH_RESERVED"
                        or now >= auth_expiry):
                    raise IssuanceRefused("authorization unavailable")

                with web._session_lock(self.state_root, cid):
                    session = web.load_session(
                        cid, state_root=self.state_root
                    )
                    previous = str(
                        session.get("public_web_token_sha256") or ""
                    )

                if len(previous) != 64:
                    raise IssuanceRefused("existing custody invalid")

                token = secrets.token_urlsafe(32)
                token_hash = hashlib.sha256(token.encode()).hexdigest()
                encrypted = self.cipher.encrypt(token.encode())
                expiry = now + 86400

                db.execute(
                    """INSERT INTO recovery_issuances
                       VALUES (?, ?, ?, ?, ?, ?, ?, 'PREPARED')""",
                    (
                        authorization_id, cid_digest, secret_digest,
                        previous, token_hash, encrypted, expiry
                    )
                )

                row = (
                    secret_digest, previous, token_hash,
                    encrypted, expiry, "PREPARED"
                )

            stored_secret, previous, target, encrypted, expiry, state = row

            if not hmac.compare_digest(stored_secret, secret_digest):
                raise IssuanceRefused("redemption refused")

            if state == "ACKED":
                raise IssuanceRefused("credential already acknowledged")

            if now >= expiry:
                raise IssuanceRefused("recovery credential expired")

            if encrypted is None:
                raise IssuanceRefused("credential unavailable")

            try:
                token = self.cipher.decrypt(encrypted).decode()
            except (InvalidToken, UnicodeError) as exc:
                raise IssuanceRefused("encrypted credential invalid") from exc

            if not hmac.compare_digest(
                hashlib.sha256(token.encode()).hexdigest(), target
            ):
                raise IssuanceRefused("credential integrity failed")

        if fault == "after_intent":
            raise RuntimeError("SIMULATED_CRASH_AFTER_INTENT")

        # The session lock prevents concurrent changes to this session.
        with web._session_lock(self.state_root, cid):
            session = web.load_session(cid, state_root=self.state_root)
            current = str(session.get("public_web_token_sha256") or "")

            if hmac.compare_digest(current, previous):
                session["public_web_token_sha256"] = target
                session["public_web_token_expires_at"] = expiry
                session["session_fingerprint"] = web._fingerprint({
                    k: v for k, v in session.items()
                    if k != "session_fingerprint"
                })
                web._write_json(
                    web._session_path(self.state_root, cid), session
                )
            elif not hmac.compare_digest(current, target):
                raise IssuanceRefused("conflicting custody change")

        if fault == "after_session_write":
            raise RuntimeError("SIMULATED_CRASH_AFTER_SESSION_WRITE")

        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            updated = db.execute(
                """UPDATE recovery_issuances SET state='ISSUED'
                   WHERE authorization_id=? AND state='PREPARED'""",
                (authorization_id,)
            )
            if updated.rowcount == 0:
                state = db.execute(
                    """SELECT state FROM recovery_issuances
                       WHERE authorization_id=?""",
                    (authorization_id,)
                ).fetchone()
                if not state or state[0] != "ISSUED":
                    raise IssuanceRefused("issuance state changed")

        return {
            "conversation_id": cid,
            "session_token": token,
            "expires_at": expiry,
        }

    def acknowledge(self, authorization_id, cid, redemption_secret):
        """Revoke recovery redelivery after client confirms storage."""
        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute(
                """SELECT conversation_digest, redemption_digest,
                          state, new_token_hash
                   FROM recovery_issuances
                   WHERE authorization_id=?""",
                (authorization_id,)
            ).fetchone()

            if not row:
                raise IssuanceRefused("issuance unavailable")

            bound, stored_secret, state, token_hash = row

            if (not hmac.compare_digest(bound, self.digest(cid))
                    or not hmac.compare_digest(
                        stored_secret, self.digest(redemption_secret)
                    )):
                raise IssuanceRefused("acknowledgement refused")

            if state != "ISSUED":
                raise IssuanceRefused("issuance not awaiting acknowledgement")

            with web._session_lock(self.state_root, cid):
                session = web.load_session(
                    cid, state_root=self.state_root
                )
                if not hmac.compare_digest(
                    str(session.get("public_web_token_sha256") or ""),
                    token_hash
                ):
                    raise IssuanceRefused("custody changed before acknowledgement")

            db.execute(
                """UPDATE recovery_issuances
                   SET state='ACKED', encrypted_token=NULL
                   WHERE authorization_id=? AND state='ISSUED'""",
                (authorization_id,)
            )
            db.execute(
                """UPDATE recovery_authorizations
                   SET status='COMPLETED'
                   WHERE authorization_id=? AND status='PREPARED'""",
                (authorization_id,)
            )

        return {"acknowledged": True, "redelivery_enabled": False}
