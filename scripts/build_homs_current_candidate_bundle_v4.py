#!/usr/bin/env python3
"""Package the current source-bound HOMS Grade 1–12 draft candidate batch."""
from __future__ import annotations

import hashlib
import json
import shutil
import zipfile
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BATCH = ROOT / "acceptance_runs/68-product-sellability-20261027/HOMS_EXAM_CUSTOMER_GRADE_BATCH_20261105_G12_SOURCEFIX_V2"
OUT = ROOT / "deliverables/homs_best_randomized_exam_candidates_20261105_v4"


def sha(path: Path | bytes) -> str:
    raw = path if isinstance(path, bytes) else path.read_bytes()
    return hashlib.sha256(raw).hexdigest()


def main() -> int:
    receipt_path = BATCH / "HOMS_EXAM_CUSTOMER_GRADE_BATCH_RECEIPT.json"
    receipt = json.loads(receipt_path.read_text(encoding="utf-8"))
    if (receipt.get("grade_count") != 12 or receipt.get("random_seed") != 20261101
            or receipt.get("classroom_release_authorized") is not False
            or receipt.get("educator_review_required") is not True
            or receipt.get("independent_moderation_decision") != "NOT_ISSUED"):
        raise ValueError("current batch is incomplete or has crossed the classroom release boundary")
    if OUT.exists():
        contents = list(OUT.iterdir())
        if contents:
            raise FileExistsError(f"refusing to overwrite existing candidate bundle: {OUT}")
    OUT.mkdir(parents=True)
    grades = []
    candidate_items = []
    for grade in range(1, 13):
        source = BATCH / f"grade-{grade:02d}"
        target = OUT / f"grade-{grade:02d}"
        package = json.loads((source / "CUSTOMER_PACKAGE_RECEIPT.json").read_text(encoding="utf-8"))
        run = next((row for row in receipt["results"] if row["grade"] == grade), None)
        if not run or package.get("grade") != grade or package.get("random_seed") != receipt["random_seed"]:
            raise ValueError(f"grade {grade} package is missing or not bound to the batch")
        if package.get("classroom_release_authorized") is not False or package.get("educator_review_required") is not True:
            raise ValueError(f"grade {grade} package has an invalid release boundary")
        quality = package.get("educator_item_quality_review") or {}
        if (quality.get("question_row_count") != package.get("question_count")
                or quality.get("blank_educator_decisions") is not True
                or quality.get("independent_moderation_decision") != "NOT_ISSUED"):
            raise ValueError(f"grade {grade} is missing its uncompleted educator review")
        hashes = {row["path"]: row["sha256"] for row in package.get("outputs", [])}
        expected = {
            f"documents/GRADE_{grade:02d}_DRAFT_EXAM.docx",
            f"documents/GRADE_{grade:02d}_DRAFT_MARKING_MEMO.docx",
            f"documents/GRADE_{grade:02d}_DRAFT_EXAM.pdf",
            f"documents/GRADE_{grade:02d}_DRAFT_MARKING_MEMO.pdf",
            "EDUCATOR_ITEM_QUALITY_REVIEW.csv", "EDUCATOR_ITEM_QUALITY_REVIEW_GUIDE.md",
            "EDUCATOR_ITEM_QUALITY_REVIEW.html", "EDUCATOR_ITEM_QUALITY_REVIEW_VALIDATION.json",
            "CUSTOMER_EXAM_PACKAGE.html",
        }
        if set(hashes) != expected:
            raise ValueError(f"grade {grade} outputs differ from the required customer draft package")
        target.mkdir()
        file_rows = []
        for relative, digest in sorted(hashes.items()):
            source_file = source / relative
            if not source_file.is_file() or sha(source_file) != digest:
                raise ValueError(f"grade {grade} artifact is missing or stale: {relative}")
            dest = target / relative
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(source_file, dest)
            file_rows.append({"path": dest.relative_to(OUT).as_posix(), "sha256": sha(dest), "bytes": dest.stat().st_size})
        for relative in ("CUSTOMER_EXECUTION_RECEIPT.json", "CUSTOMER_PACKAGE_RECEIPT.json"):
            source_file = source / relative
            dest = target / relative
            shutil.copy2(source_file, dest)
            file_rows.append({"path": dest.relative_to(OUT).as_posix(), "sha256": sha(dest), "bytes": dest.stat().st_size})
        grades.append({
            "grade": grade, "subject": package["subject"], "total_marks": package["total_marks"],
            "duration_minutes": package["duration_minutes"], "question_count": package["question_count"],
            "caps_question_mapping_count": package["caps_question_mapping_count"],
            "exam_pdf_sha256": package["exam_pdf_sha256"], "memo_pdf_sha256": package["memo_pdf_sha256"],
            "assessment_json_sha256": package["assessment_json_sha256"], "caps_source_sha256": package["caps_source_sha256"],
            "educator_review_state": "NEEDS_EDUCATOR_COMPLETION", "classroom_release_authorized": False,
            "exam_pdf": f"grade-{grade:02d}/documents/GRADE_{grade:02d}_DRAFT_EXAM.pdf",
            "memo_pdf": f"grade-{grade:02d}/documents/GRADE_{grade:02d}_DRAFT_MARKING_MEMO.pdf",
            "educator_review_csv": f"grade-{grade:02d}/EDUCATOR_ITEM_QUALITY_REVIEW.csv",
            "files": file_rows,
        })
        candidate_items.append({
            "grade": grade, "subject": package["subject"], "marks": package["total_marks"],
            "duration_minutes": package["duration_minutes"], "question_count": package["question_count"],
            "caps_question_mapping_count": package["caps_question_mapping_count"],
            "selected_batch": BATCH.name, "batch_created_at_utc": receipt.get("created_at_utc"),
            "artifacts": {
                "exam_pdf": {"path": (source / f"documents/GRADE_{grade:02d}_DRAFT_EXAM.pdf").relative_to(ROOT).as_posix(), "sha256": package["exam_pdf_sha256"]},
                "memo_pdf": {"path": (source / f"documents/GRADE_{grade:02d}_DRAFT_MARKING_MEMO.pdf").relative_to(ROOT).as_posix(), "sha256": package["memo_pdf_sha256"]},
            },
            "educator_review": {
                "validation_issue_count": quality.get("validation_issue_count"),
                "mark_balance_verified": quality.get("automated_memo_mark_balance_all_pass") is True,
                "educator_decisions_blank": quality.get("blank_educator_decisions") is True,
                "review_csv": (source / "EDUCATOR_ITEM_QUALITY_REVIEW.csv").relative_to(ROOT).as_posix(),
                "review_guide": (source / "EDUCATOR_ITEM_QUALITY_REVIEW_GUIDE.md").relative_to(ROOT).as_posix(),
            },
            "scope_note": "Grade 12 is a focused assessment on selected topics, not a full CAPS examination." if grade == 12 else None,
        })

    (OUT / "source_receipts").mkdir()
    shutil.copy2(receipt_path, OUT / "source_receipts/HOMS_EXAM_CUSTOMER_GRADE_BATCH_RECEIPT.json")
    receipt_copy = OUT / "source_receipts/HOMS_EXAM_CUSTOMER_GRADE_BATCH_RECEIPT.json"
    readme = """# HOMS randomized exam candidates — Grades 1–12\n\nThis bundle contains the current source-bound draft exam and marking memo for every grade, editable DOCX and print PDF versions, question-level CAPS references in each customer package, and a blank educator review sheet per question. Open `index.html` for navigation.\n\nThe batch is randomized with seed `20261101`. Grade 2's memo accepts valid singular determiners; Grade 7 Question 1.5 states its four evidence requirements explicitly. All 12 grade packages were regenerated from the current assessment sources.\n\n## Review boundary\n\nThese are draft candidates. The automated package checks establish artifact identity, question/memo presence, CAPS source/page bindings, mark totals and blank review forms. They do not establish full curriculum coverage, question validity, fairness, teaching suitability, or educator approval. No independent moderation or classroom release is authorized. Grade 12 is a focused assessment on selected topics, not a full CAPS Grade 12 examination.\n"""
    (OUT / "README.md").write_text(readme, encoding="utf-8")
    # Reuse the self-contained offline navigation page, whose relative grade paths are stable.
    prior_index = ROOT / "deliverables/homs_best_randomized_exam_candidates_20261104_v2/index.html"
    if not prior_index.is_file():
        raise FileNotFoundError("prior offline navigation page is required")
    shutil.copy2(prior_index, OUT / "index.html")
    shortlist = {
        "schema": "dio.homs.exam.candidate_shortlist.v2",
        "saved_at": datetime.now().date().isoformat(),
        "selection_basis": "Use the complete current customer-route batch regenerated from the current randomized CAPS-linked grade sources. Selection binds exact exam and memo PDF bytes and editable DOCX/review artifacts; it is a source-owned correction and mechanical artifact selection, not an independent academic ranking.",
        "batch_receipt_sha256": {BATCH.name: sha(receipt_path)},
        "grade_count": 12, "random_seed": receipt["random_seed"],
        "classroom_release_authorized": False, "educator_review_required": True,
        "independent_moderation_decision": "NOT_ISSUED", "items": candidate_items,
    }
    shortlist_path = OUT / "source_receipts/HOMS_BEST_EXAM_CANDIDATES_SHORTLIST_20261105_V4.json"
    shortlist_path.write_text(json.dumps(shortlist, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    catalog_shortlist = ROOT / "acceptance_runs/68-product-sellability-20261027/HOMS_BEST_EXAM_CANDIDATES_SHORTLIST_20261105_V4.json"
    catalog_shortlist.write_bytes(shortlist_path.read_bytes())
    manifest = {
        "schema": "dio.homs.exam.curated_candidate_bundle.v1",
        "selection_manifest_path": shortlist_path.relative_to(OUT).as_posix(),
        "selection_manifest_sha256": sha(shortlist_path),
        "source_batch_receipt_sha256": {BATCH.name: sha(receipt_path)},
        "grade_count": 12, "random_seed": receipt["random_seed"], "grades": grades,
        "educator_review_required": True, "independent_moderation_decision": "NOT_ISSUED",
        "classroom_release_authorized": False,
        "claim_boundary": "Automated integrity and packaging evidence; no educator, expert, customer, or classroom approval is implied.",
    }
    manifest_path = OUT / "CANDIDATE_BUNDLE_MANIFEST.json"
    manifest_path.write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    listed = []
    for path in sorted(OUT.rglob("*")):
        if path.is_file() and path != OUT / "HOMS_RANDOMIZED_EXAM_CANDIDATES_GRADES_01_12.zip" and path != manifest_path:
            listed.append({"path": path.relative_to(OUT).as_posix(), "sha256": sha(path), "bytes": path.stat().st_size})
    manifest["bundle_artifacts"] = listed
    manifest_path.write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    archive_path = OUT / "HOMS_RANDOMIZED_EXAM_CANDIDATES_GRADES_01_12.zip"
    with zipfile.ZipFile(archive_path, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as archive:
        for row in listed:
            info = zipfile.ZipInfo(row["path"], date_time=(2026, 11, 5, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            archive.writestr(info, (OUT / row["path"]).read_bytes())
        info = zipfile.ZipInfo("CANDIDATE_BUNDLE_MANIFEST.json", date_time=(2026, 11, 5, 0, 0, 0))
        info.compress_type = zipfile.ZIP_DEFLATED
        archive.writestr(info, manifest_path.read_bytes())
    with zipfile.ZipFile(archive_path) as archive:
        if set(archive.namelist()) != {row["path"] for row in listed} | {"CANDIDATE_BUNDLE_MANIFEST.json"}:
            raise ValueError("candidate archive members differ from the manifest")
        for row in listed:
            if sha(OUT / row["path"]) != row["sha256"] or sha(archive.read(row["path"])) != row["sha256"]:
                raise ValueError(f"candidate bundle integrity mismatch: {row['path']}")
        if sha(archive.read("CANDIDATE_BUNDLE_MANIFEST.json")) != sha(manifest_path):
            raise ValueError("candidate archive manifest mismatch")
    print(json.dumps({"bundle": OUT.relative_to(ROOT).as_posix(), "grade_count": len(grades),
                      "artifact_count": len(listed), "zip_sha256": sha(archive_path),
                      "all_bundle_hashes_verified": True, "classroom_release_authorized": False}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
