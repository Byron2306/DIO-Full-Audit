from __future__ import annotations

import hashlib
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from products import pictora_pose_library as library


class PoseLibraryTests(unittest.TestCase):
    def test_catalog_verifies_all_registered_assets(self):
        result = library.catalog()
        self.assertEqual(result["schema"], "dio.pictora.pose_catalogue.v1")
        self.assertEqual(result["pose_count"], 3)
        self.assertEqual(result["integrity"], "ALL_REGISTERED_ASSETS_VERIFIED")
        self.assertTrue(all(row["thumbnail_url"].startswith(
            "/api/studio/pose-library/source/") for row in result["poses"]))

    def test_each_pose_resolves_exact_original_and_skeleton(self):
        expected = {
            "pose_hands_hips_body_v1": (
                "55838b63f1bbba182ceb09f7e837696417d79775c691b0ffb28b0a64c79f111d",
                "da13b8a4235b29724b23d0f5c18e39444edfa6c148b1dc57face62977caa803c",
            ),
            "pose_hands_hips_hands_v1": (
                "55838b63f1bbba182ceb09f7e837696417d79775c691b0ffb28b0a64c79f111d",
                "b2c6d8760e77b0ee5828001ec49a7c8bf00fe4880ce66efc5b6c079ac5546bf5",
            ),
            "pose_over_shoulder_hands_v1": (
                "36cb19bba0c2bded890a7fe9eca028c4b9a08a16ec5950adb886070a3d4ee9ba",
                "fbbe9dfee5ebeeb3b1579e1bf8dad198371d9d0fc5d22c6c0f0fe9a46641c900",
            ),
        }
        for pose_id, hashes in expected.items():
            with self.subTest(pose_id=pose_id):
                row = library.verified_pose(pose_id)
                self.assertEqual(hashlib.sha256(row["source_bytes"]).hexdigest(), hashes[0])
                self.assertEqual(hashlib.sha256(row["skeleton_bytes"]).hexdigest(), hashes[1])

    def test_unknown_pose_is_refused(self):
        with self.assertRaises(library.PoseLibraryRefusal):
            library.verified_pose("../not-a-pose")

    def test_path_traversal_in_catalogue_is_refused(self):
        original = json.loads(library.CATALOG.read_text(encoding="utf-8"))
        original["poses"][0]["original_path"] = "../outside.jpg"
        with tempfile.TemporaryDirectory() as temp:
            fake = Path(temp) / "catalog.json"
            fake.write_text(json.dumps(original), encoding="utf-8")
            with patch.object(library, "CATALOG", fake):
                with self.assertRaises(library.PoseLibraryRefusal):
                    library.catalog()

    def test_source_endpoint_payload_is_hash_bound(self):
        payload, mime, digest = library.source_image("pose_over_shoulder_hands_v1")
        self.assertEqual(mime, "image/jpeg")
        self.assertEqual(hashlib.sha256(payload).hexdigest(), digest)


if __name__ == "__main__":
    unittest.main(verbosity=2)
