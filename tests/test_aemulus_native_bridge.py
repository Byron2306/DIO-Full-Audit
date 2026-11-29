import tempfile
import unittest
from pathlib import Path

from aemulus.native_bridge import (
    source_inventory,
    research_request,
    review_packets,
    canonical_digest,
)

class NativeBridgeTests(unittest.TestCase):

    def test_source_inventory_is_read_only(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "market_sensorium/ingest.py"
            source.parent.mkdir(parents=True)
            source.write_text("TEST SOURCE", encoding="utf-8")

            before = source.read_bytes()
            result = source_inventory(root)

            self.assertEqual(source.read_bytes(), before)
            self.assertFalse(result["runtime_verified"])
            self.assertFalse(result["external_effects"])

    def test_missing_sources_not_invented(self):
        with tempfile.TemporaryDirectory() as directory:
            result = source_inventory(directory)
            records = [
                item
                for group in result["organ_sources"].values()
                for item in group
            ]
            self.assertTrue(all(
                item["state"] == "SOURCE_MISSING"
                for item in records
            ))

    def test_research_requires_counterhypothesis(self):
        with self.assertRaisesRegex(ValueError, "INCOMPLETE"):
            research_request(
                "AEM-001", "Rival", "Capability",
                "Does it work?", "", "sha256:example"
            )

    def test_research_not_dispatched(self):
        request = research_request(
            "AEM-001", "Rival", "Capability",
            "Is there independent proof?",
            "The claim may describe only a software policy.",
            "sha256:example"
        )
        self.assertEqual(
            request["state"], "PREPARED_NOT_DISPATCHED"
        )
        self.assertFalse(request["external_effects"])

    def test_review_packets_are_non_authorizing(self):
        packets = review_packets("AEM-001", "sha256:example")
        self.assertEqual(len(packets), 4)

        for packet in packets.values():
            self.assertFalse(packet["authority_created"])
            self.assertFalse(packet["external_effects"])

    def test_digest_is_deterministic(self):
        self.assertEqual(
            canonical_digest({"a": 1, "b": 2}),
            canonical_digest({"b": 2, "a": 1}),
        )

if __name__ == "__main__":
    unittest.main()
