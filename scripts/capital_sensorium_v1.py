#!/usr/bin/env python3
"""Capital Sensorium V1 CLI. No automated outreach, crawling or submissions."""
from __future__ import annotations
import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from market_capital.census import CapitalCensus
from market_capital.sensorium_ingest import ingest_records


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--input", type=Path, required=True, help="JSON research records")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--db", type=Path, default=ROOT/"state/market_capital/census/capital_support.sqlite")
    ap.add_argument("--receipt", type=Path, default=ROOT/"state/market_capital/census/CAPITAL_SENSORIUM_V1_RECEIPT.json")
    args = ap.parse_args()
    payload = json.loads(args.input.read_text(encoding="utf-8"))
    if not isinstance(payload, dict) or payload.get("schema") != "dio.capital.sensorium_source_batch.v1":
        raise SystemExit("Unsupported manifest schema")
    records = payload.get("records")
    if not isinstance(records, list):
        raise SystemExit("records must be an array")
    receipt = ingest_records(CapitalCensus(args.db), records, dry_run=args.dry_run)
    if not args.dry_run:
        args.receipt.parent.mkdir(parents=True, exist_ok=True)
        args.receipt.write_text(json.dumps(receipt, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps(receipt, indent=2))
    if not args.dry_run:
        from market_capital.cockpit import capital_support_cockpit
        state = capital_support_cockpit(ROOT)
        print("\n=== CAPITAL COCKPIT ===")
        for item in state.get("items") or []:
            print(item.get("rank"), item.get("organisation"), item.get("priority_score"), (item.get("action_recommendation") or {}).get("recommendation"))

if __name__ == "__main__":
    main()
