#!/usr/bin/env python3
"""Build a local operator advisory artifact; never write into production stores."""
import argparse
import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from market_command.commercial_opportunity_projection import build_projection, render_markdown


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--dio-root', type=Path, required=True)
    p.add_argument('--dossiers', type=Path, required=True)
    p.add_argument('--triage', type=Path)
    p.add_argument('--out', type=Path, required=True)
    a = p.parse_args()
    if a.out.exists():
        raise SystemExit('REFUSE: OUTPUT_ALREADY_EXISTS')
    dossier = json.loads(a.dossiers.read_text())
    triage = json.loads(a.triage.read_text()) if a.triage else None
    result = build_projection(a.dio_root, dossier, triage=triage)
    a.out.mkdir(parents=True, exist_ok=False)
    (a.out/'COMMERCIAL_OPPORTUNITIES.json').write_text(json.dumps(result, indent=2, ensure_ascii=False)+'\n')
    (a.out/'OPERATOR_REVIEW.md').write_text(render_markdown(result))
    (a.out/'RUN_RECEIPT.json').write_text(json.dumps({'schema':result['schema']+'.receipt', 'sha256':result['sha256'],
        'items':len(result['items']), 'release':'REFUSE','external_effects':False}, indent=2)+'\n')
    print('OPPORTUNITIES=',len(result['items']), 'RELEASE=REFUSE', 'SHA256=',result['sha256'])

if __name__ == '__main__':
    main()
