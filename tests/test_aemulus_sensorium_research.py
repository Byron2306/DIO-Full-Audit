import unittest

from aemulus.sensorium_research import adapt_sensorium_receipt


class SensoriumResearchTests(unittest.TestCase):
    def receipt(self):
        digest = "a" * 64
        return {
            "schema": "dio.market_sensorium.customer_scope.v1",
            "packet_fingerprint": "fixture-001",
            "queries": ["Example competitor capability"],
            "mode": "read_only",
            "authority_created": False,
            "external_effects": False,
            "sources": [{"sha256": digest}],
            "observations": [{
                "title": "Example indexed headline",
                "url": "https://example.org/article",
                "observed_at": "2026-11-08T09:00:00Z",
                "query": "Example competitor capability",
                "source_sha256": digest,
                "claim_status": "unverified_index_observation",
            }],
            "errors": [],
        }

    def adapt(self, receipt=None):
        return adapt_sensorium_receipt(
            finding_id="AEM-001",
            receipt=self.receipt() if receipt is None else receipt,
            expected_queries=["Example competitor capability"],
        )

    def test_native_receipt_accepted(self):
        result = self.adapt()
        self.assertEqual(result["origin"], "market_sensorium")
        self.assertEqual(result["source_count"], 1)

    def test_index_not_promoted_to_proof(self):
        result = self.adapt()
        self.assertFalse(result["observations"][0]["capability_verified"])
        self.assertEqual(result["comparative_verdict"], "UNDETERMINED")

    def test_unbound_source_refused(self):
        receipt = self.receipt()
        receipt["observations"][0]["source_sha256"] = "b" * 64
        with self.assertRaisesRegex(ValueError, "UNBOUND"):
            self.adapt(receipt)

    def test_query_mismatch_refused(self):
        receipt = self.receipt()
        receipt["queries"] = ["Different query"]
        with self.assertRaisesRegex(ValueError, "QUERY_BINDING"):
            self.adapt(receipt)

    def test_authority_violation_refused(self):
        receipt = self.receipt()
        receipt["authority_created"] = True
        with self.assertRaisesRegex(ValueError, "AUTHORITY"):
            self.adapt(receipt)

    def test_receipt_digest_deterministic(self):
        self.assertEqual(
            self.adapt()["origin_receipt_digest"],
            self.adapt()["origin_receipt_digest"],
        )
