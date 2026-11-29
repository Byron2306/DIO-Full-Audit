import tempfile
import unittest
import base64
import hashlib
import json
import os
import threading
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path
from unittest.mock import patch

from presence_core.customer_cases import load_case, update_case
from presence_core.journey_core import create_journey_case
from presence_core.intake_scope_quote import assess_scope, open_intake, prepare_quote, record_intake_inputs, record_customer_quote_acceptance
from presence_core.customer_intake_workbench import case_detail, case_queue, decide_case, preview_quote
from presence_core.customer_batch_intake import record_accepted_order_batch, review_accepted_order_batch
from presence_core.customer_batch_intake import accepted_order_invoice_spec


ROOT = Path(__file__).resolve().parents[1]


class CustomerIntakeWorkbenchTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name) / "presence"
        case = create_journey_case(self.root, product_id="Document Studio Edit")
        self.case_id = case["case_id"]
        open_intake(ROOT, self.root, self.case_id)
        case = load_case(self.root, self.case_id)
        update_case(self.root, case, patch={
            "attachments": [{"attachment_id": "ATT-SYNTHETIC", "original_file_name": "sample.docx", "state": "quarantined", "sha256": "a" * 64, "safe_to_parse": False, "safe_to_execute": False, "clamav_scan": {"result": "UNAVAILABLE"}}],
            "scope": {"customer_stated": {"observations": [{"quantities": [{"value": 12, "unit": "report", "qualifier": "customer_stated"}]}]}},
        })
        record_intake_inputs(ROOT, self.root, self.case_id, {"requested_outcome": "Format 12 reports, maximum 180 pages", "buyer_class": "C1", "scope_quantity": 180})
        assess_scope(ROOT, self.root, self.case_id)
        prepare_quote(ROOT, self.root, self.case_id)

    def _accepted_case(self):
        detail = case_detail(ROOT, self.root, self.case_id)
        intake = decide_case(ROOT, self.root, self.case_id, action="public_intake_review", decision="APPROVE", operator="synthetic-operator", expected_version=detail["version"], evidence_note="Sample feasibility only")
        terms = {"scope_summary": "Format 12 English DOCX reports, maximum 180 pages", "included_services": ["Formatting"], "exclusions": [], "assumptions": [], "delivery_schedule": "Agreed before work", "valid_until": "2099-12-31", "payment_terms_days": 14}
        issued = decide_case(ROOT, self.root, self.case_id, action="customer_quote_review", decision="APPROVE", operator="synthetic-operator", expected_version=intake["version"], evidence_note="R500 per document for 12 reports", approved_amount_zar=6000, operator_terms=terms)
        quote = issued["quote"]
        record_customer_quote_acceptance(self.root, self.case_id, quote_id=quote["quote_id"], quote_truth_sha256=quote["quote_truth_sha256"], accepted_via="VWC-SYNTHETIC")
        return load_case(self.root, self.case_id)

    def _synthetic_batch_source(self, number, *, scan_result="UNAVAILABLE"):
        aid = f"ATT-BATCH-{number:02}"
        blob = (self.root.parent / "vesper" / "quarantine" / aid / "content.docx").resolve()
        blob.parent.mkdir(parents=True, exist_ok=True)
        data = b"PK\x03\x04synthetic-only-report-" + str(number).encode()
        blob.write_bytes(data)
        digest = hashlib.sha256(data).hexdigest()
        scan = {"result": scan_result, "source_sha256": digest, "scanner_copy_sha256": digest, "scan_ended_at": "2026-11-05T00:00:00Z"}
        row = {"attachment_id": aid, "original_file_name": f"report-{number + 1}.docx", "sha256": digest, "state": "quarantined", "safe_to_parse": False, "safe_to_execute": False, "size_bytes": len(data), "blob_path": str(blob), "clamav_scan": scan}
        manifest = self.root / "quarantine" / aid / "ATTACHMENT.json"
        manifest.parent.mkdir(parents=True, exist_ok=True)
        manifest.write_text(json.dumps(row), encoding="utf-8")
        return row

    def test_queue_search_and_case_detail_show_canonical_discrepancy(self):
        rows = case_queue(self.root, query=self.case_id[5:], limit=10)["cases"]
        self.assertEqual([row["case_id"] for row in rows], [self.case_id])
        detail = case_detail(ROOT, self.root, self.case_id)
        self.assertEqual(detail["pricing_reconciliation"]["scope_quantity"], 180)
        self.assertEqual(detail["pricing_reconciliation"]["pricing_unit"], "document")
        self.assertEqual(detail["pricing_reconciliation"]["unit_reference_band_zar"]["min"], 150)
        self.assertEqual(detail["pricing_reconciliation"]["total_reference_band_zar"], {"min": 1800, "max": 14400})
        self.assertEqual(detail["quote_reason"], "quote_authority_requires_operator_review")
        self.assertFalse(detail["attachments"][0]["safe_to_parse"])

    def test_separate_intake_and_quote_reviews_preserve_holds_and_bind_acceptance(self):
        version = case_detail(ROOT, self.root, self.case_id)["version"]
        intake = decide_case(ROOT, self.root, self.case_id, action="public_intake_review", decision="APPROVE", operator="operator:test", expected_version=version, evidence_note="Reviewed custody and one sample for quotation complexity only")
        self.assertEqual(intake["receipt"]["action"], "public_intake_review")
        self.assertFalse(intake["case"]["attachments"][0]["safe_to_parse"])
        self.assertEqual(intake["case"]["attachments"][0]["clamav_scan"]["result"], "UNAVAILABLE")
        terms = {"scope_summary": "12 reports, capped at 180 pages", "included_services": ["DOCX formatting"], "exclusions": ["Factual edits"], "assumptions": ["Remaining reports resemble the sample"], "delivery_schedule": "Schedule agreed before work", "valid_until": "2099-12-31", "payment_terms_days": 14}
        preview = preview_quote(ROOT, self.root, self.case_id, 6000, "12 reports and sample complexity justify R500 per report", terms)
        self.assertEqual(preview["amount_zar"], 6000)
        self.assertEqual(preview["effective_unit_amount_zar"], 500)
        quote = decide_case(ROOT, self.root, self.case_id, action="customer_quote_review", decision="APPROVE", operator="operator:test", expected_version=intake["version"], evidence_note="12 reports and sample complexity justify R500 per report", approved_amount_zar=6000, operator_terms=terms)
        self.assertEqual(quote["case"]["stage"], "QUOTE_READY")
        self.assertEqual(quote["quote"]["amount"], 6000)
        self.assertFalse(quote["quote"]["invoice_issue_authority"])
        self.assertFalse(quote["quote"]["fulfilment_authority_created"])
        with self.assertRaisesRegex(ValueError, "quote hash"):
            record_customer_quote_acceptance(self.root, self.case_id, quote_id=quote["quote"]["quote_id"], quote_truth_sha256="0" * 64, accepted_via="SYNTHETIC")
        with self.assertRaisesRegex(ValueError, "exact issued quote ID"):
            record_customer_quote_acceptance(self.root, self.case_id, quote_id="QUOTE-WRONG", quote_truth_sha256=quote["quote"]["quote_truth_sha256"], accepted_via="SYNTHETIC")
        order = record_customer_quote_acceptance(self.root, self.case_id, quote_id=quote["quote"]["quote_id"], quote_truth_sha256=quote["quote"]["quote_truth_sha256"], accepted_via="SYNTHETIC")
        self.assertEqual(order["quote_truth_sha256"], quote["quote"]["quote_truth_sha256"])
        self.assertFalse(order["fulfilment_authority_created"])
        self.assertEqual(order["batch_intake"]["expected_document_count"], 12)
        self.assertEqual(order["batch_intake"]["page_cap"], 180)
        self.assertEqual(order["batch_intake"]["state"], "AWAITING_CUSTOMER_FILES")
        self.assertEqual(case_detail(ROOT, self.root, self.case_id)["paypal_invoice"]["state"], "HELD_UNSUPPORTED_QUOTE_CURRENCY")

    def test_stale_version_and_quote_before_intake_are_rejected(self):
        version = case_detail(ROOT, self.root, self.case_id)["version"]
        terms = {"scope_summary": "12 reports", "included_services": ["Formatting"], "exclusions": [], "assumptions": [], "delivery_schedule": "Agreed", "valid_until": "2099-12-31", "payment_terms_days": 14}
        with self.assertRaisesRegex(ValueError, "public intake or sample feasibility review"):
            decide_case(ROOT, self.root, self.case_id, action="customer_quote_review", decision="APPROVE", operator="operator:test", expected_version=version, evidence_note="Price evidence", approved_amount_zar=6000, operator_terms=terms)
        decide_case(ROOT, self.root, self.case_id, action="public_intake_review", decision="REFUSE", operator="operator:test", expected_version=version, evidence_note="Scope is incomplete")
        with self.assertRaisesRegex(ValueError, "stale"):
            decide_case(ROOT, self.root, self.case_id, action="public_intake_review", decision="APPROVE", operator="operator:test", expected_version=version, evidence_note="Later decision")

    def test_quote_refusal_is_canonical_and_cannot_be_accepted(self):
        version = case_detail(ROOT, self.root, self.case_id)["version"]
        intake = decide_case(ROOT, self.root, self.case_id, action="public_intake_review", decision="APPROVE", operator="operator:test", expected_version=version, evidence_note="Sample is suitable for quotation review only")
        refusal = decide_case(ROOT, self.root, self.case_id, action="customer_quote_review", decision="REFUSE", operator="operator:test", expected_version=intake["version"], evidence_note="Pricing cannot be justified from the available scope")
        self.assertEqual(refusal["case"]["commercial"]["quote_result"]["decision"], "REFUSED")
        self.assertEqual(refusal["case"]["commercial"]["quote_state"], "refused")
        self.assertEqual(case_queue(self.root, query=self.case_id)["cases"][0]["quote_decision"], "REFUSED")
        with self.assertRaisesRegex(ValueError, "issued, customer-presentable quote"):
            record_customer_quote_acceptance(self.root, self.case_id, quote_id="QUOTE-FAKE", quote_truth_sha256="0" * 64, accepted_via="SYNTHETIC")

    def test_accepted_batch_stays_on_same_case_and_cannot_start_processing(self):
        version = case_detail(ROOT, self.root, self.case_id)["version"]
        intake = decide_case(ROOT, self.root, self.case_id, action="public_intake_review", decision="APPROVE", operator="operator:test", expected_version=version, evidence_note="Sample feasibility only")
        terms = {"scope_summary": "12 DOCX reports, maximum 180 pages", "included_services": ["Formatting"], "exclusions": ["Factual edits"], "assumptions": ["Batch like sample"], "delivery_schedule": "Agreed before work", "valid_until": "2099-12-31", "payment_terms_days": 14}
        issued = decide_case(ROOT, self.root, self.case_id, action="customer_quote_review", decision="APPROVE", operator="operator:test", expected_version=intake["version"], evidence_note="R500 per document for 12 reports", approved_amount_zar=6000, operator_terms=terms)
        quote = issued["quote"]
        record_customer_quote_acceptance(self.root, self.case_id, quote_id=quote["quote_id"], quote_truth_sha256=quote["quote_truth_sha256"], accepted_via="VWC-SYNTHETIC")
        for number in range(12):
            attachment = self._synthetic_batch_source(number)
            result = record_accepted_order_batch(self.root, self.case_id, [attachment], conversation_id="VWC-SYNTHETIC")
        persisted = load_case(self.root, self.case_id)
        self.assertEqual(persisted["stage"], "QUOTE_READY")
        self.assertEqual(persisted["commercial"]["quote_result"]["quote"]["quote_truth_sha256"], quote["quote_truth_sha256"])
        self.assertEqual(result["batch_intake"]["state"], "QUARANTINED_PENDING_OPERATOR_REVIEW")
        self.assertEqual(len(result["batch_intake"]["source_attachment_ids"]), 12)
        self.assertFalse(result["batch_intake"]["processing_authority_created"])
        self.assertTrue(all(row["safe_to_parse"] is False for row in persisted["attachments"]))
        with self.assertRaisesRegex(ValueError, "document cap"):
            record_accepted_order_batch(self.root, self.case_id, [{"attachment_id": "ATT-EXTRA", "original_file_name": "extra.docx", "sha256": "f" * 64, "state": "quarantined", "safe_to_parse": False, "safe_to_execute": False}], conversation_id="VWC-SYNTHETIC")
        version = case_detail(ROOT, self.root, self.case_id)["version"]
        with self.assertRaisesRegex(ValueError, "Seraph NO_DETECTION"):
            review_accepted_order_batch(self.root, self.case_id, operator="synthetic-operator", expected_version=version, verified_page_count=180, evidence_note="All reports checked")
        with self.assertRaisesRegex(ValueError, "page cap"):
            review_accepted_order_batch(self.root, self.case_id, operator="synthetic-operator", expected_version=version, verified_page_count=181, evidence_note="Out of scope")
        case = load_case(self.root, self.case_id)
        attachments = case["attachments"]
        for row in attachments:
            if row["attachment_id"] in result["batch_intake"]["source_attachment_ids"]:
                row["clamav_scan"] = {"result": "NO_DETECTION", "source_sha256": row["sha256"], "scanner_copy_sha256": row["sha256"], "scan_ended_at": "2026-11-05T00:00:00Z"}
                manifest = self.root / "quarantine" / row["attachment_id"] / "ATTACHMENT.json"
                manifest.write_text(json.dumps(row), encoding="utf-8")
        update_case(self.root, case, patch={"attachments": attachments})
        with self.assertRaisesRegex(ValueError, "stale"):
            review_accepted_order_batch(self.root, self.case_id, operator="synthetic-operator", expected_version=version, verified_page_count=180, evidence_note="All reports checked")
        version = case_detail(ROOT, self.root, self.case_id)["version"]
        reviewed = review_accepted_order_batch(self.root, self.case_id, operator="synthetic-operator", expected_version=version, verified_page_count=180, evidence_note="All 12 scans matched; count verified from source manifests")
        self.assertTrue(reviewed["case"]["final_order"]["batch_intake"]["custody_review_approved"])
        self.assertFalse(reviewed["case"]["final_order"]["batch_intake"]["processing_authority_created"])
        self.assertTrue(all(row["safe_to_parse"] is False for row in reviewed["case"]["attachments"]))

        from products.vesper_web_chat import _process_web_turn
        from presence_core.state import conversation_id
        session = {"conversation_id": "VWC-SYNTHETIC", "canonical_conversation_id": conversation_id("webchat", "VWC-SYNTHETIC"), "canonical_case_id": self.case_id, "route": {"state": "RESOLVED", "incarnation": "Document Studio Edit"}, "messages": [{"role": "vesper"}, {"role": "customer"}]}
        answer, route = _process_web_turn(session, {"message": "What happens next with these reports?"}, state_root=self.root.parent / "vesper" / "web_chat", quarantine_manifest=None, quarantine_root=self.root.parent / "vesper" / "quarantine", message_id="WEB-SYNTHETIC")
        self.assertEqual(answer["web_case"]["case_id"], self.case_id)
        self.assertIn("12", answer["reply"]["text"])
        self.assertIn("quarantined", answer["reply"]["text"].lower())
        self.assertEqual(route["incarnation"], "Document Studio Edit")
        from products.vesper_web_chat import post_message, VesperWebChatValidationError
        session_path = self.root.parent / "vesper" / "web_chat" / "VWC-SYNTHETIC" / "SESSION.json"
        session_path.parent.mkdir(parents=True)
        session_path.write_text(json.dumps({"schema": "dio.vesper.web_chat.session.v1", **session}), encoding="utf-8")
        with self.assertRaisesRegex(VesperWebChatValidationError, "document cap"):
            post_message("VWC-SYNTHETIC", {"message": "One more", "attachments": [{"filename": "extra.docx"}]}, state_root=self.root.parent / "vesper" / "web_chat")

    def test_http_batch_custody_review_is_authenticated_versioned_and_held(self):
        from scripts import serve_business_workbench as business
        initial = case_detail(ROOT, self.root, self.case_id)
        intake = decide_case(ROOT, self.root, self.case_id, action="public_intake_review", decision="APPROVE", operator="synthetic-operator", expected_version=initial["version"], evidence_note="Sample feasibility only")
        terms = {"scope_summary": "12 DOCX reports, maximum 180 pages", "included_services": ["Formatting"], "exclusions": [], "assumptions": [], "delivery_schedule": "Agreed before work", "valid_until": "2099-12-31", "payment_terms_days": 14}
        issued = decide_case(ROOT, self.root, self.case_id, action="customer_quote_review", decision="APPROVE", operator="synthetic-operator", expected_version=intake["version"], evidence_note="R500 per document", approved_amount_zar=6000, operator_terms=terms)
        quote = issued["quote"]
        record_customer_quote_acceptance(self.root, self.case_id, quote_id=quote["quote_id"], quote_truth_sha256=quote["quote_truth_sha256"], accepted_via="VWC-SYNTHETIC")
        sources = [self._synthetic_batch_source(n, scan_result="NO_DETECTION") for n in range(12)]
        record_accepted_order_batch(self.root, self.case_id, sources, conversation_id="VWC-SYNTHETIC")
        with patch.dict(os.environ, {"DIO_STATE_ROOT": str(self.root.parent), "DIO_BUSINESS_OPERATOR_USER": "synthetic-operator", "DIO_BUSINESS_OPERATOR_PASSWORD": "synthetic-secret"}):
            server = ThreadingHTTPServer(("127.0.0.1", 0), business.BusinessWorkbenchHandler)
            server.market_port = 8770
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            self.addCleanup(server.server_close)
            self.addCleanup(server.shutdown)
            base = f"http://127.0.0.1:{server.server_port}"
            auth = "Basic " + base64.b64encode(b"synthetic-operator:synthetic-secret").decode()
            version = case_detail(ROOT, self.root, self.case_id)["version"]
            payload = {"confirmed": True, "case_id": self.case_id, "expected_version": version, "verified_page_count": 180, "evidence_note": "Synthetic 12-source custody and page-count review"}
            def request(*, authenticated=True, origin=True):
                headers = {"Content-Type": "application/json"}
                if authenticated: headers["Authorization"] = auth
                if origin: headers["Origin"] = base
                req = urllib.request.Request(base + "/api/business/customer-case/batch-review", data=json.dumps(payload).encode(), headers=headers)
                try:
                    with urllib.request.urlopen(req, timeout=5) as response: return response.status, json.load(response)
                except urllib.error.HTTPError as exc: return exc.code, json.load(exc)
            self.assertEqual(request(authenticated=False)[0], 401)
            self.assertEqual(request(origin=False)[0], 403)
            status, reviewed = request()
            self.assertEqual(status, 200)
            self.assertEqual(reviewed["receipt"]["operator"], "synthetic-operator")
            self.assertEqual(request()[0], 409)
            current = load_case(self.root, self.case_id)
            self.assertEqual(current["stage"], "QUOTE_READY")
            self.assertFalse(current["final_order"]["batch_intake"]["processing_authority_created"])
            from presence_core.settlement_truth import record_controlled_test_settlement
            from presence_core.fulfilment_contract import build_fulfilment_request, _canonical_hash, EXECUTION_PROFILE_SCHEMA
            record_controlled_test_settlement(self.root, self.case_id, receipt_id="SYNTHETIC-SETTLEMENT", authorized_by="synthetic-operator", reason="Synthetic fulfilment gate proof; no funds moved")
            profile = {"schema": EXECUTION_PROFILE_SCHEMA, "journey_product_id": "Document Studio Edit", "adapter_id": "synthetic-document-adapter", "adapter_version": "1", "release_authority_created": False, "external_send_authority": False, "authority_created": False}
            profile["execution_profile_sha256"] = _canonical_hash(profile)
            queued = build_fulfilment_request(self.root, self.case_id, profile)
            self.assertEqual(queued["quote_truth_sha256"], quote["quote_truth_sha256"])
            self.assertEqual(load_case(self.root, self.case_id)["stage"], "WORK_QUEUED")
            self.assertFalse(load_case(self.root, self.case_id)["fulfilment"]["release_authority"])

    def test_http_workbench_requires_auth_and_records_distinct_actions(self):
        from scripts import serve_business_workbench as business
        session_path = self.root.parent / "vesper" / "web_chat" / "VWC-SYNTHETIC" / "SESSION.json"
        session_path.parent.mkdir(parents=True)
        session_path.write_text(json.dumps({"schema": "dio.vesper.web_chat.session.v1", "conversation_id": "VWC-SYNTHETIC", "canonical_case_id": self.case_id, "messages": [{"message_id": "MSG-1", "role": "customer", "text": "Please quote 12 reports, up to 180 pages"}]}), encoding="utf-8")
        session = json.loads(session_path.read_text(encoding="utf-8"))
        session["contact"] = {"name": "Synthetic Buyer", "email": "buyer@example.test"}
        session_path.write_text(json.dumps(session), encoding="utf-8")
        with patch.dict(os.environ, {"DIO_STATE_ROOT": str(self.root.parent), "DIO_BUSINESS_OPERATOR_USER": "synthetic-operator", "DIO_BUSINESS_OPERATOR_PASSWORD": "synthetic-secret"}), patch.object(business, "EVENT_LOG", self.root.parent / "events.jsonl"):
            server = ThreadingHTTPServer(("127.0.0.1", 0), business.BusinessWorkbenchHandler)
            server.market_port = 8770
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            self.addCleanup(server.server_close)
            self.addCleanup(server.shutdown)
            base = f"http://127.0.0.1:{server.server_port}"
            auth = "Basic " + base64.b64encode(b"synthetic-operator:synthetic-secret").decode()

            def request(path, payload=None, *, authenticated=True, origin=True):
                headers = {"Authorization": auth} if authenticated else {}
                if payload is not None:
                    headers["Content-Type"] = "application/json"
                    if origin:
                        headers["Origin"] = base
                req = urllib.request.Request(base + path, data=json.dumps(payload).encode() if payload is not None else None, headers=headers)
                try:
                    with urllib.request.urlopen(req, timeout=5) as response:
                        return response.status, json.load(response)
                except urllib.error.HTTPError as exc:
                    return exc.code, json.load(exc)

            self.assertEqual(request("/api/business/customer-cases", authenticated=False)[0], 401)
            status, queue = request(f"/api/business/customer-cases?q={self.case_id}")
            self.assertEqual(status, 200)
            self.assertEqual(queue["total"], 1)
            self.assertEqual(request("/api/business/customer-cases?q=Synthetic%20Buyer")[1]["total"], 1)
            status, detail = request(f"/api/business/customer-case?case_id={self.case_id}")
            self.assertEqual(status, 200)
            self.assertEqual(detail["conversation"][0]["text"], "Please quote 12 reports, up to 180 pages")
            intake = {"confirmed": True, "case_id": self.case_id, "action": "public_intake_review", "decision": "APPROVE", "expected_version": detail["version"], "evidence_note": "One sample reviewed for quotation feasibility; quarantine remains"}
            self.assertEqual(request("/api/business/customer-case/review", intake, origin=False)[0], 403)
            status, approved = request("/api/business/customer-case/review", intake)
            self.assertEqual(status, 200)
            self.assertEqual(approved["receipt"]["operator"], "synthetic-operator")
            self.assertEqual(request("/api/business/customer-case/review", intake)[0], 409)
            terms = {"scope_summary": "12 reports, maximum 180 pages", "included_services": ["DOCX formatting"], "exclusions": ["Factual edits"], "assumptions": ["Similar to sample"], "delivery_schedule": "Agreed before work", "valid_until": "2099-12-31", "payment_terms_days": 14}
            quote = {"confirmed": True, "case_id": self.case_id, "action": "customer_quote_review", "decision": "APPROVE", "expected_version": approved["version"], "evidence_note": "R500 per report for 12 reports", "approved_amount_zar": 6000, "operator_terms": terms}
            self.assertEqual(request("/api/business/customer-case/quote-preview", quote)[0], 200)
            status, issued = request("/api/business/customer-case/review", quote)
            self.assertEqual(status, 200)
            self.assertEqual(issued["quote"]["amount"], 6000)
            self.assertEqual(issued["presentation"]["state"], "PRESENTED")
            record_customer_quote_acceptance(self.root, self.case_id, quote_id=issued["quote"]["quote_id"], quote_truth_sha256=issued["quote"]["quote_truth_sha256"], accepted_via="VWC-SYNTHETIC")
            with patch("scripts.serve_control_deck_ms10.load_policy", return_value={"invoice_authority": "issue"}):
                invoice_status, invoice_result = request("/api/business/vesper/invoice/issue-and-return", {"confirmed": True, "case_id": self.case_id, "customer_name": "Synthetic Buyer"})
            self.assertEqual(invoice_status, 200)
            self.assertIn("12 DOCX reports", invoice_result["invoice"]["line_items"][0]["description"])
            self.assertEqual(request("/api/business/vesper/quote/issue", {"case_id": self.case_id})[0], 410)

    def test_accepted_web_upload_attaches_to_order_without_successor_case(self):
        from products.vesper_web_chat import _process_web_turn
        from presence_core.state import conversation_id
        canonical_id = conversation_id("webchat", "VWC-SYNTHETIC")
        case = load_case(self.root, self.case_id)
        update_case(self.root, case, stage="QUOTE_READY", patch={"commercial": {"quote_result": {"decision": "ALLOW_PRESENTATION", "quote": {"quote_id": "QUOTE-SYNTHETIC", "quote_truth_sha256": "a" * 64}}, "customer_acceptance": {"accepted_at": "2026-11-05T08:00:00+00:00"}}, "final_order": {"order_id": "ORD-SYNTHETIC", "accepted_quote_id": "QUOTE-SYNTHETIC", "quote_truth_sha256": "a" * 64, "batch_intake": {"state": "AWAITING_CUSTOMER_FILES", "expected_document_count": 12, "page_cap": 180, "source_attachment_ids": []}}})
        blob = self.root.parent / "vesper" / "quarantine" / "source.blob"
        blob.parent.mkdir(parents=True)
        blob.write_bytes(b"synthetic DOCX bytes")
        import hashlib
        manifest = {"attachments": [{"quarantine_path": str(blob), "sha256": hashlib.sha256(blob.read_bytes()).hexdigest(), "bytes": blob.stat().st_size, "source_ref": "synthetic-1", "filename": "report-1.docx", "declared_mime_type": "application/vnd.openxmlformats-officedocument.wordprocessingml.document", "attachment_id": "WEB-1"}]}
        session = {"conversation_id": "VWC-SYNTHETIC", "canonical_conversation_id": canonical_id, "canonical_case_id": self.case_id, "route": {"state": "RESOLVED", "incarnation": "Document Studio Edit"}, "messages": [{"role": "vesper"}, {"role": "customer"}]}
        with patch("presence_core.clamav_docker_scanner.scan_bytes_with_seraph_clamav", return_value={"result": "UNAVAILABLE"}):
            answer, _ = _process_web_turn(session, {"message": "First batch report"}, state_root=self.root.parent / "vesper" / "web_chat", quarantine_manifest=manifest, quarantine_root=blob.parent, message_id="WEB-SYNTHETIC")
        persisted = load_case(self.root, self.case_id)
        self.assertEqual(answer["web_case"]["case_id"], self.case_id)
        self.assertEqual(len(persisted["final_order"]["batch_intake"]["source_attachment_ids"]), 1)
        self.assertEqual(persisted["stage"], "QUOTE_READY")
        self.assertFalse(persisted["attachments"][-1]["safe_to_parse"])
        self.assertEqual(len(case_queue(self.root)["cases"]), 1)

    def test_invoice_storage_honours_external_state_root(self):
        from commerce.invoices import create_invoice, load_invoice
        fake_repo = Path(self.temp.name) / "fake-repo"
        external_state = Path(self.temp.name) / "external-state"
        with patch.dict(os.environ, {"DIO_STATE_ROOT": str(external_state)}):
            invoice = create_invoice(fake_repo, {"invoice_id": "INV-SYNTHETIC", "customer_name": "Synthetic Buyer", "description": "12 DOCX reports, maximum 180 pages", "amount_minor": 600000, "currency": "ZAR", "due_date": "2099-12-31", "case_id": "CASE-SYNTHETIC", "quote_id": "QUOTE-SYNTHETIC"}, issue=True, operator="synthetic-operator")
            self.assertEqual(load_invoice(fake_repo, invoice["invoice_id"])["total_minor"], 600000)
            self.assertTrue((external_state / "invoices" / "INV-SYNTHETIC" / "INVOICE.json").is_file())
            self.assertFalse((fake_repo / "state" / "invoices" / "INV-SYNTHETIC" / "INVOICE.json").exists())

    def test_invoice_spec_binds_exact_batch_scope_and_due_date_from_issue(self):
        case = self._accepted_case()
        spec = accepted_order_invoice_spec(case, customer_name="Synthetic Buyer", customer_email="buyer@example.test", issue_date="2026-11-05")
        self.assertEqual(spec["amount_minor"], 600000)
        self.assertEqual(spec["due_date"], "2026-11-19")
        self.assertIn("12 DOCX reports", spec["description"])
        self.assertIn("180 pages", spec["description"])
        self.assertEqual(spec["quote_truth_sha256"], case["final_order"]["quote_truth_sha256"])
        self.assertEqual(spec["scope_receipt_sha256"], case["scope_receipt"]["scope_receipt_sha256"])
        tampered = json.loads(json.dumps(case))
        tampered["commercial"]["quote_result"]["quote"]["scope_summary"] = "Unlimited work"
        with self.assertRaisesRegex(ValueError, "hash integrity"):
            accepted_order_invoice_spec(tampered, customer_name="Synthetic Buyer")

    def test_auto_invoice_uses_accepted_scope_and_returns_once_in_bound_chat(self):
        from datetime import datetime, timedelta, timezone
        from products import vesper_web_chat as chat
        from commerce.invoices import load_invoice, list_invoices
        case = self._accepted_case()
        session_root = self.root.parent / "vesper" / "web_chat"
        session_path = session_root / "VWC-SYNTHETIC" / "SESSION.json"
        session_path.parent.mkdir(parents=True)
        session = {"schema": "dio.vesper.web_chat.session.v1", "conversation_id": "VWC-SYNTHETIC", "canonical_case_id": self.case_id, "contact": {"name": "Synthetic Buyer", "email": "buyer@example.test"}, "messages": [{"message_id": "MSG-0001", "role": "vesper", "text": "Hello"}]}
        session_path.write_text(json.dumps(session), encoding="utf-8")
        with patch.dict(os.environ, {"DIO_STATE_ROOT": str(self.root.parent)}), patch("scripts.serve_control_deck_ms10.load_policy", return_value={"invoice_authority": "issue"}):
            first = chat._auto_issue_accepted_quote_invoice(self.case_id, session=session, state_root=self.root.parent)
            second = chat._auto_issue_accepted_quote_invoice(self.case_id, session=session, state_root=self.root.parent)
            invoice = load_invoice(ROOT, first["invoice_id"])
            self.assertEqual(len(list_invoices(ROOT)), 1)
        self.assertEqual(first["state"], "issued_and_returned")
        self.assertEqual(second["invoice_id"], first["invoice_id"])
        self.assertIn("12 DOCX reports", invoice["line_items"][0]["description"])
        self.assertIn("180 pages", invoice["line_items"][0]["description"])
        self.assertEqual(invoice["lineage"]["quote_truth_sha256"], case["final_order"]["quote_truth_sha256"])
        self.assertEqual(invoice["due_date"], (datetime.now(timezone.utc).date() + timedelta(days=14)).isoformat())


if __name__ == "__main__":
    unittest.main()
