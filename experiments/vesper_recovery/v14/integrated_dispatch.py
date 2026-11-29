"""Synthetic integration of real DIO mail intents with Brevo governance.

No production routes, live SMTP or customer records.
"""
import json
from pathlib import Path

from scripts.manage_mail_intent import (
    create_intent_from_payload,
    approve_intent,
)
from experiments.vesper_recovery.v12.dispatch_governor import (
    DispatchGovernor,
)
from experiments.vesper_recovery.v13.mail_contract import (
    reviewed_snapshot,
    verify_review,
    MailContractRefused,
)


class IntegratedDispatch:
    def __init__(self, root):
        self.root = Path(root)
        self.intents = self.root / "mail_intents"
        self.reviews = self.root / "reviews"
        self.events = self.root / "events.jsonl"
        self.intents.mkdir(parents=True, exist_ok=True)
        self.reviews.mkdir(parents=True, exist_ok=True)
        self.governor = DispatchGovernor(
            self.root / "dispatch.sqlite3"
        )

    def _load(self, mail_id):
        path = self.intents / f"{mail_id}.json"
        return json.loads(path.read_text(encoding="utf-8"))

    def prepare(self, payload):
        intent = create_intent_from_payload(
            payload, self.intents, self.events
        )
        review = reviewed_snapshot(intent)
        self.governor.prepare_review(intent)

        path = self.reviews / (
            intent["mail_intent_id"] + ".json"
        )
        with path.open("x", encoding="utf-8") as handle:
            json.dump(review, handle, sort_keys=True)

        return intent["mail_intent_id"]

    def approve(self, mail_id):
        _, token = approve_intent(
            mail_id, self.intents, self.events, 5
        )
        return token

    def dispatch(self, mail_id, token, send):
        intent = self._load(mail_id)
        if (
            intent.get("send_state") != "approved"
            or (intent.get("approval") or {}).get("state")
            != "approved"
        ):
            raise MailContractRefused(
                "real DIO mail approval required"
            )

        review_path = self.reviews / f"{mail_id}.json"
        review = json.loads(
            review_path.read_text(encoding="utf-8")
        )
        verify_review(review, intent)

        return self.governor.dispatch(
            intent, token, send
        )
