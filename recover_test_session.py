#!/usr/bin/env python3
"""Explicit, local-only recovery for ONE operator-controlled Vesper test session.

No HTTP recovery endpoint. Never accepts arbitrary case IDs. Dry-run by default.
Run from the DIO-Full-Audit repository root. A valid existing token is revoked.
The freshly minted token is written to a mode-0600 file rather than stdout.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import secrets
import stat
import sys
import time
from datetime import datetime, timezone

CID = "VWC-0DFF6A817374712C"
CASE = "CASE-A56C7E333A10E7A2F1B2"
QUOTE = "QUOTE-46E034F8665FDE1C6760"
AMOUNT = 1800
TTL = 24 * 60 * 60


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--commit", action="store_true", help="Rotate test credential and write recovery receipt")
    parser.add_argument("--attest", default="", help="Must equal OPERATOR_CONTROLLED_TEST_VERIFIED")
    parser.add_argument("--output", default="", help="Absolute credential output path under the operator's private home")
    args = parser.parse_args()

    from products import vesper_web_chat as web

    session = web.load_session(CID)
    journey = web.customer_journey(CID)
    view = journey.get("view") or {}
    facts = view.get("facts") or {}
    quote = facts.get("quote") or {}
    actions = view.get("actions") or []

    checks = {
        "canonical_case": session.get("canonical_case_id") == CASE,
        "message_count": len(session.get("messages") or []) == 41,
        "original_token_bound": bool(session.get("public_web_token_sha256")),
        "quote_ready": view.get("stage") == "QUOTE_READY",
        "quote_id": quote.get("quote_id") == QUOTE,
        "quote_amount": quote.get("amount") == AMOUNT,
        "quote_presentation": quote.get("presentation_authority") is True,
        "accept_quote_action": any(x.get("action_id") == "ACCEPT_QUOTE" for x in actions),
        "no_customer_acceptance": (facts.get("order") or {}).get("customer_acceptance_state", "not_accepted") == "not_accepted",
    }
    print("TEST_RECOVERY_PREFLIGHT:")
    for k, ok in checks.items():
        print(f"  {k}: {'PASS' if ok else 'REFUSE'}")
    if not all(checks.values()):
        print("REFUSE: Canonical case is different or has changed. No mutation.", file=sys.stderr)
        return 2
    if not args.commit:
        print("DRY_RUN_PASS: No token rotated and no files modified.")
        return 0
    if args.attest != "OPERATOR_CONTROLLED_TEST_VERIFIED":
        print("REFUSE: Explicit controlled-test operator attestation required.", file=sys.stderr)
        return 3
    if not args.output or not Path(args.output).is_absolute():
        print("REFUSE: Provide an absolute private output path.", file=sys.stderr)
        return 4

    out = Path(args.output)
    home = Path.home().resolve()
    parent = out.parent.resolve()
    if home not in parent.parents and home != parent:
        print("REFUSE: Credential output must reside under operator home directory.", file=sys.stderr)
        return 4
    if out.exists() or out.is_symlink():
        print("REFUSE: Output already exists. No overwrite permitted.", file=sys.stderr)
        return 4

    token = secrets.token_urlsafe(32)
    token_hash = hashlib.sha256(token.encode()).hexdigest()
    now = int(time.time())
    receipt_dir = web._session_path(web.DEFAULT_STATE_ROOT, CID).parent
    receipt = {
        "schema": "dio.vesper.test_recovery_receipt.v1",
        "event": "operator_supervised_controlled_test_token_rotation",
        "conversation_id": CID,
        "case_id": CASE,
        "quote_id": QUOTE,
        "at_utc": datetime.now(timezone.utc).isoformat(),
        "credential_sha256": token_hash,
        "expires_at": now + TTL,
        "operator_attestation": args.attest,
        "authority": "controlled_test_only_not_customer_identity_verification",
        "commercial_actions": "none",
    }

    # Reserve the output exclusively before changing canonical state, so a
    # failed credential file cannot result in an inaccessible rotated session.
    fd = os.open(str(out), os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    try:
        os.fchmod(fd, stat.S_IRUSR | stat.S_IWUSR)
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump({"conversationId": CID, "token": token}, f)
            f.write("\n")
            f.flush()
            os.fsync(f.fileno())
        with web._session_lock(web.DEFAULT_STATE_ROOT, CID):
            current = web.load_session(CID)
            if current.get("canonical_case_id") != CASE or current.get("public_web_token_sha256") != session.get("public_web_token_sha256"):
                raise RuntimeError("Concurrent mutation detected, no rotation performed")
            current["public_web_token_sha256"] = token_hash
            current["public_web_token_expires_at"] = now + TTL
            current["session_fingerprint"] = web._fingerprint({k: v for k, v in current.items() if k != "session_fingerprint"})
            web._write_json(web._session_path(web.DEFAULT_STATE_ROOT, CID), current)
            receipt_path = receipt_dir / f"CONTROLLED_TEST_RECOVERY_{now}.json"
            web._write_json(receipt_path, receipt)
    except Exception:
        out.unlink(missing_ok=True)
        raise
    print("ROTATION_COMMITTED: original token revoked; new test credential saved locally")
    print("CREDENTIAL_FILE:", out)
    print("RECEIPT_FILE:", receipt_path)
    print("IMPORTANT: Do not paste this credential into chat or send it to any third party.")
    print("IMPORTANT: This only works if public API uses the same canonical state as this host.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
