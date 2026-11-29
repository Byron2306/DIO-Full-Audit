#!/usr/bin/env python3
"""Dispatch one immutable Graph capture into Vesper's canonical Presence journey.

Identity must come from a signed customer session token in the environment or an
identified operator/customer binding. The command never sends mail or promotes
attachments; captured files remain untrusted until separately cleared.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from presence_core.outlook_ingress import dispatch_outlook_capture  # noqa: E402


def _summary(receipt: dict[str, Any]) -> dict[str, Any]:
    """Print a body-free receipt summary suitable for operator terminals/logs."""
    attachments = receipt.get("attachments") or []
    return {
        "schema": "dio.outlook_ingress_cli_receipt.v1",
        "capture_id": receipt.get("capture_id"),
        "customer_id": receipt.get("customer_id"),
        "canonical_conversation_id": receipt.get("canonical_conversation_id"),
        "state": receipt.get("state"),
        "attachment_count": len(attachments),
        "attachment_state": "HELD_FOR_CLEARANCE" if attachments else "NONE",
        "authority_created": False,
        "external_effects": False,
        "outlook_send_authorized": False,
        "invoice_issue_authorized": False,
        "fulfilment_release_authorized": False,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("capture_id", help="MAILCAP-* immutable capture identifier")
    parser.add_argument("--state-root", type=Path, default=Path(os.getenv("DIO_STATE_ROOT", ROOT / "state")))
    parser.add_argument("--session-token-env", default="DIO_OUTLOOK_IDENTITY_TOKEN")
    parser.add_argument("--customer-id", help="Required with --operator-id for an identified operator binding")
    parser.add_argument("--operator-id", help="Named operator performing the customer binding")
    parser.add_argument("--shared-mailbox", action="store_true", help="Require identified operator binding for a shared mailbox")
    args = parser.parse_args()

    token = os.getenv(args.session_token_env, "")
    if not token and not (args.operator_id and args.customer_id):
        parser.error(
            f"provide a signed session token in {args.session_token_env}, or both --operator-id and --customer-id"
        )
    if bool(args.operator_id) != bool(args.customer_id):
        parser.error("--operator-id and --customer-id must be supplied together")

    try:
        receipt = dispatch_outlook_capture(
            ROOT,
            args.state_root.expanduser().resolve(),
            args.capture_id,
            session_token=token,
            operator_id=args.operator_id,
            customer_id=args.customer_id,
            shared_mailbox=args.shared_mailbox,
        )
    except (OSError, ValueError, RuntimeError) as exc:
        print(json.dumps({"schema": "dio.outlook_ingress_cli_receipt.v1", "state": "HELD", "reason": str(exc), "external_effects": False}, sort_keys=True), file=sys.stderr)
        return 2

    print(json.dumps(_summary(receipt), indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
