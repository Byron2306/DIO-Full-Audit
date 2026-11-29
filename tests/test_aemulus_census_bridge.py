import tempfile
import unittest
from pathlib import Path

from aemulus.census_bridge import extract


class CensusBridgeTests(unittest.TestCase):

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.source = Path(self.temp.name) / "census.txt"
        self.source.write_text(
            "INTERVIEW 14 SOPHIA\n"
            "Sophia assessment ecology implementation\n"
            "HOMS Exam execution blocked by authority\n"
            "ARDA Valinor test receipt\n"
            "Evidex evidence custody\n"
            "BEAST governed learning composition\n",
            encoding="utf-8",
        )

    def test_five_organs_found(self):
        result = extract(self.source)
        self.assertEqual(set(result["findings"]), {
            "SOPHIA", "HOMS", "ARDA", "EVIDEX", "BEAST"
        })
        self.assertTrue(all(result["match_counts"].values()))

    def test_source_lines_preserved(self):
        result = extract(self.source)
        self.assertEqual(
            result["findings"]["HOMS"][0]["source_line"], 3
        )

    def test_interview_context_preserved(self):
        result = extract(self.source)
        self.assertEqual(
            result["findings"]["HOMS"][0]["interview_number_hint"],
            "14",
        )

    def test_authority_boundary_detected(self):
        result = extract(self.source)
        self.assertIn(
            "BOUNDARY",
            result["findings"]["HOMS"][0]["evidence_term_matches"],
        )

    def test_no_execution_promotion(self):
        result = extract(self.source)
        self.assertFalse(result["capability_execution_verified"])
        self.assertFalse(result["composition_verified"])

    def test_bounded_extraction(self):
        result = extract(self.source, limit_per_organ=1)
        self.assertEqual(len(result["findings"]["SOPHIA"]), 1)
        self.assertGreaterEqual(result["match_counts"]["SOPHIA"], 1)

    def test_no_external_release(self):
        result = extract(self.source)
        self.assertEqual(result["external_release"], "REFUSE")
        self.assertFalse(result["external_effects"])

    def test_source_hash_deterministic(self):
        first = extract(self.source)
        second = extract(self.source)
        self.assertEqual(first["source_sha256"], second["source_sha256"])

    def test_invalid_limit_refused(self):
        with self.assertRaisesRegex(ValueError, "INVALID_LIMIT"):
            extract(self.source, limit_per_organ=0)


if __name__ == "__main__":
    unittest.main()
