"""Vesper recovery verification proof.

No public routes, real customer delivery, or custody-token issuance.
"""
import hashlib
import hmac
import secrets
import sqlite3
import time
from pathlib import Path

TTL = 900
MAX_ATTEMPTS = 5

SCHEMA = """
CREATE TABLE IF NOT EXISTS challenges (
    request_id TEXT PRIMARY KEY,
    conversation_digest TEXT NOT NULL,
    challenge_digest TEXT NOT NULL,
    channel_digest TEXT NOT NULL,
    expires_at INTEGER NOT NULL,
    attempts INTEGER NOT NULL DEFAULT 0,
    status TEXT NOT NULL
);
CREATE UNIQUE INDEX IF NOT EXISTS one_pending_per_conversation
ON challenges(conversation_digest)
WHERE status = 'PENDING';
CREATE TABLE IF NOT EXISTS receipts (
    receipt_id TEXT PRIMARY KEY,
    request_id TEXT NOT NULL UNIQUE,
    verified_at INTEGER NOT NULL,
    method TEXT NOT NULL,
    outcome TEXT NOT NULL
);
"""

class RecoveryRefused(Exception):
    pass

class RecoveryVerifier:
    def __init__(self, database, secret):
        if not isinstance(secret, bytes) or len(secret) < 32:
            raise RecoveryRefused("strong secret required")
        self.secret = secret
        self.database = Path(database)
        self.database.parent.mkdir(parents=True, exist_ok=True)
        with self.connect() as db:
            db.executescript(SCHEMA)
        self.database.chmod(0o600)

    def connect(self):
        db = sqlite3.connect(self.database, timeout=5)
        db.execute("PRAGMA busy_timeout=5000")
        return db

    def digest(self, value):
        return hmac.new(
            self.secret,
            value.encode("utf-8"),
            hashlib.sha256
        ).hexdigest()

    def begin(self, cid, *, resolve_verified_channel, deliver):
        """Issue a challenge ONLY to a trusted, preverified channel.

        resolve_verified_channel is an authoritative injected dependency,
        never a caller-supplied destination.
        """
        if not isinstance(cid, str) or not cid.startswith("VWC-"):
            raise RecoveryRefused("invalid recovery request")
        if not callable(resolve_verified_channel) or not callable(deliver):
            raise RecoveryRefused("verification infrastructure required")

        channel = resolve_verified_channel(cid)

        if not isinstance(channel, dict) or not (
            channel.get("independently_verified") is True
            and channel.get("address")
            and channel.get("method") in {"verified_email", "verified_phone"}
        ):
            raise RecoveryRefused("verified customer channel unavailable")

        now = int(time.time())
        cid_digest = self.digest(cid)
        request_id = "VRR-" + secrets.token_hex(16).upper()
        code = f"{secrets.randbelow(100000000):08d}"

        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            db.execute(
                """UPDATE challenges SET status='EXPIRED'
                   WHERE status='PENDING' AND expires_at<=?""",
                (now,)
            )
            existing = db.execute(
                """SELECT 1 FROM challenges
                   WHERE conversation_digest=? AND status='PENDING'""",
                (cid_digest,)
            ).fetchone()
            if existing:
                raise RecoveryRefused("recovery already pending")

            db.execute(
                """INSERT INTO challenges
                   (request_id,conversation_digest,challenge_digest,
                    channel_digest,expires_at,attempts,status)
                   VALUES (?,?,?,?,?,0,'PENDING')""",
                (
                    request_id,
                    cid_digest,
                    self.digest(request_id + ":" + code),
                    self.digest(str(channel["address"])),
                    now + TTL,
                )
            )

        try:
            deliver(channel, code)
        except Exception as exc:
            with self.connect() as db:
                db.execute(
                    """UPDATE challenges SET status='CANCELLED'
                       WHERE request_id=? AND status='PENDING'""",
                    (request_id,)
                )
            raise RecoveryRefused(
                "challenge delivery failed"
            ) from exc

        return {
            "request_id": request_id,
            "status": "PENDING_VERIFICATION",
            "credential_issued": False
        }

    def verify(self, request_id, code):
        if not isinstance(request_id, str) or not isinstance(code, str):
            raise RecoveryRefused("invalid challenge")

        now = int(time.time())

        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute(
                """SELECT challenge_digest,expires_at,attempts,status
                   FROM challenges WHERE request_id=?""",
                (request_id,)
            ).fetchone()

            if not row or row[3] != "PENDING":
                raise RecoveryRefused("challenge unavailable")

            expected, expiry, attempts, _ = row

            if expiry <= now or attempts >= MAX_ATTEMPTS:
                db.execute(
                    """UPDATE challenges SET status='EXPIRED'
                       WHERE request_id=?""",
                    (request_id,)
                )
                raise RecoveryRefused("challenge expired")

            valid = (
                len(code) == 8
                and code.isascii()
                and code.isdigit()
                and hmac.compare_digest(
                    self.digest(request_id + ":" + code),
                    expected
                )
            )

            if not valid:
                attempts += 1
                new_status = (
                    "LOCKED" if attempts >= MAX_ATTEMPTS
                    else "PENDING"
                )
                db.execute(
                    """UPDATE challenges
                       SET attempts=?,status=?
                       WHERE request_id=?""",
                    (attempts, new_status, request_id)
                )
                # Commit the failed attempt before raising.
                db.commit()
                raise RecoveryRefused("challenge refused")

            receipt_id = "VRV-" + secrets.token_hex(16).upper()

            db.execute(
                """UPDATE challenges SET status='VERIFIED'
                   WHERE request_id=? AND status='PENDING'""",
                (request_id,)
            )
            db.execute(
                """INSERT INTO receipts
                   (receipt_id,request_id,verified_at,method,outcome)
                   VALUES (?,?,?,'verified_channel_challenge',
                           'VERIFIED_NO_CREDENTIAL')""",
                (receipt_id, request_id, now)
            )

        return {
            "receipt_id": receipt_id,
            "verified": True,
            "credential_issued": False
        }

    def issue_credential(self, *args, **kwargs):
        raise RecoveryRefused(
            "custody issuance requires a separately authorized binding"
        )
