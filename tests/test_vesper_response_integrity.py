import unittest

from presence_core.vesper_response_integrity import (
    asks_operator_turnaround,
    evaluate_reply,
)


CASE = "CASE-E0B257956E5450D8DB0D"
QREQ = "QREQ-EAB244C05E4F66A4AF21"


class VesperResponseIntegrityTests(unittest.TestCase):
    def check(self, customer, reply, verified=False):
        return evaluate_reply(
            customer_message=customer,
            candidate_reply=reply,
            case_id=CASE,
            quote_request_id=QREQ,
            verified_custody=verified,
        )

    def test_unsupported_quarantine_claim_refused(self):
        result = self.check(
            "How long will the operator take?",
            f"I confirm the attachment is recorded "
            f"against case {CASE} in quarantine.",
        )
        self.assertFalse(result.allowed)
        self.assertEqual(
            result.reason,
            "UNVERIFIED_ATTACHMENT_CUSTODY_CLAIM",
        )
        self.assertNotIn("is recorded", result.customer_text)

    def test_verified_custody_may_be_stated(self):
        result = self.check(
            "What happened to the file?",
            "Your attachment is recorded in quarantine.",
            verified=True,
        )
        self.assertTrue(result.allowed)

    def test_operator_question_recognized(self):
        self.assertTrue(asks_operator_turnaround(
            "How long until the operator reviews my quotation?"
        ))

    def test_operator_answer_has_no_invented_sla(self):
        result = self.check(
            "How long before I get a quotation?",
            "Your scope has been recorded.",
        )
        self.assertTrue(result.allowed)
        self.assertIn(
            "don't have a verified turnaround time",
            result.customer_text,
        )
        self.assertIn(QREQ, result.customer_text)

    def test_normal_conversation_preserved(self):
        result = self.check(
            "I have 45 history scripts.",
            "That maps to HOMS Assess.",
        )
        self.assertTrue(result.allowed)
        self.assertEqual(
            result.customer_text,
            "That maps to HOMS Assess.",
        )


if __name__ == "__main__":
    unittest.main()
