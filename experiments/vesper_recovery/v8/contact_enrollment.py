"""Vesper v8: authenticated verified-contact enrollment.

No public routes or real delivery configuration.
A verified email proves control of a mailbox, not legacy case ownership.
"""
import hashlib
import hmac
import re
import secrets
import sqlite3
import time
from pathlib import Path

TTL = 900
MAX_ATTEMPTS = 5
CID = re.compile(r"^VWC-[A-F0-9]{16}$")
EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")

SCHEMA = """
CREATE TABLE IF NOT EXISTS enrollments (
    request_id TEXT PRIMARY KEY,
    conversation_digest TEXT NOT NULL,
    email TEXT NOT NULL,
    code_digest TEXT NOT NULL,
    created_at INTEGER NOT NULL,
    expires_at INTEGER NOT NULL,
    attempts INTEGER NOT NULL DEFAULT 0,
    status TEXT NOT NULL
);
CREATE UNIQUE INDEX IF NOT EXISTS one_pending_enrollment
ON enrollments(conversation_digest)
WHERE status='PENDING';

CREATE TABLE IF NOT EXISTS verified_contacts (
    conversation_digest TEXT PRIMARY KEY,
    email TEXT NOT NULL,
    verified_at INTEGER NOT NULL,
    request_id TEXT NOT NULL UNIQUE,
    method TEXT NOT NULL
);
"""

class EnrollmentRefused(Exception):
    pass


class ContactEnrollment:
    def __init__(self, database, secret, authenticate, deliver):
        if not isinstance(secret, bytes) or len(secret) < 32:
            raise EnrollmentRefused("strong HMAC secret required")
        if not callable(authenticate) or not callable(deliver):
            raise EnrollmentRefused("trusted dependencies required")

        self.secret = secret
        self.authenticate = authenticate
        self.deliver = deliver
        self.database = Path(database)

        self.database.parent.mkdir(
            parents=True, exist_ok=True, mode=0o700
        )

        with self.connect() as db:
            db.executescript(SCHEMA)

        self.database.chmod(0o600)

    def connect(self):
        db = sqlite3.connect(self.database, timeout=10)
        db.execute("PRAGMA busy_timeout=10000")
        return db

    def digest(self, value):
        return hmac.new(
            self.secret, value.encode("utf-8"),
            hashlib.sha256
        ).hexdigest()

    def authorize(self, cid, token):
        if not isinstance(cid, str) or not CID.fullmatch(cid):
            raise EnrollmentRefused("invalid conversation")
        if not isinstance(token, str) or not token:
            raise EnrollmentRefused("authenticated session required")

        # Must be a trusted server-side session-token verifier.
        if self.authenticate(cid, token) is not True:
            raise EnrollmentRefused("session custody refused")

    def begin(self, cid, token, email):
        self.authorize(cid, token)

        if not isinstance(email, str):
            raise EnrollmentRefused("invalid email")

        email = email.strip().casefold()
        if len(email) > 254 or not EMAIL.fullmatch(email):
            raise EnrollmentRefused("invalid email")

        now = int(time.time())
        request_id = "VCE-" + secrets.token_hex(16).upper()
        code = f"{secrets.randbelow(100000000):08d}"
        digest = self.digest(cid)

        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")

            # Do not permit silent replacement of an enrolled channel.
            existing = db.execute(
                """SELECT 1 FROM verified_contacts
                   WHERE conversation_digest=?""",
                (digest,)
            ).fetchone()

            if existing:
                raise EnrollmentRefused(
                    "verified contact already enrolled"
                )

            db.execute(
                """UPDATE enrollments SET status='EXPIRED'
                   WHERE conversation_digest=?
                     AND status='PENDING'
                     AND expires_at<=?""",
                (digest, now)
            )

            pending = db.execute(
                """SELECT 1 FROM enrollments
                   WHERE conversation_digest=?
                     AND status='PENDING'""",
                (digest,)
            ).fetchone()

            if pending:
                raise EnrollmentRefused("enrollment already pending")

            db.execute(
                """INSERT INTO enrollments
                   (request_id,conversation_digest,email,
                    code_digest,created_at,expires_at,status)
                   VALUES (?,?,?,?,?,?,'PENDING')""",
                (
                    request_id,
                    digest,
                    email,
                    self.digest(request_id + ":" + code),
                    now,
                    now + TTL,
                )
            )

        try:
            self.deliver(email, code)
        except Exception as exc:
            with self.connect() as db:
                db.execute(
                    """UPDATE enrollments SET status='CANCELLED'
                       WHERE request_id=? AND status='PENDING'""",
                    (request_id,)
                )
            raise EnrollmentRefused("delivery unavailable") from exc

        return {
            "request_id": request_id,
            "status": "PENDING_VERIFICATION",
            "verified": False
        }

    def confirm(self, cid, token, request_id, code):
        self.authorize(cid, token)

        if (not isinstance(request_id, str)
                or not isinstance(code, str)):
            raise EnrollmentRefused("invalid verification")

        now = int(time.time())
        digest = self.digest(cid)

        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")

            row = db.execute(
                """SELECT conversation_digest,email,code_digest,
                          expires_at,attempts,status
                   FROM enrollments WHERE request_id=?""",
                (request_id,)
            ).fetchone()

            if not row:
                raise EnrollmentRefused("challenge unavailable")

            bound, email, expected, expiry, attempts, status = row

            if not hmac.compare_digest(bound, digest):
                raise EnrollmentRefused("conversation mismatch")

            if status != "PENDING":
                raise EnrollmentRefused("challenge no longer active")

            if now >= expiry:
                db.execute(
                    """UPDATE enrollments SET status='EXPIRED'
                       WHERE request_id=?""",
                    (request_id,)
                )
                return {"verified": False, "status": "EXPIRED"}

            valid = (
                len(code) == 8
                and code.isascii()
                and code.isdigit()
                and hmac.compare_digest(
                    expected, self.digest(request_id + ":" + code)
                )
            )

            if not valid:
                attempts += 1
                state = (
                    "LOCKED" if attempts >= MAX_ATTEMPTS
                    else "PENDING"
                )
                db.execute(
                    """UPDATE enrollments
                       SET attempts=?,status=? WHERE request_id=?""",
                    (attempts, state, request_id)
                )
                return {"verified": False, "status": state}

            db.execute(
                """INSERT INTO verified_contacts
                   (conversation_digest,email,verified_at,
                    request_id,method)
                   VALUES (?,?,?,?,'authenticated_session_email_challenge')""",
                (digest, email, now, request_id)
            )
            db.execute(
                """UPDATE enrollments SET status='VERIFIED'
                   WHERE request_id=? AND status='PENDING'""",
                (request_id,)
            )

        return {
            "verified": True,
            "status": "VERIFIED",
            "credential_issued": False
        }

    def verified_channel(self, cid):
        """Server-internal lookup; never expose in a public response."""
        if not isinstance(cid, str) or not CID.fullmatch(cid):
            return None

        with self.connect() as db:
            row = db.execute(
                """SELECT email, verified_at FROM verified_contacts
                   WHERE conversation_digest=?""",
                (self.digest(cid),)
            ).fetchone()

        if not row:
            return None

        return {
            "address": row[0],
            "method": "verified_email",
            "independently_verified": True,
            "verified_at": row[1],
        }
