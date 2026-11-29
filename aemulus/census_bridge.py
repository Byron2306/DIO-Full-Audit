"""AEMULUS M2.2: bounded, read-only ATLAS census evidence extraction."""

from __future__ import annotations

import argparse
import hashlib
import json
import re
from collections import deque
from pathlib import Path

ORGANS = {
    "SOPHIA": re.compile(r"\bSOPHIA\b", re.I),
    "HOMS": re.compile(r"\bHOMS\b", re.I),
    "EVIDEX": re.compile(r"\bEVIDEX\b", re.I),
    "ARDA": re.compile(r"\bARDA\b|\bVALINOR\b", re.I),
    "BEAST": re.compile(r"\bBEAST(?:[- ]ZERO)?\b", re.I),
}

EVIDENCE_TERMS = {
    "IMPLEMENTATION": re.compile(
        r"\bimplemented\b|\bimplementation\b|\bsource path\b", re.I
    ),
    "TEST": re.compile(
        r"\btest(?:ed|s)?\b|\bregression\b|\bgauntlet\b", re.I
    ),
    "ACCEPTANCE": re.compile(
        r"\bacceptance\b|\baccepted\b", re.I
    ),
    "EXECUTION": re.compile(
        r"\bexecution\b|\bruntime\b|\bexecuted\b", re.I
    ),
    "COMPOSITION": re.compile(
        r"\bcomposition\b|\bcomposable\b|\bcross.organ\b", re.I
    ),
    "BOUNDARY": re.compile(
        r"\brefus(?:e|al|ed)\b|\bauthority\b|\blimitation\b"
        r"|\bnot verified\b|\bblocker\b", re.I
    ),
    "RECEIPT": re.compile(
        r"\breceipt\b|\bdigest\b|\bsha256\b|\bverdict\b", re.I
    ),
}

INTERVIEW = re.compile(
    r"\bINTERVIEW\s+(\d+)\b", re.I
)

MAX_LINE_CHARS = 2000


def classify(line):
    return [
        name for name, pattern in EVIDENCE_TERMS.items()
        if pattern.search(line)
    ]


def extract(source, *, limit_per_organ=60):
    source = Path(source)
    if not source.is_file():
        raise FileNotFoundError(source)
    if limit_per_organ < 1:
        raise ValueError("INVALID_LIMIT")

    findings = {name: [] for name in ORGANS}
    matches = {name: 0 for name in ORGANS}
    category_counts = {name: {} for name in ORGANS}

    recent = deque(maxlen=3)
    interview = None
    sha = hashlib.sha256()
    line_count = 0

    with source.open("rb") as handle:
        for number, raw in enumerate(handle, 1):
            sha.update(raw)
            line_count = number
            line = raw.decode("utf-8", errors="replace").rstrip("\r\n")

            header = INTERVIEW.search(line)
            if header:
                interview = header.group(1)

            categories = classify(line)

            for organ, pattern in ORGANS.items():
                if not pattern.search(line):
                    continue

                matches[organ] += 1

                for category in categories:
                    category_counts[organ][category] = (
                        category_counts[organ].get(category, 0) + 1
                    )

                if len(findings[organ]) >= limit_per_organ:
                    continue

                findings[organ].append({
                    "source_line": number,
                    "interview_number_hint": interview,
                    "text": line[:MAX_LINE_CHARS],
                    "text_truncated": len(line) > MAX_LINE_CHARS,
                    "context_before": [
                        {
                            "line": n,
                            "text": value[:MAX_LINE_CHARS],
                        }
                        for n, value in recent
                    ],
                    "evidence_term_matches": categories,
                    "raw_line_sha256": hashlib.sha256(raw).hexdigest(),
                    "evidence_status": "UNADJUDICATED_CENSUS_EXTRACT",
                })

            recent.append((number, line))

    return {
        "schema": "dio.aemulus.census_extract.v1",
        "source_name": source.name,
        "source_sha256": sha.hexdigest(),
        "source_lines": line_count,
        "extraction_method": "BOUNDED_KEYWORD_AND_CONTEXT",
        "extraction_complete": False,
        "extraction_complete_reason": (
            "Samples are bounded per organ; matches are lexical, "
            "not an exhaustive semantic capability inventory."
        ),
        "match_counts": matches,
        "evidence_term_counts": category_counts,
        "findings": findings,
        "source_authenticated": False,
        "capability_execution_verified": False,
        "composition_verified": False,
        "comparative_verdict": "UNDETERMINED",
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
        default="state/aemulus/census/CENSUS_EXTRACT_M22.json",
    )
    parser.add_argument("--limit", type=int, default=60)
    args = parser.parse_args()

    source = Path(args.source).resolve(strict=True)
    output = Path(args.output).resolve()

    if output == source:
        raise ValueError("OUTPUT_MUST_NOT_OVERWRITE_SOURCE")

    result = extract(source, limit_per_organ=args.limit)

    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(
        json.dumps(result, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )

    print("=== AEMULUS M2.2 CENSUS EXTRACTION ===")
    print("SOURCE_LINES:", result["source_lines"])
    print("SOURCE_SHA256:", result["source_sha256"])

    for organ, count in result["match_counts"].items():
        print(
            organ,
            "MATCHES:", count,
            "EXTRACTED:", len(result["findings"][organ]),
            "CATEGORIES:", result["evidence_term_counts"][organ],
        )

    print("EXECUTION_VERIFIED:", result["capability_execution_verified"])
    print("EXTERNAL_RELEASE:", result["external_release"])
    print("OUTPUT:", output)


if __name__ == "__main__":
    main()
