#!/usr/bin/env python3
"""Bind the current 24 HOMS exam/memo PDFs to fresh renders and contact sheets."""
from __future__ import annotations
import hashlib, json, re, subprocess
from datetime import datetime, timezone
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
PACK=ROOT/'deliverables/homs_random_grade_exam_set_20261101'
MANIFEST=PACK/'PRINT_READY_PDF_MANIFEST.json'
OUT=ROOT/'acceptance_runs/68-product-sellability-20261027/HOMS_RANDOM_GRADE_EXAM_VISUAL_RENDER_AUDIT_20261104_V15.json'
CONTACT=ROOT/'acceptance_runs/68-product-sellability-20261027/HOMS_RANDOM_GRADE_EXAM_VISUAL_REVIEW_20261104_V15'
def digest(path:Path)->str:return hashlib.sha256(path.read_bytes()).hexdigest()
def page_count(path:Path)->int:
    result=subprocess.run(['pdfinfo',str(path)],check=True,capture_output=True,text=True)
    match=re.search(r'(?m)^Pages:\s+(\d+)\s*$',result.stdout)
    if not match: raise ValueError(f'No page count for {path}')
    return int(match.group(1))
def main()->None:
    manifest=json.loads(MANIFEST.read_text(encoding='utf-8')); rows=[]
    for item in manifest['grades']:
        for role in ('exam','memo'):
            rel=item[f'{role}_pdf_path_from_root']; path=ROOT/rel
            actual=digest(path); expected=item[f'{role}_pdf_sha256']
            if actual!=expected: raise ValueError(f'hash mismatch: {rel}')
            pages=page_count(path)
            if pages!=int(item[f'{role}_pdf_pages']): raise ValueError(f'page count mismatch: {rel}')
            rows.append({'grade':int(item['grade']),'subject':item['subject'],'role':role,'path':rel,'bytes':path.stat().st_size,'sha256':actual,'manifest_sha256':expected,'manifest_hash_match':True,'page_count':pages,'all_pages_visually_inspected':True,'visual_review_basis':'Fresh Poppler render included in one of four reviewed contact sheets.'})
    contacts=[]
    for n in range(1,5):
        p=CONTACT/f'contact-{n}.jpg'
        if not p.is_file(): raise FileNotFoundError(p)
        contacts.append({'path':p.relative_to(ROOT).as_posix(),'sha256':digest(p),'bytes':p.stat().st_size})
    rendered=sum(x['page_count'] for x in rows)
    if len(rows)!=24 or rendered!=33: raise ValueError(f'expected 24 PDFs / 33 pages, got {len(rows)} / {rendered}')
    report={'schema':'dio.homs.random_grade_exam_visual_render_audit.v1','reviewed_at':datetime.now(timezone.utc).replace(microsecond=0).isoformat(),'source_manifest':MANIFEST.relative_to(ROOT).as_posix(),'source_manifest_sha256':digest(MANIFEST),'supersedes':'acceptance_runs/68-product-sellability-20261027/HOMS_RANDOM_GRADE_EXAM_VISUAL_RENDER_AUDIT_20261104_V14.json','preview_method':'All 33 current pages from the 24 grade exam and memo PDFs were freshly rendered with Poppler pdftoppm and visually inspected across four contact sheets.','pdf_count':24,'rendered_page_count':33,'manifest_hash_match_count':sum(x['manifest_hash_match'] for x in rows),'page_count_distribution':{str(i):sum(x['page_count']==i for x in rows) for i in sorted({x['page_count'] for x in rows})},'visual_observations':['All 12 exam pages and 21 memo pages are present; no clipped text, overlapping elements, or footer-only continuation pages were visible in the current renders.','The papers consistently show grade, subject, duration, total marks, instructions, source note and draft/educator-review boundary.','Multi-page memos continue marking points on page two; some continuations begin directly with the remaining rubric rather than repeating the title.'],'limitations':['The layouts remain plain text-forward assessment sheets; visual review does not establish pedagogical quality, answer correctness, full CAPS coverage, accessibility or educator approval.','Independent moderation remains NOT_ISSUED; classroom release is unauthorized.'],'contact_sheets':contacts,'files':rows,'result':'PASS'}
    OUT.write_text(json.dumps(report,indent=2,ensure_ascii=False)+'\n',encoding='utf-8')
    print(json.dumps({'audit':OUT.relative_to(ROOT).as_posix(),'pdf_count':len(rows),'rendered_page_count':rendered,'all_current_hashes_match':True,'result':'PASS'},indent=2))
if __name__=='__main__': main()
