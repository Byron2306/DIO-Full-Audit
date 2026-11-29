"""Aemulus M1.9: file-backed proof custody, not proof of capability."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

ALLOWED_KINDS = {
    "PUBLIC_INDEX",
    "SOURCE_DOCUMENT",
    "EXECUTION_RECEIPT",
}


def verify_proof(
    *,
    custody_root: Path,
    relative_path: str,
    expected_sha256: str,
    finding_id: str,
    capability_scope: str,
) -> dict[str, Any]:
    root = Path(custody_root).resolve(strict=True)

    if not relative_path or Path(relative_path).is_absolute():
        raise ValueError("INVALID_RELATIVE_PATH")

    path = (root / relative_path).resolve(strict=True)
    if not path.is_relative_to(root) or not path.is_file():
        raise ValueError("SOURCE_OUTSIDE_CUSTODY_ROOT")

    if len(expected_sha256) != 64:
        raise ValueError("INVALID_EXPECTED_HASH")
    try:
        int(expected_sha256, 16)
    except ValueError as exc:
        raise ValueError("INVALID_EXPECTED_HASH") from exc

    # Bound reads: no unbounded or special-device evidence sources.
    if path.stat().st_size > 5_000_000:
        raise ValueError("SOURCE_TOO_LARGE")

    raw = path.read_bytes()
    actual = hashlib.sha256(raw).hexdigest()
    if actual != expected_sha256.lower():
        raise ValueError("SOURCE_HASH_MISMATCH")

    try:
        payload = json.loads(raw)
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ValueError("INVALID_PROOF_JSON") from exc

    if not isinstance(payload, dict):
        raise ValueError("INVALID_PROOF_OBJECT")

    if payload.get("finding_id") != finding_id:
        raise ValueError("FINDING_BINDING_MISMATCH")
    if payload.get("capability_scope") != capability_scope:
        raise ValueError("SCOPE_BINDING_MISMATCH")

    kind = payload.get("evidence_kind")
    if kind not in ALLOWED_KINDS:
        raise ValueError("INVALID_EVIDENCE_KIND")

    # This stage authenticates file content against a supplied digest.
    # It does not authenticate who supplied the digest or produced the file.
    return {
        "schema": "dio.aemulus.proof_custody.v1",
        "finding_id": finding_id,
        "capability_scope": capability_scope,
        "evidence_kind": kind,
        "source_sha256": actual,
        "bytes_verified": True,
        "producer_authenticated": False,
        "execution_independently_verified": False,
        "comparative_verdict": "UNDETERMINED",
        "external_release": "REFUSE",
        "external_effects": False,
    }
