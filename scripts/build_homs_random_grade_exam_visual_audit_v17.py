#!/usr/bin/env python3
"""Render current HOMS Grade 1–12 PDFs into inspectable contact sheets and a hash audit."""
from __future__ import annotations
import hashlib, json, subprocess, tempfile
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont
ROOT=Path(__file__).resolve().parents[1]
PACK=ROOT/'deliverables/homs_random_grade_exam_set_20261101'
MANIFEST=PACK/'PRINT_READY_PDF_MANIFEST.json'
OUT=ROOT/'acceptance_runs/68-product-sellability-20261027/HOMS_RANDOM_GRADE_EXAM_VISUAL_REVIEW_20261105_V17'
AUDIT=PACK/'visual_review/HOMS_RANDOM_GRADE_EXAM_VISUAL_RENDER_AUDIT_20261105_V17.json'
def sha(path:Path)->str:return hashlib.sha256(path.read_bytes()).hexdigest()
def page_count(path:Path)->int:
    raw=subprocess.run(['pdfinfo',str(path)],check=True,capture_output=True,text=True).stdout
    for line in raw.splitlines():
        if line.startswith('Pages:'):return int(line.split(':',1)[1].strip())
    raise ValueError(f'Cannot read page count: {path}')
def main()->None:
    manifest=json.loads(MANIFEST.read_text())
    if OUT.exists() or AUDIT.exists():raise SystemExit('Refusing to overwrite an existing V16 visual review')
    OUT.mkdir(parents=True)
    rows=[]
    with tempfile.TemporaryDirectory(prefix='homs-v16-') as temp:
        rendered=[]
        for grade in manifest['grades']:
            for role in ('exam','memo'):
                rel=grade[f'{role}_pdf_path_from_root']; path=ROOT/rel
                digest=sha(path); expected=grade[f'{role}_pdf_sha256']
                if digest!=expected:raise ValueError(f'Manifest hash mismatch: {rel}')
                pages=page_count(path)
                if pages!=int(grade[f'{role}_pdf_pages']):raise ValueError(f'Manifest page count mismatch: {rel}')
                prefix=Path(temp)/f'g{grade["grade"]:02d}-{role}'
                subprocess.run(['pdftoppm','-jpeg','-scale-to','650','-jpegopt','quality=78',str(path),str(prefix)],check=True,capture_output=True)
                images=sorted(Path(temp).glob(prefix.name+'-*.jpg'))
                if len(images)!=pages:raise ValueError(f'Poppler render page count mismatch: {rel}')
                rows.append({'grade':int(grade['grade']),'subject':grade['subject'],'role':role,'path':rel,'sha256':digest,'manifest_sha256':expected,'manifest_hash_match':True,'page_count':pages,'all_pages_rendered':True})
                for index,image_path in enumerate(images,1):rendered.append((int(grade['grade']),role,index,image_path))
        if len(rows)!=24:raise ValueError('Expected 24 current PDFs')
        rendered.sort(key=lambda item:(item[0],item[1],item[2]))
        contact_files=[]
        thumb_w,thumb_h=302,426
        columns,per_sheet=4,8
        for sheet_index in range((len(rendered)+per_sheet-1)//per_sheet):
            group=rendered[sheet_index*per_sheet:(sheet_index+1)*per_sheet]
            rows_n=(len(group)+columns-1)//columns
            canvas=Image.new('RGB',(columns*thumb_w,rows_n*(thumb_h+34)), '#e8e6e0')
            draw=ImageDraw.Draw(canvas)
            for idx,(grade,role,page,image_path) in enumerate(group):
                im=Image.open(image_path).convert('RGB'); im.thumbnail((thumb_w-12,thumb_h-10))
                x=(idx%columns)*thumb_w+(thumb_w-im.width)//2
                y=(idx//columns)*(thumb_h+34)+26+(thumb_h-im.height)//2
                draw.text(((idx%columns)*thumb_w+8,(idx//columns)*(thumb_h+34)+5),f'Grade {grade:02d} · {role.upper()} · p{page}',fill='#111111')
                canvas.paste(im,(x,y))
            out=OUT/f'contact-{sheet_index+1}.jpg';canvas.save(out,quality=88,optimize=True)
            contact_files.append({'path':out.relative_to(ROOT).as_posix(),'sha256':sha(out),'bytes':out.stat().st_size,'page_thumbnails':len(group)})
    result={'schema':'dio.homs.random_grade_exam_visual_render_audit.v1','version':'V17','reviewed_at_utc':None,'source_manifest':MANIFEST.relative_to(ROOT).as_posix(),'source_manifest_sha256':sha(MANIFEST),'supersedes':'visual_review/HOMS_RANDOM_GRADE_EXAM_VISUAL_RENDER_AUDIT_20261104_V16.json','pdf_count':len(rows),'rendered_page_count':len(rendered),'manifest_hash_match_count':sum(x['manifest_hash_match'] for x in rows),'all_pages_rendered':True,'all_pages_visually_inspected':False,'visual_review_state':'AWAITING_VISUAL_INSPECTION','visual_observations':[],'limitations':['Rendering and hash checks do not establish assessment correctness, accessibility, full CAPS coverage, or educator approval.','Independent moderation remains pending; classroom release is unauthorized.'],'contact_sheets':contact_files,'files':rows,'result':'PENDING_REVIEW'}
    AUDIT.parent.mkdir(parents=True,exist_ok=True);AUDIT.write_text(json.dumps(result,indent=2,ensure_ascii=False)+'\n')
    print(json.dumps({'audit':AUDIT.relative_to(ROOT).as_posix(),'pdf_count':len(rows),'rendered_pages':len(rendered),'contact_sheets':len(contact_files),'state':'AWAITING_VISUAL_INSPECTION'},indent=2))
if __name__=='__main__':main()
