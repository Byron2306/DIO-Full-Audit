"""Read-only evidence binding for completed DIO customer products.

No QUALITY assessment, specialist dispatch or release authority.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any


def _digest(value: Any) -> str:
    payload = json.dumps(
        value, sort_keys=True, ensure_ascii=False,
        separators=(",", ":"),
    ).encode("utf-8")
    return hashlib.sha256(payload).hexdigest()


def capture_product_evidence(
    *,
    product_name: str,
    output_dir: Path,
    packet_sha256: str,
    product_receipt: dict[str, Any],
    inventory: list[dict[str, Any]],
) -> dict[str, Any]:
    """Record exact artifact identities without claiming quality clearance."""
    output_dir = Path(output_dir).resolve()

    if not output_dir.is_dir():
        raise ValueError("REFUSE: output directory missing")
    if not product_name.strip():
        raise ValueError("REFUSE: missing product identity")
    if len(packet_sha256) != 64 or any(
        c not in "0123456789abcdef" for c in packet_sha256
    ):
        raise ValueError("REFUSE: invalid packet digest")
    if not isinstance(product_receipt, dict):
        raise ValueError("REFUSE: invalid product receipt")

    verified = []
    seen = set()

    for row in inventory:
        relative = Path(str(row["path"]))

        if (
            relative.is_absolute()
            or ".." in relative.parts
            or str(relative) in seen
        ):
            raise ValueError("REFUSE: unsafe or duplicate artifact path")

        seen.add(str(relative))
        file = output_dir / relative

        if file.is_symlink():
            raise ValueError("REFUSE: symlink artifact")

        file = file.resolve()

        if not file.is_relative_to(output_dir) or not file.is_file():
            raise ValueError("REFUSE: artifact outside output directory")

        actual = hashlib.sha256(file.read_bytes()).hexdigest()

        if (
            actual != row["sha256"]
            or file.stat().st_size != row["bytes"]
        ):
            raise ValueError("REFUSE: artifact identity mismatch")

        verified.append({
            "path": str(relative),
            "sha256": actual,
            "bytes": row["bytes"],
        })

    if not verified:
        raise ValueError("REFUSE: no product artifacts to bind")

    evidence = {
        "schema": "dio.ostium.customer_evidence_capture.v1",
        "product_name": product_name,
        "customer_packet_sha256": packet_sha256,
        "product_receipt_sha256": _digest(product_receipt),
        "artifacts": verified,
        "quality_assessment": "NOT_ASSESSED",
        "quality_receipt_sha256": None,
        "signum": {
            "signal": "UNKNOWN",
            "reason": "Independent product quality inspection not supplied",
        },
        "ostium": {
            "summons_state": "NOT_PROPOSED",
            "specialist_dispatch": "NOT_ATTEMPTED",
            "reassessment": "NOT_RUN",
        },
        "professional_review": "PENDING",
        "source_authenticity": "NOT_ESTABLISHED_BY_THIS_HOOK",
        "authority_created": False,
        "external_effects": False,
        "external_release": "REFUSE",
    }

    evidence["evidence_sha256"] = _digest(evidence)

    path = output_dir / "OSTIUM_EVIDENCE_CAPTURE.json"

    # Never overwrite an existing binding.
    with path.open("x", encoding="utf-8") as handle:
        json.dump(evidence, handle, indent=2, ensure_ascii=False)
        handle.write("\n")

    return {
        "schema": evidence["schema"],
        "path": path.name,
        "evidence_sha256": evidence["evidence_sha256"],
        "quality_assessment": "NOT_ASSESSED",
        "signum_signal": "UNKNOWN",
        "external_release": "REFUSE",
    }
