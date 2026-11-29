import copy
import unittest

from experiments.vesper_recovery.v13.mail_contract import (
    reviewed_snapshot, verify_review, MailContractRefused
)


def sample():
    return {
        "schema": "dio.mail_intent.v1",
        "mail_intent_id": "MAIL-SYNTHETIC123",
        "direction": "outbound",
        "purpose": "quotation",
        "case_id": "CASE-SYNTHETIC",
        "quote_id": "QUOTE-SYNTHETIC",
        "recipient": "customer@example.com",
        "subject": "Synthetic quotation",
        "body": "Synthetic quotation only.",
        "body_html": None,
        "body_path": None,
        "attachments": [],
        "risk": "routine",
        "send_state": "draft",
        "approval": {"state": "pending"},
    }


class Tests(unittest.TestCase):
    def test_review_before_approval(self):
        snap = reviewed_snapshot(sample())
        self.assertFalse(snap["external_send_authorized"])

    def test_approved_unchanged_content(self):
        item = sample()
        snap = reviewed_snapshot(item)
        item["send_state"] = "approved"
        item["approval"] = {"state": "approved"}
        self.assertTrue(verify_review(snap, item))

    def test_recipient_mutation_refused(self):
        item = sample()
        snap = reviewed_snapshot(item)
        item["recipient"] = "other@example.com"
        with self.assertRaises(MailContractRefused):
            verify_review(snap, item)

    def test_quote_mutation_refused(self):
        item = sample()
        snap = reviewed_snapshot(item)
        item["quote_id"] = "QUOTE-OTHER"
        with self.assertRaises(MailContractRefused):
            verify_review(snap, item)

    def test_body_mutation_refused(self):
        item = sample()
        snap = reviewed_snapshot(item)
        item["body"] = "Different terms."
        with self.assertRaises(MailContractRefused):
            verify_review(snap, item)

    def test_attachments_refused(self):
        item = sample()
        item["attachments"] = ["/tmp/invoice.pdf"]
        with self.assertRaises(MailContractRefused):
            reviewed_snapshot(item)

    def test_html_refused(self):
        item = sample()
        item["body_html"] = "<p>Unreviewed HTML</p>"
        with self.assertRaises(MailContractRefused):
            reviewed_snapshot(item)

    def test_approval_before_review_refused(self):
        item = sample()
        item["send_state"] = "approved"
        with self.assertRaises(MailContractRefused):
            reviewed_snapshot(item)

    def test_header_injection_refused(self):
        item = sample()
        item["subject"] = "Hello\nBcc: attacker@example.com"
        with self.assertRaises(MailContractRefused):
            reviewed_snapshot(item)


if __name__ == "__main__":
    unittest.main()
