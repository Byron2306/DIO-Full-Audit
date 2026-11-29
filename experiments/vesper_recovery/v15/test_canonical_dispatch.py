import json
import tempfile
import unittest
from pathlib import Path

from experiments.vesper_recovery.v15.canonical_dispatch import (
    CanonicalMailDispatch,
)


def payload():
    return {
        "recipient": "synthetic@example.com",
        "subject": "Synthetic quotation",
        "body": "Synthetic content only.",
        "purpose": "quotation",
        "case_id": "CASE-SYNTHETIC",
        "quote_id": "QUOTE-SYNTHETIC",
        "attachments": [],
    }


class Tests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.app = CanonicalMailDispatch(Path(self.tmp.name))
        self.calls = []

    def tearDown(self):
        self.tmp.cleanup()

    def send(self, *args):
        self.calls.append(args)
        return {
            "provider": "fake_brevo",
            "submission_state": "accepted",
        }

    def test_full_canonical_transaction(self):
        mid = self.app.prepare(payload())
        token = self.app.approve(mid)
        result = self.app.dispatch(mid, token, self.send)
        state = self.app.load(mid)
        self.assertEqual(result["submission_state"], "accepted")
        self.assertEqual(state["send_state"], "sent")
        self.assertEqual(
            state["approval"]["state"], "consumed"
        )
        self.assertEqual(len(self.calls), 1)

    def test_duplicate_refused(self):
        mid = self.app.prepare(payload())
        token = self.app.approve(mid)
        self.app.dispatch(mid, token, self.send)
        with self.assertRaises(Exception):
            self.app.dispatch(mid, token, self.send)
        self.assertEqual(len(self.calls), 1)

    def test_timeout_stays_uncertain(self):
        mid = self.app.prepare(payload())
        token = self.app.approve(mid)

        def timeout(*args):
            self.calls.append(args)
            raise TimeoutError("synthetic provider timeout")

        with self.assertRaises(TimeoutError):
            self.app.dispatch(mid, token, timeout)

        state = self.app.load(mid)
        self.assertEqual(
            state["send_state"], "submission_uncertain"
        )
        self.assertFalse(
            state["brevo_submission"]["automatic_retry"]
        )
        with self.assertRaises(Exception):
            self.app.dispatch(mid, token, self.send)
        self.assertEqual(len(self.calls), 1)

    def test_content_tampering_refused(self):
        mid = self.app.prepare(payload())
        token = self.app.approve(mid)
        path = self.app.intents / (mid + ".json")
        state = json.loads(path.read_text())
        state["subject"] = "Tampered quotation"
        path.write_text(json.dumps(state))
        with self.assertRaises(Exception):
            self.app.dispatch(mid, token, self.send)
        self.assertEqual(self.calls, [])

    def test_missing_approval_refused(self):
        mid = self.app.prepare(payload())
        with self.assertRaises(Exception):
            self.app.dispatch(mid, "wrong", self.send)
        self.assertEqual(self.calls, [])


if __name__ == "__main__":
    unittest.main()
