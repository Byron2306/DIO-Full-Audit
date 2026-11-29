"""AEMULUS M2.3: streaming, source-bound census interview index."""

from __future__ import annotations

import argparse
import hashlib
import json
import re
from collections import Counter
from pathlib import Path

from aemulus.census_bridge import ORGANS, EVIDENCE_TERMS

HEADER = re.compile(
    r"^\s*(?:=+\s*)?"
    r"(?:ATLAS\s+ZOO\s+)?INTERVIEW\s+0*(\d+)"
    r"(?:\s+(.*?))?"
    r"\s*(?:=+)?\s*$",
    re.I,
)

SECTION = re.compile(
    r"^\s*={3,}\s*([^=\r\n]{3,160}?)\s*={3,}\s*$"
)

STAGES = (
    ("ROOT_CAUSE", re.compile(r"ROOT.CAUSE|FAILURE ANALYSIS", re.I)),
    ("RAW_ARCHAEOLOGY", re.compile(r"RAW ARCHAEOLOGY", re.I)),
    ("DISTILLED_EVIDENCE", re.compile(r"DISTILLED EVIDENCE", re.I)),
    ("CAPABILITY_CLOSEOUT", re.compile(r"CAPABILITY CLOSEOUT|OS.GRADE CLOSEOUT", re.I)),
    ("DESIGN_SPECIFICATION", re.compile(r"DESIGN SPECIFICATION", re.I)),
    ("CLOSEOUT", re.compile(r"\bCLOSEOUT\b|\bCLOSED\b", re.I)),
)


def stage_of(title):
    for stage, pattern in STAGES:
        if pattern.search(title):
            return stage
    return "OTHER_INTERVIEW_MATERIAL"


def build_index(source):
    source = Path(source)
    if not source.is_file():
        raise FileNotFoundError(source)

    digest = hashlib.sha256()
    blocks = []
    current = None
    total_lines = 0
    header_candidates = 0
    sections_total = 0

    def finish(end_line):
        if current is None:
            return
        current["end_line"] = end_line
        current["line_count"] = end_line - current["start_line"] + 1
        current["organ_mentions"] = dict(current["organ_mentions"])
        current["evidence_term_mentions"] = dict(
            current["evidence_term_mentions"]
        )
        blocks.append(current)

    with source.open("rb") as handle:
        for line_no, raw in enumerate(handle, 1):
            total_lines = line_no
            digest.update(raw)
            line = raw.decode(
                "utf-8", errors="replace"
            ).strip()

            match = (
                None
                if re.match(r"^END\\s+INTERVIEW\\b", line, re.I)
                else HEADER.fullmatch(line)
            )

            if match:
                header_candidates += 1
                finish(line_no - 1)

                number = int(match.group(1))
                title = (match.group(2) or "").strip()

                current = {
                    "block_id": f"I{number:02d}-B{len(blocks) + 1:03d}",
                    "interview_number": number,
                    "title": title[:180],
                    "documentary_stage": stage_of(title),
                    "start_line": line_no,
                    "end_line": None,
                    "line_count": 0,
                    "sections": [],
                    "organ_mentions": Counter(),
                    "evidence_term_mentions": Counter(),
                    "evidence_status": "UNADJUDICATED_SOURCE_INDEX",
                }

            if current is None:
                continue

            section = SECTION.fullmatch(line)
            if section:
                sections_total += 1
                current["sections"].append({
                    "line": line_no,
                    "title": section.group(1).strip(),
                })

            for organ, pattern in ORGANS.items():
                if pattern.search(line):
                    current["organ_mentions"][organ] += 1

            for term, pattern in EVIDENCE_TERMS.items():
                if pattern.search(line):
                    current["evidence_term_mentions"][term] += 1

    finish(total_lines)

    return {
        "schema": "dio.aemulus.interview_index.v1",
        "source_name": source.name,
        "source_sha256": digest.hexdigest(),
        "source_lines": total_lines,
        "interview_header_candidates": header_candidates,
        "indexed_blocks": len(blocks),
        "indexed_sections": sections_total,
        "coverage_note": (
            "Only strict interview header blocks are indexed. "
            "Preface material and unmatched headings are excluded."
        ),
        "blocks": blocks,
        "source_authenticated": False,
        "execution_verified": False,
        "composition_verified": False,
        "external_release": "REFUSE",
        "external_effects": False,
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--source",
        default="state/atlas/ATLAS_ZOO_INTERVIEW_CENSUS.txt",
    )
    parser.add_argument(
        "--output",
        default="state/aemulus/census/INTERVIEW_INDEX_M23.json",
    )
    args = parser.parse_args()

    source = Path(args.source).resolve(strict=True)
    output = Path(args.output).resolve()

    if source == output:
        raise SystemExit("REFUSE_SOURCE_OVERWRITE")

    result = build_index(source)

    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(
        json.dumps(result, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )

    print("=== AEMULUS M2.3 INTERVIEW INDEX ===")
    print("SOURCE_LINES:", result["source_lines"])
    print("SOURCE_SHA256:", result["source_sha256"])
    print("HEADER_CANDIDATES:", result["interview_header_candidates"])
    print("INDEXED_BLOCKS:", result["indexed_blocks"])
    print("INDEXED_SECTIONS:", result["indexed_sections"])

    print("\n=== INTERVIEWS 14–21 ===")
    for block in result["blocks"]:
        if not 14 <= block["interview_number"] <= 21:
            continue
        print(
            block["block_id"],
            f'LINES={block["start_line"]}-{block["end_line"]}',
            f'STAGE={block["documentary_stage"]}',
            f'TITLE={block["title"]}',
        )
        print("  ORGANS:", block["organ_mentions"])
        print("  EVIDENCE:", block["evidence_term_mentions"])

    print("\nSOURCE_AUTHENTICATED:", result["source_authenticated"])
    print("EXECUTION_VERIFIED:", result["execution_verified"])
    print("EXTERNAL_RELEASE:", result["external_release"])
    print("OUTPUT:", output)


if __name__ == "__main__":
    main()
