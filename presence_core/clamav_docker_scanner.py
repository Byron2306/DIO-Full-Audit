"""Bounded ClamAV scanning through the local Seraph container.

Uploads remain quarantined after a clean signature scan. This module records
only scanner evidence; it does not authorize parsing, execution, or release.
"""
from __future__ import annotations

import hashlib
import re
import shutil
import subprocess
from datetime import datetime, timezone
from typing import Any


def scan_bytes_with_seraph_clamav(data: bytes, *, timeout_seconds: int = 120) -> dict[str, Any]:
    source_sha256 = hashlib.sha256(data).hexdigest()
    started_at = datetime.now(timezone.utc).isoformat()
    base: dict[str, Any] = {
        "schema": "dio.seraph.clamav_scan.v1",
        "tool": "ClamAV",
        "container": "seraph-clamav",
        "source_sha256": source_sha256,
        "scanner_copy_sha256": source_sha256,
        "source_bytes": len(data),
        "scan_started_at": started_at,
        "boundary": "Signature-based malware scan only; a clean result does not prove zero-day safety, source authenticity, factual correctness, or permission to process.",
        "quarantine_cleared": False,
        "safe_to_parse": False,
        "safe_to_execute": False,
    }
    if not shutil.which("sg"):
        return {**base, "result": "UNAVAILABLE", "reason": "sg_command_not_installed", "scan_ended_at": datetime.now(timezone.utc).isoformat()}

    try:
        version_run = subprocess.run(
            ["sg", "docker", "-c", "docker exec seraph-clamav clamscan --version"],
            capture_output=True,
            text=True,
            timeout=30,
            check=False,
        )
        version = (version_run.stdout or "").strip()
        if version_run.returncode != 0 or not version.startswith("ClamAV "):
            return {**base, "result": "UNAVAILABLE", "reason": "seraph_clamav_not_ready", "scan_ended_at": datetime.now(timezone.utc).isoformat()}

        scanned = subprocess.run(
            ["sg", "docker", "-c", "docker exec -i seraph-clamav clamscan --no-summary -"],
            input=data,
            capture_output=True,
            timeout=max(1, int(timeout_seconds)),
            check=False,
        )
        stdout = scanned.stdout.decode("utf-8", errors="replace").strip()
        stderr = scanned.stderr.decode("utf-8", errors="replace").strip()
        signature = re.match(r"ClamAV\s+([^/]+)/([^/]+)/(.+)$", version)
        metadata = {
            "engine_version": signature.group(1) if signature else version,
            "signature_version": signature.group(2) if signature else "",
            "signature_timestamp": signature.group(3) if signature else "",
            "scan_exit_code": scanned.returncode,
            "scanned_files": 1 if scanned.returncode in (0, 1) else 0,
            "infected_files": 1 if scanned.returncode == 1 else 0,
            "scanner_output": stdout[-1000:],
        }
        if scanned.returncode == 0 and " OK" in stdout:
            result = "NO_DETECTION"
        elif scanned.returncode == 1 and " FOUND" in stdout:
            result = "DETECTION"
        else:
            result = "UNAVAILABLE"
            metadata["scanner_error"] = stderr[-1000:] or f"clamav_exit_{scanned.returncode}"
        return {**base, **metadata, "result": result, "scan_ended_at": datetime.now(timezone.utc).isoformat()}
    except (OSError, subprocess.TimeoutExpired) as exc:
        return {**base, "result": "UNAVAILABLE", "reason": type(exc).__name__, "scan_ended_at": datetime.now(timezone.utc).isoformat()}
