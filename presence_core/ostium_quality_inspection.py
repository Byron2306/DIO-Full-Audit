"""Bounded mechanical QUALITY inspection for OSTIUM evidence captures."""
from __future__ import annotations

import hashlib
import json
from html.parser import HTMLParser
from pathlib import Path

from .ostium_evidence_verifier import verify_capture


class VisibleText(HTMLParser):
    def __init__(self):
        super().__init__()
        self.parts = []
        self.hidden = 0

    def handle_starttag(self, tag, attrs):
        if tag in {"script", "style"}:
            self.hidden += 1

    def handle_endtag(self, tag):
        if tag in {"script", "style"} and self.hidden:
            self.hidden -= 1

    def handle_data(self, data):
        if not self.hidden:
            self.parts.append(data)


def inspect_customer_evidence(job_directory: Path) -> dict:
    root = Path(job_directory).resolve(strict=True)
    verification = verify_capture(root)
    capture = json.loads(
        (root / "OSTIUM_EVIDENCE_CAPTURE.json").read_text()
    )

    findings = []
    inspected = []

    for artifact in capture["artifacts"]:
        relative = artifact["path"]
        file = root / relative
        suffix = file.suffix.lower()

        entry = {
            "path": relative,
            "sha256": artifact["sha256"],
            "format": suffix or "unknown",
            "inspection": "NOT_SUPPORTED",
        }

        try:
            if suffix == ".docx":
                from docx import Document

                doc = Document(file)
                text = [p.text for p in doc.paragraphs]
                text.extend(
                    cell.text
                    for table in doc.tables
                    for row in table.rows
                    for cell in row.cells
                )
                entry["inspection"] = (
                    "MECHANICAL_PASS"
                    if any(value.strip() for value in text)
                    else "MECHANICAL_FAIL"
                )

            elif suffix == ".pdf":
                import pymupdf

                with pymupdf.open(file) as pdf:
                    pages = len(pdf)
                    text = " ".join(p.get_text() for p in pdf)
                    entry["pages"] = pages

                entry["inspection"] = (
                    "MECHANICAL_PASS"
                    if text.strip()
                    else "NEEDS_VISUAL_REVIEW"
                )

            elif suffix in {".html", ".htm"}:
                parser = VisibleText()
                parser.feed(file.read_text(encoding="utf-8"))
                entry["inspection"] = (
                    "MECHANICAL_PASS"
                    if any(part.strip() for part in parser.parts)
                    else "MECHANICAL_FAIL"
                )

        except Exception as exc:
            entry["inspection"] = "MECHANICAL_FAIL"
            entry["error_type"] = type(exc).__name__

        if entry["inspection"] == "MECHANICAL_FAIL":
            findings.append({
                "artifact": relative,
                "dimension": "artifact_readability",
                "result": "FAIL",
                "reason": (
                    "Native document parsing or readable content failed"
                ),
            })

        inspected.append(entry)

    statuses = {item["inspection"] for item in inspected}
    if "MECHANICAL_FAIL" in statuses:
        mechanical = "FAIL"
    elif statuses == {"MECHANICAL_PASS"}:
        mechanical = "PASS"
    else:
        mechanical = "INCOMPLETE"

    result = {
        "schema": "dio.ostium.customer_mechanical_inspection.v1",
        "product_name": capture["product_name"],
        "source_capture_sha256": verification["capture_sha256"],
        "artifact_integrity": "PASS",
        "inspected_artifacts": inspected,
        "findings": findings,
        "mechanical_state": mechanical,
        "quality_scope": "STRUCTURAL_READABILITY_ONLY",
        "factual_integrity": "NOT_ASSESSED",
        "semantic_fidelity": "NOT_ASSESSED",
        "professional_quality": "PENDING_HUMAN",
        "signum": {
            "signal": (
                "RED" if mechanical == "FAIL" else "UNKNOWN"
            ),
            "reason": (
                "Mechanical artifact failure"
                if mechanical == "FAIL"
                else "Professional and semantic quality unresolved"
            ),
        },
        "ostium": {
            "summons_state": "NOT_PROPOSED",
            "specialist_dispatch": "NOT_ATTEMPTED",
        },
        "authority_created": False,
        "external_effects": False,
        "external_release": "REFUSE",
    }

    encoded = json.dumps(
        result,
        sort_keys=True,
        ensure_ascii=False,
        separators=(",", ":"),
    ).encode("utf-8")

    result["inspection_sha256"] = hashlib.sha256(encoded).hexdigest()

    path = root / "OSTIUM_MECHANICAL_INSPECTION.json"
    with path.open("x", encoding="utf-8") as stream:
        json.dump(result, stream, indent=2, ensure_ascii=False)
        stream.write("\n")

    return {
        "schema": result["schema"],
        "path": path.name,
        "inspection_sha256": result["inspection_sha256"],
        "mechanical_state": mechanical,
        "signum_signal": result["signum"]["signal"],
        "external_release": "REFUSE",
    }
