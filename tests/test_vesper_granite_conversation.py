import unittest
from unittest.mock import patch

from presence_core.vesper_granite_conversation import present


class GraniteConversationTests(unittest.TestCase):

    def run_reply(self, message, **kwargs):
        return present(
            customer_text=message,
            canonical_reply="Original governed response.",
            case_id="CASE-TEST",
            **kwargs,
        )

    def test_turnaround_has_no_fabricated_sla(self):
        result = self.run_reply(
            "How long until the operator reviews my quote?"
        )
        self.assertIn(
            "don't have a verified turnaround time",
            result["text"],
        )

    def test_granite_selects_style_not_facts(self):
        with patch(
            "presence_core.vesper_granite_conversation."
            "classify_with_granite",
            return_value={
                "intent": "operator_turnaround",
                "style": "warm",
            },
        ):
            result = self.run_reply(
                "How long before the operator reviews my quote?",
                use_granite=True,
            )
        self.assertEqual(result["engine"], "granite_advisory")
        self.assertIn("I understand", result["text"])
        self.assertNotIn("CASE-TEST", result["text"])

    def test_model_failure_falls_back(self):
        with patch(
            "presence_core.vesper_granite_conversation."
            "classify_with_granite",
            side_effect=TimeoutError(),
        ):
            result = self.run_reply(
                "When will the operator approve my quote?",
                use_granite=True,
            )
        self.assertEqual(
            result["engine"], "deterministic_fallback"
        )

    def test_commercial_action_preserved(self):
        result = self.run_reply(
            "Please approve my quote right now.",
            use_granite=True,
        )
        self.assertEqual(
            result["text"], "Original governed response."
        )

    def test_ordinary_canonical_answer_preserved(self):
        result = self.run_reply(
            "I'm teaching history this term.",
            use_granite=True,
        )
        self.assertEqual(
            result["text"], "Original governed response."
        )


if __name__ == "__main__":
    unittest.main()
