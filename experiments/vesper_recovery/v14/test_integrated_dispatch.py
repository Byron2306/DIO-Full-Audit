import json
import tempfile
import unittest
from pathlib import Path

from experiments.vesper_recovery.v14.integrated_dispatch import (
    IntegratedDispatch,
)
from experiments.vesper_recovery.v12.dispatch_governor import (
    DispatchRefused,
)
from experiments.vesper_recovery.v13.mail_contract import (
    MailContractRefused,
)


def synthetic_payload():
    return {
        "recipient": "customer@example.com",
        "subject": "Synthetic DIO quotation",
        "body": "Synthetic quotation. No real customer data.",
        "purpose": "quotation",
        "case_id": "CASE-SYNTHETIC",
        "quote_id": "QUOTE-SYNTHETIC",
        "risk": "routine",
        "attachments": [],
    }


class Tests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.app = IntegratedDispatch(self.root)
        self.sent = []

    def tearDown(self):
        self.temp.cleanup()

    def fake_send(self, recipient, subject, body):
        self.sent.append((recipient, subject, body))
        return {
            "provider": "fake_brevo",
            "submission_state": "accepted",
        }

    def test_real_intent_approval_to_receipt(self):
        mail_id = self.app.prepare(synthetic_payload())
        token = self.app.approve(mail_id)
        receipt = self.app.dispatch(
            mail_id, token, self.fake_send
        )
        self.assertEqual(
            receipt["submission_state"], "accepted"
        )
        self.assertEqual(
            self.app.governor.state(mail_id),
            "smtp_accepted"
        )
        self.assertEqual(len(self.sent), 1)

    def test_no_approval_refuses(self):
        mail_id = self.app.prepare(synthetic_payload())
        with self.assertRaises(
            (MailContractRefused, DispatchRefused)
        ):
            self.app.dispatch(
                mail_id, "not-approved", self.fake_send
            )
        self.assertEqual(self.sent, [])

    def test_edited_recipient_refuses(self):
        mail_id = self.app.prepare(synthetic_payload())
        token = self.app.approve(mail_id)
        path = self.app.intents / f"{mail_id}.json"
        intent = json.loads(path.read_text())
        intent["recipient"] = "changed@example.com"
        path.write_text(json.dumps(intent))

        with self.assertRaises(
            (MailContractRefused, DispatchRefused)
        ):
            self.app.dispatch(
                mail_id, token, self.fake_send
            )
        self.assertEqual(self.sent, [])

    def test_duplicate_send_refuses(self):
        mail_id = self.app.prepare(synthetic_payload())
        token = self.app.approve(mail_id)
        self.app.dispatch(mail_id, token, self.fake_send)

        with self.assertRaises(DispatchRefused):
            self.app.dispatch(
                mail_id, token, self.fake_send
            )
        self.assertEqual(len(self.sent), 1)

    def test_provider_timeout_not_retried(self):
        mail_id = self.app.prepare(synthetic_payload())
        token = self.app.approve(mail_id)
        calls = []

        def timeout(*args):
            calls.append(1)
            raise TimeoutError("synthetic provider timeout")

        with self.assertRaises(TimeoutError):
            self.app.dispatch(mail_id, token, timeout)

        self.assertEqual(
            self.app.governor.state(mail_id),
            "submission_uncertain"
        )
        with self.assertRaises(DispatchRefused):
            self.app.dispatch(
                mail_id, token, self.fake_send
            )
        self.assertEqual(len(calls), 1)
        self.assertEqual(self.sent, [])


if __name__ == "__main__":
    unittest.main()
