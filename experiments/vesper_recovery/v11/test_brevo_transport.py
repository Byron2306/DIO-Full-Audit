import os
import unittest
from unittest.mock import patch

from experiments.vesper_recovery.v11.brevo_transport import (
    compose, submit, BrevoTransportError
)


class FakeSMTP:
    sent = []

    def __init__(self, host, port, timeout):
        assert host == "smtp-relay.brevo.com"
        assert port == 587
        self.tls = False
        self.auth = False

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def ehlo(self):
        pass

    def starttls(self, context):
        assert context is not None
        self.tls = True

    def login(self, username, password):
        assert self.tls
        assert username == "synthetic-login"
        assert password == "synthetic-key"
        self.auth = True

    def send_message(self, message):
        assert self.auth
        self.sent.append(message)
        return {}


class Tests(unittest.TestCase):
    def setUp(self):
        FakeSMTP.sent.clear()

    def test_submission_to_fake_provider(self):
        with patch.dict(os.environ, {
            "DIO_SMTP_USERNAME": "synthetic-login",
            "DIO_SMTP_PASSWORD": "synthetic-key",
        }):
            result = submit(
                "test@example.com",
                "Synthetic DIO test",
                "No customer data.",
                smtp_factory=FakeSMTP,
            )
        self.assertEqual(result["submission_state"], "accepted")
        self.assertEqual(result["delivery_state"], "unconfirmed")
        self.assertEqual(len(FakeSMTP.sent), 1)

    def test_header_injection_refused(self):
        with self.assertRaises(BrevoTransportError):
            compose("test@example.com", "Hi\nBcc: attacker@example.com", "Body")

    def test_invalid_recipient_refused(self):
        with self.assertRaises(BrevoTransportError):
            compose("not-an-address", "Subject", "Body")

    def test_credentials_required(self):
        with patch.dict(os.environ, {
            "DIO_SMTP_USERNAME": "",
            "DIO_SMTP_PASSWORD": "",
        }):
            with self.assertRaises(BrevoTransportError):
                submit("test@example.com", "Subject", "Body",
                       smtp_factory=FakeSMTP)
        self.assertEqual(FakeSMTP.sent, [])


if __name__ == "__main__":
    unittest.main()
