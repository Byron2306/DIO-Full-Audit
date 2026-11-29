import tempfile
import unittest
from pathlib import Path

from aemulus.interview_index import build_index


class InterviewIndexTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.source = Path(self.temp.name) / "census.txt"
        self.source.write_text(
            "Preface material\n"
            "INTERVIEW 14 RAW ARCHAEOLOGY — SOPHIA\n"
            "Sophia runtime execution receipt\n"
            "=== A. TEST EVIDENCE ===\n"
            "Sophia test refused\n"
            "END INTERVIEW 14 RAW ARCHAEOLOGY — SOPHIA\n"
            "ATLAS ZOO INTERVIEW 15 — ARDA — OS-GRADE CLOSEOUT\n"
            "ARDA Valinor authority boundary\n"
            "INTERVIEW 19 — AEMULUS — DESIGN SPECIFICATION\n"
            "Aemulus comparison composition\n",
            encoding="utf-8",
        )

    def test_real_headers_not_end_markers(self):
        result = build_index(self.source)
        self.assertEqual(result["indexed_blocks"], 3)
        self.assertEqual(
            [b["interview_number"] for b in result["blocks"]],
            [14, 15, 19],
        )

    def test_line_boundaries(self):
        blocks = build_index(self.source)["blocks"]
        self.assertEqual(
            (blocks[0]["start_line"], blocks[0]["end_line"]),
            (2, 6),
        )
        self.assertEqual(
            (blocks[1]["start_line"], blocks[1]["end_line"]),
            (7, 8),
        )

    def test_documentary_stage(self):
        blocks = build_index(self.source)["blocks"]
        self.assertEqual(
            [b["documentary_stage"] for b in blocks],
            [
                "RAW_ARCHAEOLOGY",
                "CAPABILITY_CLOSEOUT",
                "DESIGN_SPECIFICATION",
            ],
        )

    def test_section_and_organ_counts(self):
        result = build_index(self.source)
        self.assertEqual(result["indexed_sections"], 1)
        self.assertEqual(
            result["blocks"][0]["organ_mentions"]["SOPHIA"], 4
        )

    def test_refusal_is_not_execution_proof(self):
        result = build_index(self.source)
        self.assertFalse(result["execution_verified"])
        self.assertFalse(result["composition_verified"])

    def test_source_integrity(self):
        first = build_index(self.source)
        second = build_index(self.source)
        self.assertEqual(
            first["source_sha256"], second["source_sha256"]
        )

    def test_external_release_refused(self):
        result = build_index(self.source)
        self.assertEqual(result["external_release"], "REFUSE")
        self.assertFalse(result["external_effects"])


if __name__ == "__main__":
    unittest.main()
