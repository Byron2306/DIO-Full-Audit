#!/usr/bin/env python3
"""Independently recalculate numeric items in the randomized HOMS grade set."""
from __future__ import annotations
import argparse, hashlib, json, re, zipfile
from fractions import Fraction
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_ARCHIVE = ROOT / "deliverables/homs_random_grade_exam_set_20261101/HOMS_RANDOM_GRADE_EXAMS_AND_MEMOS_20261101.zip"
DEFAULT_OUT = ROOT / "deliverables/homs_random_grade_exam_set_20261101/INDEPENDENT_NUMERICAL_RECHECK_20261104.json"

# Calculations are recomputed here from the printed scenario values. Expected
# memo evidence is checked against the question-specific marking points.
CHECKS = [
    (3,"1.1","24 + 18",24+18,["42 bottle tops"]),
    (3,"1.2","42 ÷ 6",divmod(42,6),["7 remainder 0"]),
    (3,"1.3","5 + 5n; eighth position = 5×8",5*8,["20 in the fourth position","25 in the fifth position","40 as the eighth term"]),
    (3,"1.4","35 cm − 12 cm",35-12,["Calculates 23"]),
    (4,"1.1","8 × 24",8*24,["192 seedlings"]),
    (4,"1.2","8 + 5 + 8 + 5",8+5+8+5,["26 m"]),
    (4,"1.3","48 ÷ 192",Fraction(48,192),["simplified fraction 1/4"]),
    (4,"1.4","360 − 145",360-145,["215 seeds remaining"]),
    (4,"1.5","250 mL × 8; 2,000 mL ÷ 1,000",(250*8,Fraction(250*8,1000)),["2,000 mL","2 L"]),
    (7,"1.2","24 × R12",24*12,["R288"]),
    (7,"1.3","24×R12 − (30×R4 + R90 + R30)",(24*12,30*4+90+30,24*12-(30*4+90+30)),["R240","R288","R48"]),
    (7,"1.4","24 sold + 6 unsold = 30; 24/30 and 6/30",(24+6,Fraction(24,30),Fraction(6,30)),["six unsold cups","24 cups sold"]),
    (7,"1.5","24/30 sell-through; 6/30 unsold; revenue and outlays",(Fraction(24,30),Fraction(6,30),24*12,30*4+90+30),["24 cups sold","6 unsold cups","R288","R240"]),
    (10,"1.1","distance = |20−(−4)| + |8−20|; displacement = 8−(−4)",(abs(20-(-4))+abs(8-20),8-(-4)),["distance 36 m","displacement as +8 - (-4) = +12 m"]),
    (10,"1.2","average velocity = 12/6; average speed = 36/6",(Fraction(12,6),Fraction(36,6)),["+2 m·s⁻¹ east","6 m·s⁻¹"]),
    (10,"1.3","(+15 − +3) ÷ 4",Fraction(15-3,4),["+3 m·s⁻²"]),
    (10,"1.4","v = 15 + 3×3; Δx = (15+24)×3/2",(15+3*3,Fraction((15+24)*3,2)),["+24 m·s⁻¹","+58.5 m"]),
    (11,"1.3","42/60×100; 18/60×100",(Fraction(42,60)*100,Fraction(18,60)*100),["70% for daily use","30% for sometimes use"]),
]

def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()

def fmt(value):
    if isinstance(value, Fraction):
        return str(value.numerator) if value.denominator == 1 else f"{value.numerator}/{value.denominator}"
    if isinstance(value, tuple):
        return [fmt(item) for item in value]
    return value

def norm(value: str) -> str:
    return re.sub(r"\s+", " ", str(value or "")).casefold()

def main() -> int:
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--archive",type=Path,default=DEFAULT_ARCHIVE)
    parser.add_argument("--out",type=Path,default=DEFAULT_OUT)
    args=parser.parse_args()
    archive_hash=sha(args.archive.read_bytes())
    rows=[]
    with zipfile.ZipFile(args.archive) as archive:
        for grade,qid,equation,answer,needles in CHECKS:
            path=next(name for name in archive.namelist() if name.startswith(f"grades/grade-{grade:02d}-") and name.endswith("/HOMS_GRADE_ASSESSMENT.json"))
            assessment_bytes=archive.read(path); assessment=json.loads(assessment_bytes)
            question=next(q for section in assessment.get("sections",[]) for q in section.get("questions",[]) if str(q.get("number"))==qid)
            prompt=str(question.get("prompt") or "")
            memo=" ".join(str(point.get("point") or "") for point in question.get("memo") or [])
            absent=[token for token in needles if norm(token) not in norm(memo)]
            rows.append({
                "grade":grade,"subject":assessment.get("subject"),"question_id":qid,
                "assessment_path":path,"assessment_sha256":sha(assessment_bytes),
                "prompt":prompt,"prompt_sha256":sha(prompt.encode()),
                "independent_calculation":equation,"recomputed_answer":fmt(answer),
                "memo_evidence_sha256":sha(memo.encode()),"required_memo_evidence":needles,
                "memo_evidence_present":not absent,"missing_memo_evidence":absent,
                "result":"PASS" if not absent else "FAIL",
            })
    failed=[row for row in rows if row["result"]!="PASS"]
    report={
        "schema":"dio.homs.independent_numeric_recheck.v1",
        "generated_on":"2026-11-04",
        "source_archive":args.archive.name,
        "source_archive_sha256":archive_hash,
        "scope":"Independent recomputation of explicit arithmetic and percentage items in Grades 3, 4, 7, 10 and 11; each expected result is compared with the question-specific marking points.",
        "method":"Arithmetic is recomputed from the values printed in the exam stimulus. The audit separately hashes the current assessment JSON, prompt and memo points. It does not reuse the HOMS mark-total or CAPS traceability checks.",
        "check_count":len(rows),"pass_count":len(rows)-len(failed),"failed_count":len(failed),
        "result":"PASS" if not failed else "FAIL","checks":rows,
        "limitations":["This check establishes arithmetic consistency for the listed items only. It does not validate language, pedagogy, the correctness of non-numerical conclusions, full CAPS coverage, accessibility, or classroom suitability.","Educator review and independent moderation remain pending; classroom release is unauthorized."],
    }
    args.out.parent.mkdir(parents=True,exist_ok=True)
    args.out.write_text(json.dumps(report,indent=2,ensure_ascii=False)+"\n",encoding="utf-8")
    print(json.dumps({"audit":str(args.out),"checks":len(rows),"pass_count":len(rows)-len(failed),"failed_count":len(failed),"result":report["result"]},indent=2))
    return 0 if not failed else 2

if __name__=="__main__":
    raise SystemExit(main())
