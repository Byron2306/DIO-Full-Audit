import copy
import hashlib
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

from experiments.vesper_recovery.v12.dispatch_governor import (
    DispatchGovernor, DispatchRefused,
)


TOKEN = "synthetic-approval-token"


def intent():
    return {
        "mail_intent_id": "MAIL-SYNTHETIC001",
        "recipient": "test@example.com",
        "subject": "Synthetic DIO quote",
        "body": "Synthetic content only.",
        "attachments": [],
        "purpose": "quotation",
        "case_id": "CASE-SYNTHETIC",
        "quote_id": "QUOTE-SYNTHETIC",
        "send_state": "approved",
        "approval": {
            "state": "approved",
            "token_sha256": hashlib.sha256(
                TOKEN.encode()
            ).hexdigest(),
            "expires_at": (
                datetime.now(timezone.utc)
                + timedelta(minutes=5)
            ).isoformat(),
        },
    }


def fake_send(recipient, subject, body):
    return {
        "provider": "fake_brevo",
        "submission_state": "accepted",
    }


class Tests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.gov = DispatchGovernor(
            Path(self.tmp.name) / "dispatch.sqlite3"
        )

    def tearDown(self):
        self.tmp.cleanup()

    def test_accepted_submission(self):
        item = intent()
        self.gov.prepare_review(item)
        receipt = self.gov.dispatch(item, TOKEN, fake_send)
        self.assertEqual(receipt["submission_state"], "accepted")
        self.assertEqual(
            self.gov.state(item["mail_intent_id"]),
            "smtp_accepted",
        )

    def test_content_mutation_refused(self):
        item = intent()
        self.gov.prepare_review(item)
        changed = copy.deepcopy(item)
        changed["recipient"] = "other@example.com"
        with self.assertRaises(DispatchRefused):
            self.gov.dispatch(changed, TOKEN, fake_send)

    def test_wrong_token_refused(self):
        item = intent()
        self.gov.prepare_review(item)
        with self.assertRaises(DispatchRefused):
            self.gov.dispatch(item, "wrong", fake_send)

    def test_expired_approval_refused(self):
        item = intent()
        item["approval"]["expires_at"] = (
            datetime.now(timezone.utc)
            - timedelta(seconds=1)
        ).isoformat()
        self.gov.prepare_review(item)
        with self.assertRaises(DispatchRefused):
            self.gov.dispatch(item, TOKEN, fake_send)

    def test_second_dispatch_refused(self):
        item = intent()
        self.gov.prepare_review(item)
        self.gov.dispatch(item, TOKEN, fake_send)
        with self.assertRaises(DispatchRefused):
            self.gov.dispatch(item, TOKEN, fake_send)

    def test_provider_timeout_never_retries(self):
        item = intent()
        self.gov.prepare_review(item)
        calls = []

        def timeout(*args):
            calls.append(1)
            raise TimeoutError("synthetic timeout")

        with self.assertRaises(TimeoutError):
            self.gov.dispatch(item, TOKEN, timeout)
        self.assertEqual(
            self.gov.state(item["mail_intent_id"]),
            "submission_uncertain",
        )
        with self.assertRaises(DispatchRefused):
            self.gov.dispatch(item, TOKEN, fake_send)
        self.assertEqual(len(calls), 1)

    def test_no_review_refused(self):
        with self.assertRaises(DispatchRefused):
            self.gov.dispatch(intent(), TOKEN, fake_send)


if __name__ == "__main__":
    unittest.main()
