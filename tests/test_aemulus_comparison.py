import unittest

from aemulus.comparison import compare_rival_claim


class ComparisonTests(unittest.TestCase):
    def snapshot(self):
        return {
            "schema": "dio.aemulus.atlas_snapshot.v1",
            "source": "ATLAS_CANONICAL_SIGNATURE_CSV",
            "source_sha256": "sha256:fixture",
            "signatures": [{
                "signature_id": "SIG-1",
                "capability_id": "funding_proposal_pack",
                "unit_id": "funding_proposal_studio",
                "execution_truth_class":
                    "M1_METAMORPHIC_COMPOSITE_VERIFIED",
            }],
        }

    def compare(self, capability="funding_proposal_pack"):
        return compare_rival_claim(
            self.snapshot(),
            finding_id="AEM-001",
            rival="Example Competitor",
            capability_id=capability,
            rival_claim="Automated proposal production",
            research_question="What evidence supports the claim?",
            counterhypothesis="Only a demonstration exists.",
        )

    def test_matching_signature_does_not_prove_advantage(self):
        result = self.compare()
        self.assertEqual(result["atlas_match_count"], 1)
        self.assertEqual(result["comparative_verdict"], "UNDETERMINED")
        self.assertFalse(result["equivalence_verified"])
        self.assertFalse(result["competitive_advantage_verified"])

    def test_missing_signature_not_global_absence(self):
        result = self.compare("unknown_capability")
        self.assertEqual(
            result["internal_registry_state"],
            "NOT_FOUND_IN_THIS_PROJECTION",
        )

    def test_hivenance_request_prepared_not_dispatched(self):
        result = self.compare()
        request = result["research_request"]
        self.assertEqual(request["destination"], "hivenance")
        self.assertEqual(
            request["state"], "PREPARED_NOT_DISPATCHED"
        )
        self.assertFalse(request["external_effects"])

    def test_invalid_snapshot_refused(self):
        with self.assertRaisesRegex(ValueError, "INVALID_ATLAS"):
            compare_rival_claim(
                {}, finding_id="AEM-001", rival="Rival",
                capability_id="cap", rival_claim="claim",
                research_question="question",
                counterhypothesis="alternative",
            )
