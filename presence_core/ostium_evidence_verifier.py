"""Read-only verifier for OSTIUM customer evidence captures."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

SCHEMA = "dio.ostium.customer_evidence_capture.v1"
FILENAME = "OSTIUM_EVIDENCE_CAPTURE.json"


def digest(value):
    data = json.dumps(
        value,
        sort_keys=True,
        ensure_ascii=False,
        separators=(",", ":"),
    ).encode("utf-8")
    return hashlib.sha256(data).hexdigest()


def sha_file(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def verify_capture(job_directory):
    root = Path(job_directory).resolve(strict=True)
    if not root.is_dir():
        raise ValueError("REFUSE: job directory invalid")

    receipt_path = root / FILENAME
    if receipt_path.is_symlink() or not receipt_path.is_file():
        raise ValueError("REFUSE: capture missing or symlinked")

    evidence = json.loads(receipt_path.read_text())
    if not isinstance(evidence, dict):
        raise ValueError("REFUSE: invalid capture")

    claimed_digest = evidence.get("evidence_sha256")
    unsigned = {
        k: v for k, v in evidence.items()
        if k != "evidence_sha256"
    }

    if claimed_digest != digest(unsigned):
        raise ValueError("REFUSE: capture digest mismatch")

    if evidence.get("schema") != SCHEMA:
        raise ValueError("REFUSE: unexpected capture schema")

    if (
        evidence.get("quality_assessment") != "NOT_ASSESSED"
        or evidence.get("signum", {}).get("signal") != "UNKNOWN"
        or evidence.get("authority_created") is not False
        or evidence.get("external_effects") is not False
        or evidence.get("external_release") != "REFUSE"
    ):
        raise ValueError("REFUSE: unsafe capture state")

    if not isinstance(evidence.get("artifacts"), list):
        raise ValueError("REFUSE: invalid artifact inventory")

    if not evidence["artifacts"]:
        raise ValueError("REFUSE: empty artifact inventory")

    seen = set()

    for item in evidence["artifacts"]:
        relative = Path(str(item["path"]))

        if (
            relative.is_absolute()
            or ".." in relative.parts
            or relative.as_posix() == FILENAME
            or str(relative) in seen
        ):
            raise ValueError("REFUSE: unsafe artifact identity")

        seen.add(str(relative))

        candidate = root / relative
        if candidate.is_symlink():
            raise ValueError("REFUSE: artifact symlink")

        actual_path = candidate.resolve()
        if not actual_path.is_relative_to(root):
            raise ValueError("REFUSE: artifact path escapes job")

        if not actual_path.is_file():
            raise ValueError("REFUSE: artifact missing")

        if actual_path.stat().st_size != item["bytes"]:
            raise ValueError("REFUSE: artifact size mismatch")

        if sha_file(actual_path) != item["sha256"]:
            raise ValueError("REFUSE: artifact digest mismatch")

    return {
        "schema": "dio.ostium.customer_evidence_verification.v1",
        "product": evidence["product_name"],
        "capture_sha256": claimed_digest,
        "verified_artifact_count": len(seen),
        "artifact_integrity": "PASS",
        "quality_assessment": "NOT_ASSESSED",
        "signum_signal": "UNKNOWN",
        "specialist_dispatch": "NOT_AUTHORIZED",
        "authority_created": False,
        "external_release": "REFUSE",
    }
