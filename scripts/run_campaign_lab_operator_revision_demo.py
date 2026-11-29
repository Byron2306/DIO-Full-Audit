#!/usr/bin/env python3
"""Render and record one operator-selected visual control revision."""
from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
BASE = ROOT / "acceptance_runs/68-product-sellability-20261027"
MULTI = BASE / "CAMPAIGN_LAB_MULTI_BRIEF_PROOF_20261105_V2"
OUTPUT = BASE / "CAMPAIGN_LAB_OPERATOR_REVISION_20261105_V3"


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main() -> int:
    if OUTPUT.exists() and any(OUTPUT.iterdir()):
        raise FileExistsError(f"refusing to overwrite existing revision output: {OUTPUT}")
    baseline = MULTI / "repair_cooperative"
    baseline_receipt_path = baseline / "CAMPAIGN_LAB_CUSTOMER_RECEIPT.json"
    baseline_receipt = json.loads(baseline_receipt_path.read_text(encoding="utf-8"))
    baseline_bindings = json.loads((baseline / "CUSTOMER_SOURCE_BINDINGS.json").read_text(encoding="utf-8"))
    brief_path = baseline / "customer_sources/customer_brief.txt"
    proof_path = baseline / "customer_sources/proof.txt"
    source_text = brief_path.read_text(encoding="utf-8").strip()
    source_text_hash = hashlib.sha256(source_text.encode("utf-8")).hexdigest()
    if baseline_bindings.get("bound_field_count") != 10:
        raise ValueError("baseline does not contain the complete ten-field source binding")

    from scripts.run_campaign_lab_multi_brief_proof_v1 import BRIEFS, attach_svg_source, create_art
    brief = dict(next(row for row in BRIEFS if row["key"] == "repair_cooperative"))
    old_accent = brief["accent"]
    new_accent = "#E6A34B"
    brief["accent"] = new_accent
    brief["case_id"] = "SYNTHETIC-CAMPAIGN-REPAIR-COOP-REVISION-2026-11"
    input_dir = OUTPUT.with_name(OUTPUT.name + "_INPUTS")
    if input_dir.exists():
        import shutil
        shutil.rmtree(input_dir)
    svg_path, png_path = create_art(brief, input_dir)
    operator_revision = {
        "schema": "dio.campaign_lab.operator_revision.v1",
        "revision_id": "REV-REPAIR-ACCENT-01",
        "operator_id": "synthetic-demo-operator-01",
        "reason": "The operator selected a brighter copper accent for improved contrast in campaign artwork.",
        "control_field": "product.accent", "from_value": old_accent, "to_value": new_accent,
        "baseline_receipt_sha256": sha(baseline_receipt_path), "source_text_sha256": source_text_hash,
    }
    packet = {
        "owner_authorized": True, "brand_rights_confirmed": True,
        "synthetic_acceptance_not_customer_evidence": True, "case_id": brief["case_id"],
        "source_text": source_text, "source_image_path": str(png_path), "proof_asset_path": str(proof_path),
        "channel_ids": ["INSTAGRAM_ORGANIC", "FACEBOOK_PAGE", "LINKEDIN_ORGANIC"],
        "operator_revision": operator_revision,
        "product": {"id": brief["key"], "name": brief["name"], "short_name": brief["short"],
                    "offer": brief["offer"], "promise": brief["promise"], "proof": brief["proof"],
                    "cta": brief["cta"], "brand_owner": brief["brand"], "accent": new_accent, "landing_page": ""},
        "audience": {"id": f"{brief['key']}_audience", "name": brief["audience"], "pain": brief["pain"], "outcome": brief["outcome"]},
    }
    from products.customer_product_router import run_customer_product
    execution = run_customer_product("Campaign Lab", packet, OUTPUT, render_pdf=True)
    attach_svg_source(OUTPUT, svg_path)
    receipt_path = OUTPUT / "CAMPAIGN_LAB_CUSTOMER_RECEIPT.json"
    receipt = json.loads(receipt_path.read_text(encoding="utf-8"))
    bindings = json.loads((OUTPUT / "CUSTOMER_SOURCE_BINDINGS.json").read_text(encoding="utf-8"))
    revision_path = OUTPUT / "CUSTOMER_OPERATOR_REVISION.json"
    revision = json.loads(revision_path.read_text(encoding="utf-8"))
    if (revision.get("baseline_receipt_sha256") != sha(baseline_receipt_path)
            or revision.get("source_content_changed") is not False
            or revision.get("claim_rewrite_authorized") is not False
            or revision.get("from_value") != old_accent or revision.get("to_value") != new_accent
            or bindings.get("fields") != baseline_bindings.get("fields")
            or receipt.get("source_text_sha256") != baseline_receipt.get("source_text_sha256")
            or receipt.get("publication_authorized") is not False or receipt.get("spend_authorized") is not False
            or execution.get("release_authorized") is not False or execution.get("external_effects") is not False):
        raise ValueError("operator revision changed source claims or crossed a release boundary")
    for row in receipt.get("artifacts", []):
        path = OUTPUT / row["path"]
        if not path.is_file() or path.stat().st_size != row["bytes"] or sha(path) != row["sha256"]:
            raise ValueError(f"revision output artifact differs from its receipt: {row['path']}")
    revision_record = {
        "schema": "dio.campaign_lab.operator_revision_evidence.v1", "product": "Campaign Lab",
        "baseline_case_id": baseline_receipt.get("case_id"), "revision_case_id": receipt.get("case_id"),
        "baseline_receipt_sha256": sha(baseline_receipt_path), "revision_receipt_sha256": sha(receipt_path),
        "source_claims_unchanged": bindings.get("fields") == baseline_bindings.get("fields"),
        "source_text_unchanged": receipt.get("source_text_sha256") == baseline_receipt.get("source_text_sha256"),
        "control_field": "product.accent", "control_from": old_accent, "control_to": new_accent,
        "operator_revision_sha256": sha(revision_path), "source_svg_sha256": sha(OUTPUT / "customer_sources/brand_art_source.svg"),
        "review_required": True, "publication_authorized": False, "spend_authorized": False,
        "external_effects": False, "customer_acceptance": "NOT_RECORDED",
    }
    evidence_path = OUTPUT / "CAMPAIGN_LAB_OPERATOR_REVISION_EVIDENCE.json"
    evidence_path.write_text(json.dumps(revision_record, indent=2, ensure_ascii=False, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps({"evidence": evidence_path.relative_to(ROOT).as_posix(),
                      "source_claims_unchanged": revision_record["source_claims_unchanged"],
                      "control_field": revision_record["control_field"], "from": old_accent, "to": new_accent,
                      "publication_authorized": False, "spend_authorized": False}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
