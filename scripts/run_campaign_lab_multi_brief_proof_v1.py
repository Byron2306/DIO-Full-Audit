#!/usr/bin/env python3
"""Produce three held, source-bound Campaign Lab customer-brief demonstrations."""
from __future__ import annotations

import hashlib
import json
import shutil
import sys
import textwrap
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
BASE = ROOT / "acceptance_runs/68-product-sellability-20261027"
OUT = BASE / "CAMPAIGN_LAB_MULTI_BRIEF_PROOF_20261105_V2"

BRIEFS = [
    {
        "key": "moya_mobile_care",
        "case_id": "SYNTHETIC-CAMPAIGN-MOYA-MOBILE-CARE-2026-11",
        "brand": "Moya Community Clinic",
        "name": "Mobile Care Pilot", "short": "Mobile Care",
        "offer": "community mobile clinic appointments",
        "promise": "Provide scheduled primary-care appointments at five community sites.",
        "proof": "The September service log records 240 completed appointments.",
        "cta": "Request the next-quarter schedule.",
        "audience": "Moya Clinic operations committee",
        "pain": "Monthly site reports are split across five clinic spreadsheets.",
        "outcome": "One monthly view of scheduled and completed appointments.",
        "accent": "#C9A227", "mark": "MOYA",
    },
    {
        "key": "repair_cooperative",
        "case_id": "SYNTHETIC-CAMPAIGN-REPAIR-COOP-2026-11",
        "brand": "Koru Repair Cooperative",
        "name": "Repair Circle Saturdays",
        "short": "Repair Circle",
        "offer": "monthly community appliance repair clinic",
        "promise": "Help residents extend the life of small appliances through monthly repair sessions.",
        "proof": "The October pilot log records 18 devices assessed.",
        "cta": "Reserve a place at the next session.",
        "audience": "Koru Repair Cooperative board",
        "pain": "Residents discard repairable small appliances when repair help is hard to find.",
        "outcome": "A repeatable monthly clinic with a clear booking list.",
        "accent": "#C87935", "mark": "KORU",
    },
    {
        "key": "family_reading",
        "case_id": "SYNTHETIC-CAMPAIGN-TANDEM-READING-2026-11",
        "brand": "Tandem Primary Reading Circle",
        "name": "Reading Together Kit",
        "short": "Reading Kit",
        "offer": "take-home reading kits for participating families",
        "promise": "Give families one guided reading activity each week.",
        "proof": "The October pilot register records 32 kits loaned.",
        "cta": "Ask for the next kit schedule.",
        "audience": "Tandem Primary reading committee",
        "pain": "Families need simple ways to continue reading after school.",
        "outcome": "A weekly take-home reading routine for participating learners.",
        "accent": "#497E8A", "mark": "TANDEM",
    },
]


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def esc(value: str) -> str:
    return value.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace('"', "&quot;")


def create_art(brief: dict, directory: Path) -> tuple[Path, Path]:
    directory.mkdir(parents=True)
    width, height = 1400, 900
    navy, cream = "#152A35", "#F4EBDD"
    accent = brief["accent"]
    visual = "medical-cross" if brief["key"] == "moya_mobile_care" else ("repair-tools" if brief["key"] == "repair_cooperative" else "open-book")
    icon_svg = {
        "medical-cross": f'<circle cx="1080" cy="430" r="205" fill="{accent}"/><path d="M1035 290h90v95h95v90h-95v95h-90v-95h-95v-90h95z" fill="{cream}"/>',
        "repair-tools": f'<circle cx="1080" cy="430" r="205" fill="{accent}"/><path d="M960 325a110 110 0 0 0 140 140l160 160 65-65-160-160a110 110 0 0 0-140-140l65 65-75 75z" fill="{cream}"/>',
        "open-book": f'<circle cx="1080" cy="430" r="205" fill="{accent}"/><path d="M885 330q105-38 195 25v250q-90-63-195-25zM1275 330q-105-38-195 25v250q90-63 195-25z" fill="{cream}" stroke="{navy}" stroke-width="15"/><path d="M930 390q66-18 112 10M930 440q66-18 112 10M1230 390q-66-18-112 10M1230 440q-66-18-112 10" fill="none" stroke="{accent}" stroke-width="14"/>',
    }[visual]
    svg = f'''<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">
<rect width="1400" height="900" fill="{navy}"/><path d="M0 690 Q340 570 690 760 T1400 610 V900 H0Z" fill="#213B45"/>
<circle cx="1080" cy="430" r="250" fill="{accent}" opacity=".14"/>{icon_svg}
<rect x="88" y="92" width="12" height="690" rx="6" fill="{accent}" opacity=".9"/>
<path d="M180 200H590M180 230H440" stroke="{cream}" stroke-width="10" opacity=".10" stroke-linecap="round"/></svg>'''
    svg_path = directory / "BRAND_ART_SOURCE.svg"
    svg_path.write_text(svg, encoding="utf-8")

    image = Image.new("RGB", (width, height), navy)
    draw = ImageDraw.Draw(image)
    draw.ellipse((830, 180, 1330, 680), fill="#213B45")
    draw.ellipse((875, 225, 1285, 635), fill=accent)
    if visual == "medical-cross":
        draw.rounded_rectangle((1050, 315, 1110, 545), radius=12, fill=cream)
        draw.rounded_rectangle((965, 400, 1195, 460), radius=12, fill=cream)
    elif visual == "repair-tools":
        draw.line((975, 540, 1170, 345), fill=cream, width=46)
        draw.ellipse((1135, 305, 1245, 415), outline=cream, width=30)
        draw.line((940, 575, 1000, 515), fill=cream, width=50)
    else:
        draw.polygon([(900, 345), (1080, 390), (1080, 585), (900, 540)], fill=cream)
        draw.polygon([(1260, 345), (1080, 390), (1080, 585), (1260, 540)], fill=cream)
        for offset in (0, 1, 2):
            y = 430 + offset * 42
            draw.line((925, y, 1040, y + 28), fill=accent, width=12)
            draw.line((1225, y, 1120, y + 28), fill=accent, width=12)
    draw.rounded_rectangle((88, 92, 100, 782), radius=6, fill=accent)
    font_regular = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
    font_bold = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
    def font(size: int, bold: bool = False):
        return ImageFont.truetype(font_bold if bold else font_regular, size)
    draw.rounded_rectangle((145, 220, 585, 235), radius=7, fill="#304953")
    draw.rounded_rectangle((145, 255, 460, 267), radius=6, fill="#304953")
    draw.arc((108, 95, 135, 780), start=0, end=360, fill=accent, width=4)
    png_path = directory / "BRAND_ART_SOURCE.png"
    image.save(png_path, format="PNG", optimize=True)
    return svg_path, png_path


def attach_svg_source(output: Path, svg_source: Path) -> None:
    destination = output / "customer_sources" / "brand_art_source.svg"
    shutil.copy2(svg_source, destination)
    art = {"path": destination.relative_to(output).as_posix(), "bytes": destination.stat().st_size, "sha256": sha(destination)}
    campaign_receipt_path = output / "CAMPAIGN_LAB_CUSTOMER_RECEIPT.json"
    campaign_receipt = json.loads(campaign_receipt_path.read_text(encoding="utf-8"))
    files = [row for row in campaign_receipt.get("artifacts", []) if row.get("path") != art["path"]]
    files.append(art)
    files.sort(key=lambda row: row["path"])
    campaign_receipt["artifacts"] = files
    campaign_receipt["artifact_count"] = len(files)
    campaign_receipt_path.write_text(json.dumps(campaign_receipt, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    execution_path = output / "CUSTOMER_EXECUTION_RECEIPT.json"
    execution = json.loads(execution_path.read_text(encoding="utf-8"))
    execution_artifacts = [row for row in execution.get("artifacts", []) if row.get("path") not in {art["path"], "CAMPAIGN_LAB_CUSTOMER_RECEIPT.json"}]
    execution_artifacts.extend([art, {
        "path": "CAMPAIGN_LAB_CUSTOMER_RECEIPT.json", "bytes": campaign_receipt_path.stat().st_size,
        "sha256": sha(campaign_receipt_path),
    }])
    execution["artifacts"] = sorted(execution_artifacts, key=lambda row: row["path"])
    execution_path.write_text(json.dumps(execution, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def run_brief(brief: dict) -> dict:
    output = OUT / brief["key"]
    source_dir = OUT / "inputs" / brief["key"]
    svg_path, png_path = create_art(brief, source_dir)
    source_text = (
        f"SYNTHETIC CUSTOMER CAMPAIGN BRIEF — NOT CUSTOMER EVIDENCE\n\n"
        f"Brand owner: {brief['brand']}\nProduct name: {brief['name']}\nShort name: {brief['short']}\n"
        f"Offer: {brief['offer']}\nPromise: {brief['promise']}\nProof: {brief['proof']}\n"
        f"Call to action: {brief['cta']}\nAudience: {brief['audience']}\n"
        f"Audience pain: {brief['pain']}\nAudience outcome: {brief['outcome']}\n"
    )
    proof = ("Synthetic source record for product workflow acceptance only. Do not publish as a real customer or outcome claim.\n"
             f"{brief['proof']}\n")
    brief_path, proof_path = source_dir / "customer_brief.txt", source_dir / "proof.txt"
    brief_path.write_text(source_text, encoding="utf-8")
    proof_path.write_text(proof, encoding="utf-8")
    packet = {
        "owner_authorized": True, "brand_rights_confirmed": True,
        "synthetic_acceptance_not_customer_evidence": True, "case_id": brief["case_id"],
        "source_text": source_text, "source_image_path": str(png_path), "proof_asset_path": str(proof_path),
        "channel_ids": ["INSTAGRAM_ORGANIC", "FACEBOOK_PAGE", "LINKEDIN_ORGANIC"],
        "product": {"id": brief["key"], "name": brief["name"], "short_name": brief["short"],
                    "offer": brief["offer"], "promise": brief["promise"], "proof": brief["proof"],
                    "cta": brief["cta"], "brand_owner": brief["brand"], "accent": brief["accent"], "landing_page": ""},
        "audience": {"id": f"{brief['key']}_audience", "name": brief["audience"], "pain": brief["pain"], "outcome": brief["outcome"]},
    }
    from products.customer_product_router import run_customer_product
    execution = run_customer_product("Campaign Lab", packet, output, render_pdf=True)
    attach_svg_source(output, svg_path)
    receipt = json.loads((output / "CAMPAIGN_LAB_CUSTOMER_RECEIPT.json").read_text(encoding="utf-8"))
    bindings = json.loads((output / "CUSTOMER_SOURCE_BINDINGS.json").read_text(encoding="utf-8"))
    if (receipt.get("case_id") != brief["case_id"] or bindings.get("bound_field_count") != 10
            or execution.get("release_authorized") is not False or execution.get("external_effects") is not False
            or receipt.get("publication_authorized") is not False or receipt.get("spend_authorized") is not False
            or receipt.get("market_validation_claimed") is not False):
        raise ValueError(f"Campaign Lab brief {brief['key']} failed source-bound or governance checks")
    for row in receipt["artifacts"]:
        path = output / row["path"]
        if not path.is_file() or path.stat().st_size != row["bytes"] or sha(path) != row["sha256"]:
            raise ValueError(f"Campaign Lab brief {brief['key']} artifact differs from receipt: {row['path']}")
    videos = [row for row in receipt["artifacts"] if row["path"].endswith(".mp4")]
    if len(videos) < 2:
        raise ValueError(f"Campaign Lab brief {brief['key']} did not produce both video channels")
    return {"key": brief["key"], "case_id": brief["case_id"], "brand": brief["brand"],
            "output_run": output.relative_to(ROOT).as_posix(),
            "source_sha256": sha(output / "customer_sources/customer_brief.txt"),
            "campaign_receipt_sha256": sha(output / "CAMPAIGN_LAB_CUSTOMER_RECEIPT.json"),
            "execution_receipt_sha256": sha(output / "CUSTOMER_EXECUTION_RECEIPT.json"),
            "source_bindings_sha256": sha(output / "CUSTOMER_SOURCE_BINDINGS.json"),
            "bound_claim_fields": bindings["bound_field_count"], "artifact_count": len(receipt["artifacts"]),
            "video_count": len(videos), "brand_svg_sha256": sha(output / "customer_sources/brand_art_source.svg"),
            "brand_png_sha256": sha(output / "customer_sources/brand_image.png"),
            "review_required": True, "publication_held": True, "spend_disabled": True}


def main() -> int:
    if OUT.exists() and any(OUT.iterdir()):
        raise FileExistsError(f"refusing to overwrite nonempty proof directory {OUT}")
    OUT.mkdir(parents=True, exist_ok=True)
    records = [run_brief(brief) for brief in BRIEFS]
    aggregate = {
        "schema": "dio.campaign_lab.multi_brief_production_evidence.v1", "product": "Campaign Lab",
        "brief_count": len(records), "current_run": OUT.relative_to(ROOT).as_posix(), "runs": records,
        "distinct_source_briefs": len({row["source_sha256"] for row in records}) == len(records),
        "unique_synthetic_case_ids": len({row["case_id"] for row in records}) == len(records),
        "source_bound_field_count_by_brief": {row["key"]: row["bound_claim_fields"] for row in records},
        "all_briefs_have_two_or_more_rendered_videos": all((row.get("video_count") or 0) >= 2 for row in records),
        "human_review_required": True, "publication_authorized": False, "spend_authorized": False,
        "customer_acceptance": "NOT_RECORDED", "commercial_validation": "UNPROVED",
        "claim_boundary": "The two new briefs are synthetic product demonstrations. Exact source presence, rendered outputs, and hashes are shown; truth, market fit, creative quality, customer acceptance, and campaign outcomes are not established.",
    }
    path = OUT / "CAMPAIGN_LAB_MULTI_BRIEF_EVIDENCE.json"
    path.write_text(json.dumps(aggregate, indent=2, ensure_ascii=False, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps({"evidence": path.relative_to(ROOT).as_posix(), "brief_count": len(records),
                      "new_briefs_run": len(BRIEFS), "all_have_two_videos": aggregate["all_briefs_have_two_or_more_rendered_videos"],
                      "all_source_bound": all(row["bound_claim_fields"] == 10 for row in records),
                      "publication_authorized": False, "spend_authorized": False}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
