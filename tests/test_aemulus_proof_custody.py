import hashlib
import json
import tempfile
import unittest
from pathlib import Path

from aemulus.proof_custody import verify_proof


class ProofCustodyTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.payload = {
            "finding_id": "AEM-TEST",
            "capability_scope": "governed_runtime",
            "evidence_kind": "EXECUTION_RECEIPT",
        }
        self.path = self.root / "receipt.json"
        self.write()

    def write(self):
        raw = json.dumps(self.payload, sort_keys=True).encode()
        self.path.write_bytes(raw)
        self.digest = hashlib.sha256(raw).hexdigest()

    def verify(self, **overrides):
        args = {
            "custody_root": self.root,
            "relative_path": "receipt.json",
            "expected_sha256": self.digest,
            "finding_id": "AEM-TEST",
            "capability_scope": "governed_runtime",
        }
        args.update(overrides)
        return verify_proof(**args)

    def test_matching_bytes_accepted(self):
        result = self.verify()
        self.assertTrue(result["bytes_verified"])
        self.assertFalse(result["producer_authenticated"])

    def test_tampering_refused(self):
        self.path.write_bytes(b"tampered")
        with self.assertRaisesRegex(ValueError, "HASH_MISMATCH"):
            self.verify()

    def test_scope_mismatch_refused(self):
        with self.assertRaisesRegex(ValueError, "SCOPE_BINDING"):
            self.verify(capability_scope="academic_assessment")

    def test_path_escape_refused(self):
        with self.assertRaisesRegex(ValueError, "INVALID_RELATIVE_PATH"):
            self.verify(relative_path="/etc/passwd")

    def test_index_not_execution_proof(self):
        self.payload["evidence_kind"] = "PUBLIC_INDEX"
        self.write()
        result = self.verify()
        self.assertEqual(result["evidence_kind"], "PUBLIC_INDEX")
        self.assertFalse(result["execution_independently_verified"])

    def test_execution_receipt_not_automatically_verified(self):
        result = self.verify()
        self.assertEqual(result["evidence_kind"], "EXECUTION_RECEIPT")
        self.assertFalse(result["execution_independently_verified"])
        self.assertEqual(result["comparative_verdict"], "UNDETERMINED")

    def test_no_external_release(self):
        result = self.verify()
        self.assertEqual(result["external_release"], "REFUSE")
        self.assertFalse(result["external_effects"])
