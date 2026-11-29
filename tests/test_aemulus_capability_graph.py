import csv
import tempfile
import unittest
from pathlib import Path

from aemulus.atlas_federation import TABLES
from aemulus.capability_graph import explore_incarnation


class CapabilityGraphTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)

        rows = {
            "incarnations": [{
                "incarnation": "HOMS Exam",
                "primary_family": "HOMS",
                "execution_truth_class": "PORTFOLIO_INTERNAL_PROOF",
                "metamorphic_registry_binding": "NOT_M1_BOUND",
                "atlas_domain_ids": "D902",
                "canonical_work_pattern_ids": "WP06",
                "candidate_work_pattern_ids": "",
            }],
            "domains": [{
                "domain_id": "D902",
                "domain_name": "Assessment",
                "professional_authority_required": "true",
            }],
            "patterns": [{
                "work_pattern_id": "WP06",
                "work_pattern_name": "Assessment work",
                "primitive_ids": "P003",
                "canonical_status": "CANONICAL",
            }],
            "primitives": [{
                "primitive_id": "P003",
                "primitive_name": "Evaluate evidence",
                "authority_sensitive": "true",
            }],
        }

        for name, (filename, key) in TABLES.items():
            items = rows.get(name, [])
            fields = list(dict.fromkeys(
                [key] + [field for row in items for field in row]
            ))
            with (self.root / filename).open(
                "w", encoding="utf-8", newline=""
            ) as handle:
                writer = csv.DictWriter(handle, fieldnames=fields)
                writer.writeheader()
                writer.writerows(items)

    def test_resolves_graph(self):
        graph = explore_incarnation(self.root, "HOMS Exam")
        self.assertEqual(graph["domains"][0]["domain_id"], "D902")
        self.assertEqual(graph["work_patterns"][0]["work_pattern_id"], "WP06")
        self.assertEqual(graph["primitives"][0]["primitive_id"], "P003")

    def test_portfolio_proof_not_promoted(self):
        graph = explore_incarnation(self.root, "HOMS Exam")
        self.assertEqual(
            graph["execution_truth_class"], "PORTFOLIO_INTERNAL_PROOF"
        )
        self.assertFalse(graph["runtime_execution_verified"])
        self.assertFalse(graph["composition_execution_verified"])

    def test_missing_incarnation_refused(self):
        with self.assertRaisesRegex(ValueError, "NOT_UNIQUELY_FOUND"):
            explore_incarnation(self.root, "Imaginary Product")

    def test_no_external_authority(self):
        graph = explore_incarnation(self.root, "HOMS Exam")
        self.assertEqual(graph["external_release"], "REFUSE")
        self.assertFalse(graph["external_effects"])
