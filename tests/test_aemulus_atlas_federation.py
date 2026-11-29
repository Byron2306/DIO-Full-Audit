import csv
import tempfile
import unittest
from pathlib import Path

from aemulus.atlas_federation import TABLES, build_federation


class AtlasFederationTests(unittest.TestCase):

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)

        self.rows = {
            "signatures": [{
                "signature_id": "SIG1",
                "capability_id": "test_capability",
                "unit_id": "test_unit",
                "execution_truth_class": "M1_EXECUTION_CORROBORATED",
                "registry_binding": "RUNTIME_UNIT_DIGEST_REQUIRED",
                "authority_ceiling": "controlled_artifact_only",
                "primitive_ids": "P001",
                "work_pattern_ids": "WP01",
            }],
            "domains": [{
                "domain_id": "D001",
                "parent_domain_id": "",
            }],
            "primitives": [{
                "primitive_id": "P001",
            }],
            "patterns": [{
                "work_pattern_id": "WP01",
            }],
            "morphologies": [{
                "template_id": "MORPH1",
                "required_primitive_ids": "P001",
                "required_work_pattern_ids": "WP01",
            }],
            "pivot_tasks": [{
                "task_id": "T001",
                "domain_id": "D001",
                "required_primitive_ids": "P001",
                "required_work_pattern_ids": "WP01",
            }],
            "sources": [{
                "source_id": "SRC1",
            }],
            "incarnations": [{
                "incarnation": "HOMS Test",
                "primary_family": "HOMS",
                "execution_truth_class": "PORTFOLIO_INTERNAL_PROOF",
                "metamorphic_registry_binding": "NOT_M1_BOUND",
                "atlas_domain_ids": "D001",
                "canonical_work_pattern_ids": "WP01",
                "candidate_work_pattern_ids": "",
            }],
            "profiles": [{
                "profile_name": "Education",
                "atlas_domain_ids": "D001",
            }],
        }

        self.write_tables()

    def write_tables(self):
        for name, (filename, key) in TABLES.items():
            rows = self.rows[name]
            fields = list(dict.fromkeys(
                [key] + [
                    column
                    for row in rows
                    for column in row
                ]
            ))

            with (self.root / filename).open(
                "w", encoding="utf-8", newline=""
            ) as handle:
                writer = csv.DictWriter(
                    handle, fieldnames=fields
                )
                writer.writeheader()
                writer.writerows(rows)

    def test_all_tables_loaded(self):
        result = build_federation(self.root)
        self.assertEqual(len(result["counts"]), 9)
        self.assertEqual(result["counts"]["signatures"], 1)

    def test_no_runtime_proof_inferred(self):
        result = build_federation(self.root)

        self.assertEqual(
            result["runtime_execution_validation"],
            "NOT_PERFORMED",
        )
        self.assertEqual(
            result["candidate_promotion"],
            "REFUSE",
        )
        self.assertFalse(
            result["signatures"][0]["runtime_verified_by_aemulus"]
        )
        self.assertFalse(
            result["incarnations"][0]["runtime_verified_by_aemulus"]
        )

    def test_duplicate_identifier_refused(self):
        self.rows["domains"].append({
            "domain_id": "D001",
            "parent_domain_id": "",
        })
        self.write_tables()

        with self.assertRaisesRegex(
            ValueError, "DUPLICATE_IDENTIFIER"
        ):
            build_federation(self.root)

    def test_missing_reference_reported(self):
        self.rows["signatures"][0]["primitive_ids"] = "P_MISSING"
        self.write_tables()

        result = build_federation(self.root)

        self.assertEqual(
            len(result["unresolved_references"]), 1
        )
        self.assertEqual(
            result["unresolved_references"][0]["missing"],
            "P_MISSING",
        )

    def test_digest_deterministic(self):
        first = build_federation(self.root)
        second = build_federation(self.root)

        self.assertEqual(
            first["projection_sha256"],
            second["projection_sha256"],
        )

    def test_external_effects_refused(self):
        result = build_federation(self.root)

        self.assertFalse(result["external_effects"])
        self.assertEqual(
            result["external_release"], "REFUSE"
        )

    def test_portfolio_proof_not_runtime_proof(self):
        result = build_federation(self.root)

        incarnation = result["incarnations"][0]

        self.assertEqual(
            incarnation["execution_truth_class"],
            "PORTFOLIO_INTERNAL_PROOF",
        )
        self.assertFalse(
            incarnation["runtime_verified_by_aemulus"]
        )

    def test_valid_references_resolve(self):
        result = build_federation(self.root)

        self.assertEqual(
            result["unresolved_references"], []
        )


if __name__ == "__main__":
    unittest.main()
