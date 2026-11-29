"""Single-use, expiring Vesper conversation invitations.

The caller must independently authorize the recipient and conversation.
Redemption grants no acceptance, invoice, payment or processing authority.
"""
import hashlib
import os
import re
import secrets
import sqlite3
import time
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS invitations (
    token_hash TEXT PRIMARY KEY,
    conversation_id TEXT NOT NULL,
    recipient_email TEXT NOT NULL,
    created_at INTEGER NOT NULL,
    expires_at INTEGER NOT NULL,
    used_at INTEGER
);
"""

class InviteRefused(Exception):
    pass

def _connect(db):
    path = Path(db)
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    old_umask = os.umask(0o077)
    try:
        con = sqlite3.connect(path, timeout=15)
        con.execute(SCHEMA)
        con.commit()
        os.chmod(path, 0o600)
        return con
    finally:
        os.umask(old_umask)

def _digest(token):
    return hashlib.sha256(token.encode("ascii")).hexdigest()

def issue(db, conversation_id, recipient_email, *,
          ttl_seconds=1200, now=None):
    """Operator-controlled primitive. Never expose as a public route."""
    if not re.fullmatch(r"VWC-[A-F0-9]{16}", conversation_id):
        raise InviteRefused("invalid conversation identity")
    if not isinstance(recipient_email, str) or not re.fullmatch(
        r"[^@\s]+@[^@\s]+\.[^@\s]+", recipient_email
    ):
        raise InviteRefused("recipient email required")
    if not 60 <= ttl_seconds <= 3600:
        raise InviteRefused("invalid invitation lifetime")
    timestamp = int(time.time()) if now is None else int(now)
    token = secrets.token_urlsafe(32)
    with _connect(db) as con:
        con.execute(
            """INSERT INTO invitations
               (token_hash, conversation_id, recipient_email,
                created_at, expires_at)
               VALUES (?, ?, ?, ?, ?)""",
            (_digest(token), conversation_id,
             recipient_email.strip().lower(),
             timestamp, timestamp + ttl_seconds)
        )
    return token

def redeem(db, token, *, now=None):
    """Atomically consume invitation and return conversation identity."""
    if not isinstance(token, str) or not re.fullmatch(
        r"[A-Za-z0-9_-]{40,64}", token
    ):
        raise InviteRefused("invalid or expired invitation")
    timestamp = int(time.time()) if now is None else int(now)
    con = _connect(db)
    try:
        con.execute("BEGIN IMMEDIATE")
        row = con.execute(
            """SELECT conversation_id FROM invitations
               WHERE token_hash = ?
                 AND used_at IS NULL
                 AND expires_at > ?""",
            (_digest(token), timestamp)
        ).fetchone()
        if row is None:
            raise InviteRefused("invalid or expired invitation")
        updated = con.execute(
            """UPDATE invitations SET used_at = ?
               WHERE token_hash = ? AND used_at IS NULL""",
            (timestamp, _digest(token))
        )
        if updated.rowcount != 1:
            raise InviteRefused("invitation already consumed")
        con.commit()
        return row[0]
    except BaseException:
        con.rollback()
        raise
    finally:
        con.close()

def redeem_and_resume(db, invite_token, *, state_root, now=None):
    """Consume an invitation and rotate the original Vesper session.

    Never creates a conversation, acceptance, invoice or order.
    """
    import hmac
    from products import vesper_web_chat as web
    from products import vesper_public_web as public_web

    if not isinstance(invite_token, str) or not re.fullmatch(
        r"[A-Za-z0-9_-]{40,64}", invite_token
    ):
        raise InviteRefused("invalid invitation")

    timestamp = int(time.time()) if now is None else int(now)
    digest = _digest(invite_token)
    con = _connect(db)

    try:
        con.execute("BEGIN IMMEDIATE")
        row = con.execute(
            """SELECT conversation_id FROM invitations
               WHERE token_hash=? AND used_at IS NULL
                 AND expires_at>?""",
            (digest, timestamp)
        ).fetchone()
        if row is None:
            raise InviteRefused("invalid or expired invitation")

        cid = row[0]
        with web._session_lock(Path(state_root), cid):
            session = web.load_session(cid, state_root=Path(state_root))
            if session.get("conversation_id") != cid:
                raise InviteRefused("conversation identity mismatch")

            previous_case = session.get("canonical_case_id")
            previous_messages = len(session.get("messages") or [])

            credential = secrets.token_urlsafe(32)
            session["public_web_token_sha256"] = hashlib.sha256(
                credential.encode()
            ).hexdigest()
            session["public_web_token_expires_at"] = (
                timestamp + public_web.PUBLIC_SESSION_TTL_SECONDS
            )
            session["session_fingerprint"] = web._fingerprint({
                k: v for k, v in session.items()
                if k != "session_fingerprint"
            })

            updated = con.execute(
                """UPDATE invitations SET used_at=?
                   WHERE token_hash=? AND used_at IS NULL""",
                (timestamp, digest)
            )
            if updated.rowcount != 1:
                raise InviteRefused("invitation replay refused")

            if (session.get("canonical_case_id") != previous_case
                    or len(session.get("messages") or []) != previous_messages):
                raise InviteRefused("conversation continuity changed")

            # Commit one-use consumption BEFORE rotating session credentials.
            # A crash may require reissue, but cannot leave a reusable link.
            con.commit()
            web._write_json(web._session_path(Path(state_root), cid), session)

        return {
            "session": {
                "conversation_id": cid,
                "session_token": credential,
                "expires_at": session["public_web_token_expires_at"],
            },
            "authority_created": False,
            "customer_acceptance_created": False,
            "invoice_created": False,
        }
    except BaseException:
        con.rollback()
        raise
    finally:
        con.close()
