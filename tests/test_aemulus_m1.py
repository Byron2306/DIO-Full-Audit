import unittest
from aemulus.contracts import CapabilityFinding, Evidence
from aemulus.engine import evaluate, handoff

class AemulusM1Tests(unittest.TestCase):
    def finding(self, **changes):
        data = dict(
            finding_id="AEM-001",
            subject="DIO",
            capability="Governed composition",
            claim="Candidate multi-organ capability",
            implementation_state="PLANNED",
            required_organs=("atlas", "metamorphosis"),
        )
        data.update(changes)
        return CapabilityFinding(**data)

    def test_unverified_is_not_proven(self):
        result = evaluate(self.finding())
        self.assertEqual(result["verdict"], "UNVERIFIED")

    def test_proposed_composition_not_promoted(self):
        evidence = (Evidence(
            "source-1", "source", "local:source-1",
            "2026-11-08", True, True
        ),)
        result = evaluate(self.finding(evidence=evidence))
        self.assertEqual(result["verdict"], "COMPOSITION_PROPOSED")
        self.assertFalse(result["composition_verified"])

    def test_false_composition_promotion_refused(self):
        with self.assertRaisesRegex(ValueError, "UNPROVEN"):
            evaluate(self.finding(
                implementation_state="COMPOSED_VERIFIED"
            ))

    def test_authority_grant_refused(self):
        with self.assertRaisesRegex(ValueError, "AUTHORITY"):
            evaluate(self.finding(authority_granted=True))

    def test_counterevidence_preserved(self):
        evidence = (
            Evidence("a", "source", "local:a", "2026-11-08", True, True),
            Evidence("b", "source", "local:b", "2026-11-08", False, True),
        )
        result = evaluate(self.finding(evidence=evidence))
        self.assertEqual(result["verdict"], "CONTESTED")

    def test_handoff_has_no_execution_authority(self):
        for destination in (
            "hivenance", "sensorium", "market_command",
            "legalis", "atlas", "evidex", "metamorphosis"
        ):
            packet = handoff(
                self.finding(), destination, "Investigate capability"
            )
            self.assertFalse(packet.external_effects)
            self.assertEqual(packet.authorization, "NONE")
            self.assertEqual(packet.payload["status"], "PROPOSAL_ONLY")

    def test_unknown_destination_refused(self):
        with self.assertRaisesRegex(ValueError, "DESTINATION"):
            handoff(self.finding(), "unknown", "Investigate")

    def test_duplicate_evidence_refused(self):
        e = Evidence("same", "source", "local:x", "2026-11-08", True)
        with self.assertRaisesRegex(ValueError, "DUPLICATE"):
            evaluate(self.finding(evidence=(e, e)))

if __name__ == "__main__":
    unittest.main()
