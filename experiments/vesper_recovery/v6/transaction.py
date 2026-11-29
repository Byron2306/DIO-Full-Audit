"""Vesper Recovery v6: staged, crash-reconcilable transaction.

Requires v2-v5 ledger schemas. Never invokes production state automatically.
"""
import hashlib
import hmac
import secrets
import sqlite3
import time
from pathlib import Path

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

class TransactionRefused(Exception):
    pass


class RecoveryTransaction:
    def __init__(self, database, state_root, verifier, encryption_key):
        self.database = Path(database)
        self.state_root = Path(state_root)
        self.verifier = verifier

        if self.database.resolve() != verifier.database.resolve():
            raise TransactionRefused("ledger database mismatch")

        self.cipher = Fernet(encryption_key)

        with self.connect() as db:
            db.executescript(SCHEMA)

    def connect(self):
        db = sqlite3.connect(self.database, timeout=10)
        db.execute("PRAGMA busy_timeout=10000")
        return db

    def digest(self, value):
        return self.verifier.digest(value)

    def _authority(self, db, authorization_id, digest, now):
        row = db.execute(
            """SELECT a.conversation_digest, a.expires_at,
                      a.status, r.outcome,
                      c.status, c.expires_at,
                      c.expected_token_hash
               FROM recovery_authorizations a
               JOIN receipts r ON r.receipt_id=a.receipt_id
               JOIN recovery_claims c
                 ON c.authorization_id=a.authorization_id
               WHERE a.authorization_id=?""",
            (authorization_id,)
        ).fetchone()

        if not row:
            raise TransactionRefused("recovery authority unavailable")

        bound, auth_expiry, auth_state, receipt, claim_state, \
            claim_expiry, expected_hash = row

        if (
            not hmac.compare_digest(bound, digest)
            or auth_state != "PREPARED"
            or receipt != "RECOVERY_AUTH_RESERVED"
            or claim_state != "CLAIMED"
            or now >= auth_expiry
            or now >= claim_expiry
        ):
            raise TransactionRefused("recovery authority inactive")

        return expected_hash

    def _intent(self, db, auth, cid, redemption, now):
        digest = self.digest(cid)
        secret_digest = self.digest(redemption)

        # Reject another authorization's unresolved issuance.
        other = db.execute(
            """SELECT 1 FROM recovery_issuances
               WHERE conversation_digest=?
                 AND authorization_id<>?
                 AND state IN ('PREPARED','ISSUED')
               LIMIT 1""",
            (digest, auth)
        ).fetchone()

        if other:
            raise TransactionRefused(
                "prior recovery issuance requires reconciliation"
            )

        expected = self._authority(db, auth, digest, now)

        row = db.execute(
            """SELECT redemption_digest, previous_token_hash,
                      new_token_hash, encrypted_token,
                      expires_at, state
               FROM recovery_issuances
               WHERE authorization_id=?""",
            (auth,)
        ).fetchone()

        if row:
            if not hmac.compare_digest(row[0], secret_digest):
                raise TransactionRefused("redemption secret refused")
            if row[5] == "ACKED" or now >= row[4]:
                raise TransactionRefused("issuance unavailable")
            if not hmac.compare_digest(row[1], expected):
                raise TransactionRefused("claim baseline changed")
            return row

        # Consistent ordering: SQLite transaction -> session lock.
        with web._session_lock(self.state_root, cid):
            session = web.load_session(cid, state_root=self.state_root)
            current = str(session.get("public_web_token_sha256") or "")

            if len(current) != 64 or not hmac.compare_digest(
                current, expected
            ):
                raise TransactionRefused("custody baseline mismatch")

            token = secrets.token_urlsafe(32)
            token_hash = hashlib.sha256(token.encode()).hexdigest()
            encrypted = self.cipher.encrypt(token.encode())
            expiry = now + 86400

            db.execute(
                """INSERT INTO recovery_issuances
                   (authorization_id, conversation_digest,
                    redemption_digest, previous_token_hash,
                    new_token_hash, encrypted_token,
                    expires_at, state)
                   VALUES (?,?,?,?,?,?,?,'PREPARED')""",
                (
                    auth, digest, secret_digest, current,
                    token_hash, encrypted, expiry
                )
            )

        return (
            secret_digest, current, token_hash,
            encrypted, expiry, "PREPARED"
        )

    def redeem(self, auth, cid, redemption, *, fault=None):
        if not isinstance(redemption, str) or len(redemption) < 40:
            raise TransactionRefused("strong redemption secret required")

        if not isinstance(cid, str) or not cid.startswith("VWC-"):
            raise TransactionRefused("conversation identifier invalid")

        now = int(time.time())

        # Phase 1: commit exact encrypted credential BEFORE JSON rotation.
        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            self._intent(db, auth, cid, redemption, now)

        if fault == "after_intent":
            raise RuntimeError("INJECTED_AFTER_INTENT")

        # Phase 2: authorization + custody check + rotation + state.
        # Database is locked for the duration of the session write.
        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")

            digest = self.digest(cid)
            self._authority(db, auth, digest, int(time.time()))

            row = db.execute(
                """SELECT redemption_digest, previous_token_hash,
                          new_token_hash, encrypted_token,
                          expires_at, state
                   FROM recovery_issuances
                   WHERE authorization_id=?""",
                (auth,)
            ).fetchone()

            if not row:
                raise TransactionRefused("durable intent missing")

            stored_secret, previous, target, encrypted, expiry, state = row

            if not hmac.compare_digest(
                stored_secret, self.digest(redemption)
            ):
                raise TransactionRefused("redemption refused")

            if state == "ACKED" or int(time.time()) >= expiry:
                raise TransactionRefused("issuance expired or acknowledged")

            try:
                token = self.cipher.decrypt(encrypted).decode()
            except (InvalidToken, UnicodeError, TypeError) as exc:
                raise TransactionRefused("credential decryption refused") from exc

            if not hmac.compare_digest(
                hashlib.sha256(token.encode()).hexdigest(), target
            ):
                raise TransactionRefused("credential integrity refused")

            with web._session_lock(self.state_root, cid):
                session = web.load_session(cid, state_root=self.state_root)
                current = str(session.get("public_web_token_sha256") or "")

                if hmac.compare_digest(current, previous):
                    if state != "PREPARED":
                        raise TransactionRefused(
                            "issuance state inconsistent"
                        )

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
                    raise TransactionRefused("concurrent custody conflict")

            if fault == "after_session_write":
                raise RuntimeError("INJECTED_AFTER_SESSION_WRITE")

            db.execute(
                """UPDATE recovery_issuances
                   SET state='ISSUED'
                   WHERE authorization_id=? AND state='PREPARED'""",
                (auth,)
            )

        if fault == "after_ledger_commit":
            raise RuntimeError("INJECTED_AFTER_LEDGER_COMMIT")

        return {
            "conversation_id": cid,
            "session_token": token,
            "expires_at": expiry,
            "credential_issued": True
        }

    def acknowledge(self, auth, cid, redemption):
        """Destroy redelivery material after verified client storage."""
        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute(
                """SELECT conversation_digest, redemption_digest,
                          new_token_hash, state
                   FROM recovery_issuances
                   WHERE authorization_id=?""",
                (auth,)
            ).fetchone()

            if not row or row[3] != "ISSUED":
                raise TransactionRefused("acknowledgement unavailable")

            if (
                not hmac.compare_digest(row[0], self.digest(cid))
                or not hmac.compare_digest(
                    row[1], self.digest(redemption)
                )
            ):
                raise TransactionRefused("acknowledgement refused")

            self._authority(db, auth, self.digest(cid), int(time.time()))

            with web._session_lock(self.state_root, cid):
                session = web.load_session(cid, state_root=self.state_root)
                if not hmac.compare_digest(
                    str(session.get("public_web_token_sha256") or ""),
                    row[2]
                ):
                    raise TransactionRefused("custody changed")

            db.execute(
                """UPDATE recovery_issuances
                   SET state='ACKED', encrypted_token=NULL
                   WHERE authorization_id=? AND state='ISSUED'""",
                (auth,)
            )
            db.execute(
                """UPDATE recovery_authorizations
                   SET status='COMPLETED'
                   WHERE authorization_id=? AND status='PREPARED'""",
                (auth,)
            )
            db.execute(
                """UPDATE recovery_claims SET status='REVOKED'
                   WHERE authorization_id=? AND status='CLAIMED'""",
                (auth,)
            )

        return {"acknowledged": True, "redelivery_enabled": False}
