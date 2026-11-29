import unittest

from aemulus.research_intake import ingest_research


class ResearchIntakeTests(unittest.TestCase):
    def request(self):
        return {
            "finding_id": "AEM-001",
            "destination": "hivenance",
            "state": "PREPARED_NOT_DISPATCHED",
        }

    def receipt(self):
        return {
            "finding_id": "AEM-001",
            "origin": "hivenance",
            "receipt_ref": "fixture:research-001",
            "sources": [{
                "url": "https://example.org/evidence",
                "publisher": "Example Publisher",
                "observed_at": "2026-11-08T09:00:00Z",
                "claim": "A competitor advertises capability X",
                "stance": "SUPPORTS",
            }],
        }

    def ingest(self, receipt=None):
        return ingest_research(
            finding_id="AEM-001",
            research_request=self.request(),
            source_receipt=receipt if receipt is not None else self.receipt(),
        )

    def test_source_provenance_preserved(self):
        result = self.ingest()
        self.assertEqual(result["source_count"], 1)
        self.assertEqual(
            result["sources"][0]["origin_receipt"],
            "fixture:research-001",
        )

    def test_import_is_not_independent_verification(self):
        result = self.ingest()
        self.assertFalse(
            result["sources"][0]["independently_verified"]
        )
        self.assertEqual(
            result["comparative_verdict"], "UNDETERMINED"
        )

    def test_missing_url_refused(self):
        receipt = self.receipt()
        receipt["sources"][0]["url"] = ""
        with self.assertRaisesRegex(ValueError, "PROVENANCE"):
            self.ingest(receipt)

    def test_finding_mismatch_refused(self):
        receipt = self.receipt()
        receipt["finding_id"] = "OTHER"
        with self.assertRaisesRegex(ValueError, "MISMATCH"):
            self.ingest(receipt)

    def test_duplicate_claim_refused(self):
        receipt = self.receipt()
        receipt["sources"].append(dict(receipt["sources"][0]))
        with self.assertRaisesRegex(ValueError, "DUPLICATE"):
            self.ingest(receipt)

    def test_invalid_stance_refused(self):
        receipt = self.receipt()
        receipt["sources"][0]["stance"] = "PROVEN"
        with self.assertRaisesRegex(ValueError, "STANCE"):
            self.ingest(receipt)


if __name__ == "__main__":
    unittest.main()
