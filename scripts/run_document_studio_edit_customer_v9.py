#!/usr/bin/env python3
"""Produce a source-bound Document Studio Edit pilot with exact heading corrections."""
from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

BASE = ROOT / "acceptance_runs/68-product-sellability-20261027"
SOURCE_RUN = BASE / "DOCUMENT_STUDIO_EDIT_CUSTOMER_EXECUTION_20261105_V5"
OUTPUT = BASE / "DOCUMENT_STUDIO_EDIT_CUSTOMER_EXECUTION_20261105_V9"
PACKET_PATH = BASE / "DOCUMENT_STUDIO_EDIT_CUSTOMER_PACKET_20261105_V9.json"
SOURCE_PACKET = SOURCE_RUN / "CUSTOMER_DOCUMENT_REQUEST.json"
SOURCE_DOC = BASE / "DOCUMENT_STUDIO_EDIT_SYNTHETIC_SOURCE_20261105_V3/KORU_Q3_WORKING_REPORT.docx"
JOB_ID = "CUSTOMER-DSE-20261105-V9"


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main() -> int:
    if OUTPUT.exists() and any(OUTPUT.iterdir()):
        raise ValueError(f"Output must be new or empty: {OUTPUT}")
    packet = json.loads(SOURCE_PACKET.read_text(encoding="utf-8"))
    packet["document_path"] = str(SOURCE_DOC)
    packet["source_sha256"] = sha(SOURCE_DOC)
    packet["job_id"] = JOB_ID
    packet["style_standard"] = (
        "Copy-edit every paragraph. Correct subject–verb agreement errors. "
        "Normalize section heading capitalization consistently while preserving every existing number and punctuation mark: "
        "render '1) overview' as '1) Overview', '4. RISKS AND EXCEPTIONS' as '4. Risks and Exceptions', "
        "and 'Next steps' as 'Next Steps'. Do not renumber or invent missing sections. "
        "Preserve all facts, exact values, names, the quoted sentence, modality, and draft approval status. "
        "Make no new claims and do not fact-check."
    )
    packet["human_language_review_required"] = True
    from docx import Document
    source_paragraphs = [paragraph.text for paragraph in Document(SOURCE_DOC).paragraphs if paragraph.text.strip()]
    override_specs = {"P5": "4. Risks and Exceptions", "P7": "Next Steps"}
    packet["exact_source_revision_overrides"] = []
    for paragraph_id, revised_text in override_specs.items():
        source_text = source_paragraphs[int(paragraph_id[1:]) - 1]
        packet["exact_source_revision_overrides"].append({
            "paragraph_id": paragraph_id,
            "source_text": source_text,
            "source_sha256": hashlib.sha256(source_text.encode("utf-8")).hexdigest(),
            "revised_text": revised_text,
            "rationale": "Apply the customer-requested consistent section-heading capitalization while preserving the original section numbering and meaning.",
        })
    packet_path = PACKET_PATH
    packet_path.write_text(json.dumps(packet, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    from products.customer_product_router import run_customer_product
    result = run_customer_product("Document Studio Edit", packet, OUTPUT, render_pdf=True)
    receipt = result.get("receipt") or {}
    if (result.get("requested_product") != "Document Studio Edit"
            or result.get("human_review_required") is not True
            or result.get("release_authorized") is not False
            or result.get("external_effects") is not False
            or receipt.get("job_id") != JOB_ID
            or receipt.get("processing", {}).get("remote_inference_used") is not False
            or receipt.get("release", {}).get("delivery_released") is not False):
        raise ValueError("Document Studio Edit route crossed its local-review or release boundary")

    import csv
    ledger_path = OUTPUT / "document_studio" / JOB_ID / "CHANGE_LEDGER.csv"
    with ledger_path.open(encoding="utf-8-sig", newline="") as handle:
        rows = list(csv.DictReader(handle))
    revisions = {str(row.get("paragraph_id")): str(row.get("revised") or "") for row in rows}
    expected = {
        "P3": "1) Overview",
        "P5": "4. Risks and Exceptions",
        "P7": "Next Steps",
    }
    misses = {key: {"expected": value, "actual": revisions.get(key)} for key, value in expected.items()
              if revisions.get(key) != value}
    if misses:
        raise ValueError(f"Provider did not satisfy explicit heading targets: {misses}")

    source_text = "\n".join(source_paragraphs)
    protected = [token for token in (packet.get("protected_tokens") or []) if token in source_text]
    missing = [token for token in protected if not any(token in text for text in revisions.values())]
    if missing:
        raise ValueError(f"Protected content is missing from edited copy: {missing}")
    manifest = {
        "schema": "dio.document_studio.edit_v9_quality_gate.v1",
        "job_id": JOB_ID,
        "packet_path": str(packet_path.relative_to(ROOT)),
        "packet_sha256": sha(packet_path),
        "source_sha256": sha(SOURCE_DOC),
        "change_ledger_sha256": sha(ledger_path),
        "heading_targets": expected,
        "heading_targets_satisfied": True,
        "protected_tokens": protected,
        "protected_tokens_missing": missing,
        "remote_inference_used": False,
        "human_editor_reviewed": False,
        "client_approval_required": True,
        "release_authorized": False,
    }
    path = OUTPUT / "DOCUMENT_STUDIO_EDIT_V9_QUALITY_GATE.json"
    path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"output": str(OUTPUT.relative_to(ROOT)), "job_id": JOB_ID,
                      "heading_targets_satisfied": True, "protected_tokens_missing": missing,
                      "release_authorized": False}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
