import json
import tempfile
import unittest
from pathlib import Path

from scripts.build_operator_dashboard import collect_vesper_customer_intakes
from presence_core.journey_core import available_actions, create_journey_case
from presence_core.customer_cases import load_case, update_case
from presence_core.intake_scope_quote import (
    _canonical_hash,
    assess_scope,
    open_intake,
    prepare_quote,
    record_customer_quote_acceptance,
    record_intake_inputs,
)
from presence_core.business_quote_workbench import issue_operator_review_quote
from products.vesper_web_chat import append_operator_quote_message


class TestVesperOrderWorkbenchProjection(unittest.TestCase):
    def test_operator_quote_review_issues_bounded_quote_from_presence_root(self):
        with tempfile.TemporaryDirectory() as temporary:
            dio_root = Path(__file__).resolve().parents[1]
            presence_root = Path(temporary) / "presence"
            case = create_journey_case(presence_root, product_id="Document Studio Edit")
            open_intake(dio_root, presence_root, case["case_id"])
            case = update_case(presence_root, load_case(presence_root, case["case_id"]), patch={
                "attachments": [{"attachment_id": "ATT-TEST", "original_file_name": "sample.docx", "state": "quarantined", "sha256": "a" * 64, "safe_to_parse": False, "safe_to_execute": False}],
                "scope": {"customer_stated": {"observations": [{"quantities": [{"value": 12, "unit": "report", "qualifier": "customer_stated"}]}]}},
            })
            record_intake_inputs(dio_root, presence_root, case["case_id"], {
                "requested_outcome": "Format 12 English reports, maximum 180 pages, without factual edits.",
                "buyer_class": "C1",
                "scope_quantity": 180,
            })
            assess_scope(dio_root, presence_root, case["case_id"])
            request = prepare_quote(dio_root, presence_root, case["case_id"])
            self.assertEqual(request["decision"], "NEEDS_YOU")

            issued = issue_operator_review_quote(
                dio_root,
                presence_root,
                case["case_id"],
                approved_by="operator:test",
                approved_amount_zar=6000,
                evidence_note="controlled test pricing review",
                operator_terms={"scope_summary": "12 reports, maximum 180 pages", "included_services": ["DOCX formatting"], "exclusions": ["factual rewriting", "translation", "independent fact-checking"], "assumptions": ["Customer-stated scope"], "delivery_schedule": "Agreed in writing before production", "valid_until": "2099-12-31"},
                sample_review_completed=True,
                sample_review_note="Test-only sample review record; attachment remains quarantined.",
            )

            self.assertEqual(issued["quote"]["amount"], 6000)
            self.assertEqual(issued["quote"]["pricing_basis"]["total_reference_band_zar"], {"min": 1800, "max": 14400})
            self.assertEqual(issued["case"]["commercial"]["quote_result"]["decision"], "ALLOW_PRESENTATION")
            self.assertEqual(issued["case"]["attachments"][0]["state"], "quarantined")
            self.assertFalse(issued["case"]["attachments"][0]["safe_to_parse"])

    def test_accepting_exact_quote_records_final_order_without_invoice_or_work_authority(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary) / "presence"
            case = create_journey_case(root, product_id="Document Studio Edit")
            exact_quote = {"quote_id": "QUOTE-EXACT", "presentation_authority": True}
            exact_quote["quote_truth_sha256"] = _canonical_hash(exact_quote)
            case = update_case(root, case, stage="QUOTE_READY", patch={
                "scope_receipt": {"state": "SUFFICIENT", "scope_receipt_sha256": "scope-sha", "scope_quantity": 180, "primary_scope_unit": "page", "buyer_class": "C1", "requested_outcome": "Format 12 reports"},
                "commercial": {"quote_result": {"decision": "ALLOW_PRESENTATION", "quote": exact_quote}},
            })

            order = record_customer_quote_acceptance(root, case["case_id"], quote_id="QUOTE-EXACT", quote_truth_sha256=exact_quote["quote_truth_sha256"], accepted_via="CONV-TEST")
            persisted = load_case(root, case["case_id"])

            self.assertEqual(order["accepted_quote_id"], "QUOTE-EXACT")
            self.assertEqual(persisted["order_ids"], [order["order_id"]])
            self.assertFalse(persisted["final_order"]["invoice_issue_authority"])
            self.assertFalse(persisted["final_order"]["fulfilment_authority_created"])
            self.assertNotIn("ACCEPT_QUOTE", available_actions(persisted))

    def test_customer_can_accept_exact_issued_quote_as_final_order_intake(self):
        case = {
            "schema": "dio.customer_case.v1",
            "stage": "QUOTE_READY",
            "commercial": {
                "quote_result": {
                    "decision": "ALLOW_PRESENTATION",
                    "quote": {"quote_id": "QUOTE-EXACT", "presentation_authority": True},
                },
            },
            "order_ids": [],
        }
        self.assertNotIn("ACCEPT_QUOTE", available_actions(case))
        case["commercial"]["quote_result"]["quote"]["quote_truth_sha256"] = "a" * 64
        self.assertIn("ACCEPT_QUOTE", available_actions(case))

    def test_operator_quote_message_uses_public_reply_receipt_position(self):
        with tempfile.TemporaryDirectory() as temporary:
            state_root = Path(temporary)
            web_root = state_root / "vesper" / "web_chat"
            session_dir = web_root / "VWC-TEST1234"
            session_dir.mkdir(parents=True)
            (session_dir / "SESSION.json").write_text(json.dumps({
                "schema": "dio.vesper.web_chat.session.v1",
                "conversation_id": "VWC-TEST1234",
                "canonical_case_id": "CASE-TEST",
                "messages": [{"message_id": "MSG-0001", "role": "vesper", "text": "Hello"}],
            }), encoding="utf-8")
            result = append_operator_quote_message("CASE-TEST", {
                "quote_id": "QUOTE-TEST", "presentation_authority": True,
                "quote_truth_sha256": "a" * 64,
                "amount": 500, "currency": "ZAR", "scope_summary": "One page",
                "included_services": ["Formatting"], "exclusions": [], "assumptions": [],
                "delivery_schedule": "Agreed in writing", "valid_until": "2026-12-01",
            }, state_root=state_root)

            self.assertEqual(result["state"], "PRESENTED")
            presented = json.loads((session_dir / "SESSION.json").read_text(encoding="utf-8"))
            self.assertIn("a" * 64, presented["messages"][-1]["text"])
            self.assertTrue((session_dir / "MESSAGE_RECEIPT_0001.json").is_file())
            self.assertFalse((session_dir / "MESSAGE_RECEIPT_0002.json").exists())

    def test_webchat_order_projection_joins_scope_quote_and_quarantine_case(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            session = {
                "schema": "dio.vesper.web_chat.session.v1",
                "conversation_id": "VWC-TEST1234",
                "canonical_conversation_id": "CONV-TEST",
                "canonical_case_id": "CASE-TEST",
                "created_at": "2026-11-05T08:00:00+00:00",
                "updated_at": "2026-11-05T08:05:00+00:00",
                "route": {"state": "RESOLVED", "incarnation": "Document Studio Edit"},
                "handoff": {"state": "READY_FOR_PRODUCT_EXECUTION"},
                "contact": {"name": "Test Customer", "email": "buyer@example.test"},
                "messages": [{"role": "customer", "text": "Please quote this batch", "attachment_ids": ["ATT-1"]}],
            }
            case = {
                "schema": "dio.customer_case.v1",
                "case_id": "CASE-TEST",
                "updated_at": "2026-11-05T08:04:00+00:00",
                "channel_origins": ["webchat"],
                "conversation_ids": ["CONV-TEST"],
                "product_id": "Document Studio Edit",
                "requested_outcome": "Formatted DOCX; PDF optional",
                "scope_receipt": {"state": "SUFFICIENT", "scope_quantity": 180, "primary_scope_unit": "page", "buyer_class": "C1"},
                "intake": {"provided_inputs": {"scope_quantity": 180, "buyer_class": "C1", "requested_outcome": "Formatted DOCX; PDF optional"}, "requirement": {"missing_input_ids": []}},
                "commercial": {"quote_state": "needs_operator_review", "quote_request": {"quote_request_id": "QREQ-TEST", "pricing_model": "per_document"}, "quote_result": {"decision": "NEEDS_YOU", "reason": "quote_authority_requires_operator_review"}},
                "scope": {"customer_stated": {"observations": [{"quantities": [{"value": 12, "unit": "report", "qualifier": "customer_stated"}]}]}},
                "attachments": [{"attachment_id": "ATT-1", "original_file_name": "sample.docx", "state": "quarantined", "sha256": "a" * 64, "safe_to_parse": False}],
                "sample_review": {"state": "ATTACHMENT_QUARANTINED", "review_completed": False, "approved": False},
                "stage": "NEEDS_YOU",
            }
            session_path = root / "vesper" / "web_chat" / "VWC-TEST1234" / "SESSION.json"
            case_path = root / "presence" / "customer_cases" / "cases" / "CASE-TEST.json"
            session_path.parent.mkdir(parents=True)
            case_path.parent.mkdir(parents=True)
            session_path.write_text(json.dumps(session), encoding="utf-8")
            case_path.write_text(json.dumps(case), encoding="utf-8")

            result = collect_vesper_customer_intakes(root)
            row = next(item for item in result["recent"] if item["canonical_case_id"] == "CASE-TEST")

            self.assertEqual(row["scope"]["quantity"], 180)
            self.assertEqual(row["quote"]["quote_request_id"], "QREQ-TEST")
            self.assertEqual(row["quote"]["pricing_band_state"], "GOVERNED_REFERENCE_BAND_NOT_A_QUOTE")
            self.assertEqual(row["quote"]["pricing_band"]["total_reference_band_zar"], {"min": 1800, "max": 14400})
            self.assertEqual(row["sample_review"]["state"], "ATTACHMENT_QUARANTINED")
            self.assertEqual(row["attachments"][0]["attachment_id"], "ATT-1")
            self.assertEqual(row["order_state"], "NEEDS_YOU")

    def test_case_without_session_still_appears_as_an_order(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            case_path = root / "presence" / "customer_cases" / "cases" / "CASE-ORPHAN.json"
            case_path.parent.mkdir(parents=True)
            case_path.write_text(json.dumps({
                "schema": "dio.customer_case.v1",
                "case_id": "CASE-ORPHAN",
                "updated_at": "2026-11-05T08:04:00+00:00",
                "channel_origins": ["webchat"],
                "product_id": "HOMS Assess",
                "stage": "INTAKE_OPEN",
                "scope_receipt": {"state": "MISSING"},
            }), encoding="utf-8")

            result = collect_vesper_customer_intakes(root)
            self.assertIn("CASE-ORPHAN", {row["canonical_case_id"] for row in result["recent"]})


if __name__ == "__main__":
    unittest.main()
