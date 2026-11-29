import unittest

from aemulus.adjudication import (
    AdjudicationEvidence,
    Review,
    adjudicate,
)


class AdjudicationTests(unittest.TestCase):
    def evidence(self):
        return (
            AdjudicationEvidence(
                "D1", "DIO", "EXECUTION_VERIFIED",
                "dio-test-receipt", "governed_runtime",
                custody_verified=True,
                execution_verified=True,
            ),
            AdjudicationEvidence(
                "R1", "RIVAL", "EXECUTION_VERIFIED",
                "rival-test-receipt", "governed_runtime",
                custody_verified=True,
                execution_verified=True,
            ),
        )

    def review(self, verdict, approved=True):
        return Review(
            reviewer_id="reviewer-001",
            reviewed_evidence_ids=("D1", "R1"),
            comparable_scope="governed_runtime",
            proposed_verdict=verdict,
            approved=approved,
        )

    def run_case(self, evidence=None, review=None):
        return adjudicate(
            finding_id="AEM-TEST-001",
            evidence=self.evidence() if evidence is None else evidence,
            review=review,
        )

    def test_no_review_is_undetermined(self):
        self.assertEqual(self.run_case()["verdict"], "UNDETERMINED")

    def test_rival_can_win(self):
        result = self.run_case(
            review=self.review("RIVAL_ADVANTAGE_EVIDENCED")
        )
        self.assertEqual(result["verdict"], "RIVAL_ADVANTAGE_EVIDENCED")

    def test_dio_can_win(self):
        result = self.run_case(
            review=self.review("DIO_ADVANTAGE_EVIDENCED")
        )
        self.assertEqual(result["verdict"], "DIO_ADVANTAGE_EVIDENCED")

    def test_comparable_can_be_evidenced(self):
        result = self.run_case(
            review=self.review("COMPARABLE_EVIDENCED")
        )
        self.assertEqual(result["verdict"], "COMPARABLE_EVIDENCED")

    def test_unapproved_review_cannot_promote(self):
        result = self.run_case(
            review=self.review("RIVAL_ADVANTAGE_EVIDENCED", False)
        )
        self.assertEqual(result["verdict"], "UNDETERMINED")

    def test_claim_only_cannot_win(self):
        evidence = (
            self.evidence()[0],
            AdjudicationEvidence(
                "R1", "RIVAL", "CLAIM_ONLY",
                "marketing-page", "governed_runtime",
            ),
        )
        result = self.run_case(
            evidence=evidence,
            review=self.review("RIVAL_ADVANTAGE_EVIDENCED"),
        )
        self.assertEqual(result["verdict"], "UNDETERMINED")

    def test_contradiction_blocks_promotion(self):
        evidence = self.evidence() + (
            AdjudicationEvidence(
                "C1", "RIVAL", "SOURCE_DOCUMENTED",
                "counterevidence", "governed_runtime",
                contradiction=True,
            ),
        )
        review = Review(
            "reviewer-001",
            ("D1", "R1", "C1"),
            "governed_runtime",
            "DIO_ADVANTAGE_EVIDENCED",
            True,
        )
        result = self.run_case(evidence=evidence, review=review)
        self.assertEqual(result["review_state"], "CONTESTED")
        self.assertEqual(result["verdict"], "UNDETERMINED")

    def test_review_must_bind_all_evidence(self):
        with self.assertRaisesRegex(ValueError, "BINDING"):
            self.run_case(
                review=Review(
                    "reviewer-001",
                    ("D1",),
                    "governed_runtime",
                    "COMPARABLE_EVIDENCED",
                    True,
                )
            )

    def test_no_external_authority(self):
        result = self.run_case(
            review=self.review("RIVAL_ADVANTAGE_EVIDENCED")
        )
        self.assertEqual(result["external_release"], "REFUSE")
        self.assertFalse(result["external_effects"])

    def test_duplicate_evidence_refused(self):
        evidence = self.evidence() + (self.evidence()[0],)
        with self.assertRaisesRegex(ValueError, "DUPLICATE"):
            self.run_case(evidence=evidence)

    def test_execution_grade_not_self_consistent(self):
        evidence = (
            AdjudicationEvidence(
                "D1", "DIO", "CLAIM_ONLY",
                "source", "governed_runtime",
                execution_verified=True,
            ),
        )
        with self.assertRaisesRegex(ValueError, "INCONSISTENT"):
            self.run_case(evidence=evidence)
