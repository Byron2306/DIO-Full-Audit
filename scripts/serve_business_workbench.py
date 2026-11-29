#!/usr/bin/env python3
from __future__ import annotations

import argparse
import base64
import hashlib
import hmac
import json
import os
import re
from http import HTTPStatus
from http.server import ThreadingHTTPServer
from pathlib import Path
import sys
from urllib.parse import parse_qs, urlsplit

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from dio_secrets import load_secret_env  # noqa: E402
from operator_evidence_intake import stage_controlled_evidence_run  # noqa: E402
from operator_production import (  # noqa: E402
    create_marketing_pack,
    production_state,
    run_evidence_gate,
    run_factory_test,
)
from portfolio_runtime import import_portfolio  # noqa: E402
from semantic_marketing import PROFILE_COMPATIBILITY, semantic_marketing_brief  # noqa: E402
from scripts.serve_control_deck import EVENT_LOG, emit_event  # noqa: E402
from scripts.serve_control_deck_ms10 import MS10ControlDeckHandler, _read_json_body  # noqa: E402


SEMANTIC_BOUNDARY_ASSET = "config/atlas/dio_meta_incarnation_crosswalk.csv"


class BusinessWorkbenchHandler(MS10ControlDeckHandler):
    server_version = "DIOBusinessWorkbench/3.5"

    def _operator_authorize(self, mutable=False):
        port = self.server.server_port
        host = self.headers.get("Host", "")
        allowed_hosts = {
            f"127.0.0.1:{port}",
            f"localhost:{port}",
            f"[::1]:{port}",
        }
        if host not in allowed_hosts:
            self.send_json(
                {"error": "invalid_operator_host"},
                HTTPStatus.FORBIDDEN,
            )
            return False

        origin = self.headers.get("Origin")
        if origin and origin != f"http://{host}":
            self.send_json(
                {"error": "invalid_operator_origin"},
                HTTPStatus.FORBIDDEN,
            )
            return False

        fetch_site = self.headers.get("Sec-Fetch-Site")
        if fetch_site and fetch_site not in {
            "same-origin", "none"
        }:
            self.send_json(
                {"error": "cross_site_operator_request"},
                HTTPStatus.FORBIDDEN,
            )
            return False

        if mutable and origin != f"http://{host}":
            self.send_json(
                {"error": "operator_post_origin_required"},
                HTTPStatus.FORBIDDEN,
            )
            return False

        return self._case_operator() is not None

    def _case_operator(self) -> str | None:
        """Require a configured operator secret; never trust a client-supplied name."""
        configured_user = os.getenv("DIO_BUSINESS_OPERATOR_USER", "").strip()
        configured_password = os.getenv("DIO_BUSINESS_OPERATOR_PASSWORD", "")
        if not configured_user or not configured_password:
            self.send_json({"error": "operator_auth_unconfigured", "message": "Set DIO_BUSINESS_OPERATOR_USER and DIO_BUSINESS_OPERATOR_PASSWORD for customer review decisions"}, HTTPStatus.SERVICE_UNAVAILABLE)
            return None
        header = self.headers.get("Authorization", "")
        try:
            scheme, encoded = header.split(" ", 1)
            user, password = base64.b64decode(encoded, validate=True).decode("utf-8").split(":", 1)
        except (ValueError, UnicodeDecodeError):
            scheme, user, password = "", "", ""
        if scheme.lower() != "basic" or not hmac.compare_digest(user, configured_user) or not hmac.compare_digest(password, configured_password):
            body = b'{"error":"operator_auth_required"}'
            self.send_response(HTTPStatus.UNAUTHORIZED)
            self.send_header("WWW-Authenticate", 'Basic realm="DIO Customer Review", charset="UTF-8"')
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)
            return None
        return configured_user

    def _case_post_origin_ok(self) -> bool:
        origin = self.headers.get("Origin", "")
        host = self.headers.get("Host", "")
        return bool(origin and host and origin in {f"http://{host}", f"http://127.0.0.1:{self.server.server_port}", f"http://localhost:{self.server.server_port}"} and self.headers.get("Content-Type", "").split(";", 1)[0].strip().lower() == "application/json")

    def _serve_business_page(self) -> None:
        page = (ROOT / "dashboard" / "business.html").read_text(encoding="utf-8")
        market_url = f"http://127.0.0.1:{self.server.market_port}"
        page = page.replace("http://127.0.0.1:8770", market_url)
        market_url = f"http://127.0.0.1:{self.server.market_port}"
        page = page.replace("http://127.0.0.1:8770", market_url)
        page = page.replace(
            '<div class="topnav">',
            '<div class="topnav"><a class="btn green" href="/dashboard/production.html">Production Studio</a><a class="btn gold" href="/dashboard/connections.html">Connections & Secrets</a>',
            1,
        )
        page = page.replace(
            '<a class="btn" href="#presence">Sites & social</a>',
            '<a class="btn" href="#presence">Sites & social</a><a class="btn green" href="/dashboard/production.html">Production</a><a class="btn" href="/dashboard/connections.html">Secrets & connections</a>',
            1,
        )
        youtube = '<a class="card launch social" target="_blank" rel="noreferrer" href="https://www.youtube.com/@DIOworkflows"><small>Social</small><b>YouTube</b><span>@DIOworkflows</span></a>'
        tiktok = (
            '<a class="card launch social" target="_blank" rel="noreferrer" href="https://business.tiktok.com/"><small>Social</small><b>TikTok Business</b><span>Business account / center</span></a>'
            '<a class="card launch social" target="_blank" rel="noreferrer" href="https://ads.tiktok.com/"><small>Advertising</small><b>TikTok Ads</b><span>Ads Manager</span></a>'
        )
        page = page.replace(youtube, youtube + tiktok, 1)
        self._send_bytes(page.encode("utf-8"), "text/html; charset=utf-8")

    def _serve_production_page(self) -> None:
        page = (ROOT / "dashboard" / "production.html").read_text(encoding="utf-8")
        business_url = f"http://127.0.0.1:{self.server.server_port}"
        market_url = f"http://127.0.0.1:{self.server.market_port}"
        page = page.replace("http://127.0.0.1:8765", business_url)
        page = page.replace("http://127.0.0.1:8770", market_url)
        market_url = f"http://127.0.0.1:{self.server.market_port}"
        page = page.replace("http://127.0.0.1:8770", market_url)
        injection = '<script src="/dashboard/production_semantic.js"></script>'
        page = page.replace("</body>", '<script src="/dashboard/production_media_retry.js"></script></body>', 1)
        if injection not in page:
            page = page.replace("</body>", injection + "</body>", 1)
        self._send_bytes(page.encode("utf-8"), "text/html; charset=utf-8")

    @staticmethod
    def _merge_semantic_marketing(payload: dict) -> tuple[dict, dict]:
        merged = dict(payload)
        incarnation = str(merged.get("incarnation") or "").strip()
        if not incarnation:
            raise ValueError("Select a canonical incarnation before creating marketing assets")
        brief = semantic_marketing_brief(incarnation)
        requested_profile = str(merged.get("profile_id") or "").strip()

        if requested_profile:
            allowed = PROFILE_COMPATIBILITY.get(requested_profile)
            if not allowed or incarnation not in allowed:
                raise ValueError(
                    f"Marketing profile {requested_profile} is not evidence-compatible with {incarnation}. "
                    "Let DIO generate the semantic brief for this incarnation instead."
                )
            if not str(merged.get("audience_id") or "").strip() and brief.get("profile_id") == requested_profile:
                merged["audience_id"] = brief.get("audience_id") or ""
        elif brief.get("profile_id"):
            merged["profile_id"] = brief["profile_id"]
            merged["audience_id"] = brief.get("audience_id") or ""
        else:
            for key, value in (brief.get("brief") or {}).items():
                if not str(merged.get(key) or "").strip():
                    merged[key] = value
            if not str(merged.get("source_image") or "").strip() and brief.get("source_image"):
                merged["source_image"] = brief["source_image"]
            if not str(merged.get("proof_asset") or "").strip() and brief.get("proof_asset"):
                merged["proof_asset"] = brief["proof_asset"]

            # A rendered campaign is still a marketing hypothesis. When the
            # incarnation does not have an execution-proof object, bind media
            # to the canonical portfolio evidence boundary rather than
            # inventing proof or refusing the render entirely.
            if not str(merged.get("proof_asset") or "").strip():
                merged["proof_asset"] = SEMANTIC_BOUNDARY_ASSET
                brief["evidence_binding"] = {
                    "kind": "CANONICAL_PORTFOLIO_BOUNDARY",
                    "path": SEMANTIC_BOUNDARY_ASSET,
                    "execution_proof_claimed": False,
                }
            else:
                brief["evidence_binding"] = {
                    "kind": "PRODUCT_PROOF_ASSET",
                    "path": str(merged["proof_asset"]),
                    "execution_proof_claimed": False,
                }
        return merged, brief

    @staticmethod
    def _bind_semantic_receipt(result: dict, brief: dict) -> None:
        output_dir = Path(str(result.get("output_dir") or ""))
        if not output_dir.is_dir():
            return
        brief_path = output_dir / "SEMANTIC_MARKETING_BRIEF.json"
        brief_path.write_text(json.dumps(brief, indent=2, ensure_ascii=True) + "\n", encoding="utf-8")
        result["semantic_brief_path"] = str(brief_path)
        result["semantic_brief"] = brief
        receipt_path = output_dir / "OPERATOR_MARKETING_RECEIPT.json"
        if receipt_path.is_file():
            try:
                receipt = json.loads(receipt_path.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError):
                receipt = {}
            if isinstance(receipt, dict):
                receipt["semantic_brief_path"] = str(brief_path)
                receipt["semantic_brief_truth_class"] = brief.get("truth_class")
                receipt["semantic_generation_mode"] = brief.get("generation_mode")
                receipt["semantic_evidence_binding"] = brief.get("evidence_binding") or {}
                receipt["observed_market_demand"] = False
                receipt["best_audience_proved"] = False
                receipt["authority_created"] = False
                receipt_path.write_text(json.dumps(receipt, indent=2, ensure_ascii=True) + "\n", encoding="utf-8")

    def do_GET(self) -> None:
        if not self._operator_authorize():
            return
        split = urlsplit(self.path)
        route = split.path
        if route in {"/api/business/customer-cases", "/api/business/customer-case", "/api/business/vesper/conversation", "/api/business/vesper/attachment"}:
            if self._case_operator() is None:
                return
        if route in {"/api/business/customer-cases", "/api/business/customer-case"}:
            try:
                from presence_core.config import state_base
                from presence_core.customer_intake_workbench import case_queue, case_detail
                query = parse_qs(split.query)
                state_root = state_base(ROOT) / "presence"
                if route.endswith("customer-cases"):
                    self.send_json(case_queue(state_root, query=str((query.get("q") or [""])[0]), stage=str((query.get("stage") or [""])[0]), offset=int((query.get("offset") or [0])[0]), limit=int((query.get("limit") or [50])[0])))
                else:
                    self.send_json(case_detail(ROOT, state_root, str((query.get("case_id") or [""])[0])))
            except (OSError, RuntimeError, ValueError, TypeError) as exc:
                self.send_json({"error": "customer_case_unavailable", "message": str(exc)}, HTTPStatus.BAD_REQUEST)
            return
        if route == "/api/business/vesper/conversation":
            try:
                from products.vesper_web_chat import customer_journey, load_session

                conversation_id = str((parse_qs(split.query).get("conversation_id") or [""])[0]).strip()
                if not conversation_id:
                    raise ValueError("conversation_id is required")
                session = load_session(conversation_id)
                case_id = str(session.get("canonical_case_id") or "")
                self.send_json({
                    "conversation_id": conversation_id,
                    "canonical_case_id": case_id,
                    "updated_at": session.get("updated_at"),
                    "contact": {key: str((session.get("contact") or {}).get(key) or "") for key in ("name", "email", "organisation")},
                    "route": session.get("route") or {},
                    "messages": [{"message_id": str(row.get("message_id") or ""), "role": str(row.get("role") or ""), "text": str(row.get("text") or ""), "created_at": str(row.get("created_at") or ""), "attachment_ids": list(row.get("attachment_ids") or []), "message_kind": str(row.get("message_kind") or "")} for row in session.get("messages") or []],
                    "journey": customer_journey(conversation_id) if case_id else {"state": "NOT_STARTED", "view": None},
                    "operator_view_only": True,
                    "authority_created": False,
                })
            except (OSError, RuntimeError, ValueError) as exc:
                self.send_json({"error": "vesper_conversation_unavailable", "message": str(exc)}, HTTPStatus.BAD_REQUEST)
            return
        if route == "/api/business/vesper/attachment":
            try:
                from presence_core.config import state_base
                from presence_core.customer_cases import load_case

                query = parse_qs(split.query)
                case_id = str((query.get("case_id") or [""])[0]).strip()
                attachment_id = str((query.get("attachment_id") or [""])[0]).strip()
                if not case_id or not attachment_id:
                    raise ValueError("case_id and attachment_id are required")
                state_root = state_base(ROOT)
                case = load_case(state_root / "presence", case_id)
                attachment = next((row for row in (case or {}).get("attachments") or [] if str(row.get("attachment_id") or "") == attachment_id), None)
                if not attachment or attachment.get("state") != "quarantined":
                    raise ValueError("quarantined case attachment not found")
                manifest_path = state_root / "presence" / "quarantine" / attachment_id / "ATTACHMENT.json"
                manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
                if manifest.get("attachment_id") != attachment_id or manifest.get("state") != "quarantined":
                    raise ValueError("attachment quarantine manifest mismatch")
                blob = Path(str(manifest.get("blob_path") or "")).resolve()
                quarantine_root = (state_root / "vesper" / "quarantine").resolve()
                if quarantine_root not in blob.parents or not blob.is_file():
                    raise ValueError("quarantined attachment blob is unavailable")
                size = blob.stat().st_size
                if size > 25 * 1024 * 1024 or size != int(manifest.get("size_bytes") or -1):
                    raise ValueError("quarantined attachment size check failed")
                data = blob.read_bytes()
                digest = hashlib.sha256(data).hexdigest()
                if digest != str(manifest.get("sha256") or "") or digest != str(attachment.get("sha256") or ""):
                    raise ValueError("quarantined attachment integrity check failed")
                filename = re.sub(r"[^A-Za-z0-9._ -]", "_", Path(str(manifest.get("original_file_name") or attachment.get("original_file_name") or "sample.bin")).name)[:120] or "sample.bin"
                self._send_bytes(data, "application/octet-stream", filename)
            except (OSError, RuntimeError, ValueError, TypeError, json.JSONDecodeError) as exc:
                self.send_json({"error": "vesper_attachment_unavailable", "message": str(exc)}, HTTPStatus.BAD_REQUEST)
            return
        if route == "/api/business/production/marketing-media-recovery":
            from scripts.operator_media_recovery import inspect_run
            try:
                run_id = str((parse_qs(split.query).get("run_id") or [""])[0]).strip()
                self.send_json(inspect_run(run_id))
            except (OSError, RuntimeError, ValueError) as exc:
                self.send_json({"error": "marketing_media_recovery_blocked", "message": str(exc)}, HTTPStatus.BAD_REQUEST)
            return
        if route in {"/dashboard/production.html", "/production"}:
            self._serve_production_page()
            return
        if route == "/api/business/production/marketing-brief":
            incarnation = str((parse_qs(split.query).get("incarnation") or [""])[0]).strip()
            try:
                self.send_json(semantic_marketing_brief(incarnation))
            except ValueError as exc:
                self.send_json({"error": "semantic_brief_blocked", "message": str(exc)}, HTTPStatus.BAD_REQUEST)
            return
        if route == "/api/business/production/state":
            state = production_state()
            state["marketing"]["profile_compatibility"] = {key: sorted(value) for key, value in PROFILE_COMPATIBILITY.items()}
            state["marketing"]["semantic_brief_endpoint"] = "/api/business/production/marketing-brief"
            state["marketing"]["manual_pain_audience_required"] = False
            state["marketing"]["semantic_boundary_media_fallback"] = True
            self.send_json(state)
            return
        if route == "/api/business/portfolio":
            self.send_json(import_portfolio(force=False))
            return
        if route == "/api/business/health":
            portfolio = import_portfolio(force=False)
            self.send_json(
                {
                    "ok": True,
                    "service": "dio-business",
                    "version": "3.5",
                    "portfolio_auto_import": True,
                    "canonical_incarnations": portfolio.get("canonical_incarnation_count", 0),
                    "production_studio": True,
                    "marketing_asset_factory": True,
                    "semantic_marketing_briefs": True,
                    "manual_pain_audience_required": False,
                    "semantic_boundary_media_fallback": True,
                    "fresh_controlled_evidence_runs": True,
                    "factory_test_bench": True,
                    "evidence_gate": True,
                    "marketing_profile_compatibility_enforced": True,
                    "candidate_incarnations_promoted": False,
                }
            )
            return
        super().do_GET()

    def do_POST(self) -> None:
        if not self._operator_authorize(mutable=True):
            return
        route = urlsplit(self.path).path
        if route == "/api/business/customer-case/quote-preview":
            if self._case_operator() is None:
                return
            if not self._case_post_origin_ok():
                self.send_json({"error": "invalid_review_origin"}, HTTPStatus.FORBIDDEN)
                return
            try:
                from presence_core.config import state_base
                from presence_core.customer_intake_workbench import preview_quote
                payload = _read_json_body(self, 65536)
                result = preview_quote(ROOT, state_base(ROOT) / "presence", str(payload.get("case_id") or ""), payload.get("approved_amount_zar"), str(payload.get("evidence_note") or ""), payload.get("operator_terms") or {})
                if result["case_version"] != str(payload.get("expected_version") or ""):
                    raise ValueError("stale customer case version; reload the case")
                self.send_json(result)
            except (OSError, RuntimeError, ValueError, TypeError, json.JSONDecodeError) as exc:
                code = HTTPStatus.CONFLICT if "stale customer case version" in str(exc) else HTTPStatus.BAD_REQUEST
                self.send_json({"error": "quote_preview_blocked", "message": str(exc)}, code)
            return
        if route == "/api/business/customer-case/quote-revision":
            operator = self._case_operator()
            if operator is None:
                return
            if not self._case_post_origin_ok():
                self.send_json({"error": "invalid_review_origin", "message": "Same-origin JSON request required"}, HTTPStatus.FORBIDDEN)
                return
            try:
                from scripts.quote_revision_workbench import preview, approve, retry_presentation
                payload = _read_json_body(self, 65536)
                mode = str(payload.get("mode") or "")
                if mode == "preview":
                    result = preview(ROOT)
                elif mode == "approve":
                    result = approve(ROOT, operator=operator, request=payload)
                elif mode == "retry_presentation":
                    if payload.get("confirmed") is not True:
                        raise ValueError("explicit operator confirmation required")
                    result = retry_presentation(ROOT)
                else:
                    raise ValueError("unknown quote revision operation")
                self.send_json(result)
            except (OSError, RuntimeError, ValueError, TypeError, KeyError, json.JSONDecodeError) as exc:
                self.send_json({"error": "quote_revision_refused", "message": str(exc)}, HTTPStatus.CONFLICT)
            return
        if route == "/api/business/customer-case/review":
            operator = self._case_operator()
            if operator is None:
                return
            if not self._case_post_origin_ok():
                self.send_json({"error": "invalid_review_origin", "message": "Same-origin JSON request required"}, HTTPStatus.FORBIDDEN)
                return
            try:
                from presence_core.config import state_base
                from presence_core.customer_intake_workbench import decide_case, preview_quote
                from products.vesper_web_chat import append_operator_quote_message
                payload = _read_json_body(self, 65536)
                if payload.get("confirmed") is not True:
                    raise ValueError("explicit operator confirmation is required")
                case_id = str(payload.get("case_id") or "").strip()
                action = str(payload.get("action") or "")
                decision = str(payload.get("decision") or "")
                live_state = state_base(ROOT)
                presence_root = live_state / "presence"
                if action == "customer_quote_review" and decision == "APPROVE":
                    bound_chat = False
                    for path in (live_state / "vesper" / "web_chat").glob("VWC-*/SESSION.json"):
                        try:
                            row = json.loads(path.read_text(encoding="utf-8"))
                        except (OSError, json.JSONDecodeError):
                            continue
                        if str(row.get("canonical_case_id") or "") == case_id:
                            bound_chat = True
                            break
                    if not bound_chat:
                        raise ValueError("quote approval requires a bound customer conversation for presentation")
                    preview_quote(ROOT, presence_root, case_id, payload.get("approved_amount_zar"), str(payload.get("evidence_note") or ""), payload.get("operator_terms") or {})
                result = decide_case(ROOT, presence_root, case_id, action=action, decision=decision, operator=operator, expected_version=str(payload.get("expected_version") or ""), evidence_note=str(payload.get("evidence_note") or ""), approved_amount_zar=payload.get("approved_amount_zar"), operator_terms=payload.get("operator_terms"))
                if result.get("quote"):
                    result["presentation"] = append_operator_quote_message(case_id, result["quote"], state_root=live_state)
                emit_event(EVENT_LOG, "business.customer_review_decided", "action", "customer_case", case_id, {"action": action, "decision": decision, "operator": operator, "receipt_sha256": result["receipt"]["receipt_sha256"], "quote_id": (result.get("quote") or {}).get("quote_id"), "authority_created": False})
                self.send_json({"status": "decided", "version": result["version"], "receipt": result["receipt"], "quote": result.get("quote"), "presentation": result.get("presentation")})
            except (OSError, RuntimeError, ValueError, TypeError, json.JSONDecodeError) as exc:
                code = HTTPStatus.CONFLICT if "stale customer case version" in str(exc) else HTTPStatus.BAD_REQUEST
                self.send_json({"error": "customer_review_blocked", "message": str(exc)}, code)
            return
        if route == "/api/business/customer-case/batch-review":
            operator = self._case_operator()
            if operator is None:
                return
            if not self._case_post_origin_ok():
                self.send_json({"error": "invalid_review_origin"}, HTTPStatus.FORBIDDEN)
                return
            try:
                from presence_core.config import state_base
                from presence_core.customer_batch_intake import review_accepted_order_batch
                payload = _read_json_body(self, 65536)
                if payload.get("confirmed") is not True:
                    raise ValueError("explicit operator confirmation is required")
                result = review_accepted_order_batch(state_base(ROOT) / "presence", str(payload.get("case_id") or ""), operator=operator, expected_version=str(payload.get("expected_version") or ""), verified_page_count=payload.get("verified_page_count"), evidence_note=str(payload.get("evidence_note") or ""))
                self.send_json({"status": "custody_reviewed", "version": result["version"], "receipt": result["receipt"]})
            except (OSError, RuntimeError, ValueError, TypeError, json.JSONDecodeError) as exc:
                code = HTTPStatus.CONFLICT if "stale customer case version" in str(exc) else HTTPStatus.BAD_REQUEST
                self.send_json({"error": "batch_review_blocked", "message": str(exc)}, code)
            return
        if route == "/api/business/vesper/quote/issue":
            self.send_json({"error": "review_action_required", "message": "Use authenticated public_intake_review and customer_quote_review actions"}, HTTPStatus.GONE)
            return
        if route == "/api/business/vesper/invoice/issue-and-return":
            operator = self._case_operator()
            if operator is None:
                return
            if not self._case_post_origin_ok():
                self.send_json({"error": "invalid_review_origin"}, HTTPStatus.FORBIDDEN)
                return
            try:
                from presence_core.config import state_base
                from presence_core.customer_cases import load_case, update_case
                from products.vesper_web_chat import _auto_issue_accepted_quote_invoice
                from commerce.invoices import load_invoice

                payload = _read_json_body(self, 65536)
                if payload.get("confirmed") is not True:
                    raise ValueError("explicit operator confirmation is required")
                case_id = str(payload.get("case_id") or "").strip()
                live_state = state_base(ROOT)
                presence_root = live_state / "presence"
                case = load_case(presence_root, case_id)
                if case is None:
                    raise ValueError("canonical accepted order case not found")
                session = None
                for path in (live_state / "vesper" / "web_chat").glob("VWC-*/SESSION.json"):
                    try:
                        row = json.loads(path.read_text(encoding="utf-8"))
                    except (OSError, json.JSONDecodeError):
                        continue
                    if row.get("canonical_case_id") == case_id:
                        session = row
                        break
                if session is None:
                    raise ValueError("accepted order has no bound customer chat")
                billing_name = str(payload.get("customer_name") or "").strip()
                if billing_name and not (case.get("commercial") or {}).get("invoice_id"):
                    case = update_case(presence_root, case, patch={"commercial": {"invoice_customer_details": {
                        "name": billing_name,
                        "email": str(payload.get("customer_email") or (session.get("contact") or {}).get("email") or "").strip(),
                        "organisation": str(payload.get("customer_organisation") or (session.get("contact") or {}).get("organisation") or "").strip(),
                        "recorded_by": operator,
                    }}}, evidence_ref=f"operator_billing_details:{case_id}")
                outcome = _auto_issue_accepted_quote_invoice(case_id, session=session, state_root=live_state)
                if outcome.get("state") != "issued_and_returned":
                    raise ValueError(f"invoice remains held: {outcome.get('state')}")
                invoice = load_invoice(ROOT, str(outcome["invoice_id"]))
                emit_event(EVENT_LOG, "vesper.invoice_issued_and_returned", "action", "customer_case", case_id,
                           {"invoice_id": invoice["invoice_id"], "quote_id": invoice.get("lineage", {}).get("quote_id"), "operator": operator, "email_sent": False})
                self.send_json({"status": "issued_and_returned", "invoice": invoice, "presentation": outcome.get("presentation")})
            except (OSError, RuntimeError, ValueError, TypeError, json.JSONDecodeError) as exc:
                self.send_json({"error": "vesper_invoice_issue_blocked", "message": str(exc)}, HTTPStatus.BAD_REQUEST)
            return
        if route == "/api/business/production/marketing-media-recovery":
            from scripts.operator_media_recovery import reconcile_run, launch_retry
            try:
                payload = _read_json_body(self, 65536)
                if payload.get("confirmed") is not True:
                    raise ValueError("Explicit operator confirmation required")
                action = str(payload.get("action") or "")
                run_id = str(payload.get("run_id") or "")
                if action == "retry":
                    result = launch_retry(run_id)
                elif action == "reconcile":
                    result = reconcile_run(run_id)
                else:
                    raise ValueError("Unknown media recovery action")
                self.send_json({"status": "accepted", "result": result})
            except (OSError, RuntimeError, ValueError) as exc:
                self.send_json({"error": "marketing_media_recovery_blocked", "message": str(exc)}, HTTPStatus.BAD_REQUEST)
            return
        if route not in {
            "/api/business/portfolio/import",
            "/api/business/production/marketing",
            "/api/business/production/evidence-run",
            "/api/business/production/factory-test",
            "/api/business/production/evidence-gate",
        }:
            super().do_POST()
            return
        try:
            payload = _read_json_body(self, 65536)
            if payload.get("confirmed") is not True:
                raise ValueError("Production actions require explicit operator confirmation")
            if route == "/api/business/portfolio/import":
                result = import_portfolio(force=True)
                emit_event(EVENT_LOG, "portfolio.runtime_imported", "info", "portfolio", "DIO-META-PORTFOLIO", {"canonical_incarnations": result.get("canonical_incarnation_count"), "candidate_incarnations_imported": 0})
            elif route == "/api/business/production/marketing":
                payload, semantic_brief = self._merge_semantic_marketing(payload)
                result = create_marketing_pack(payload)
                self._bind_semantic_receipt(result, semantic_brief)
                emit_event(
                    EVENT_LOG,
                    "production.marketing_pack_created",
                    "action",
                    "marketing_pack",
                    result["run_id"],
                    {
                        "incarnation": result["incarnation"],
                        "render_reel_requested": result["render_reel_requested"],
                        "semantic_brief_truth_class": semantic_brief.get("truth_class"),
                        "semantic_generation_mode": semantic_brief.get("generation_mode"),
                        "semantic_evidence_binding": semantic_brief.get("evidence_binding") or {},
                        "publication_authorized": False,
                        "market_demand_claimed": False,
                    },
                )
            elif route == "/api/business/production/evidence-run":
                result = stage_controlled_evidence_run(payload)
                emit_event(EVENT_LOG, "production.controlled_evidence_run_staged", "action", "product_job", result["job_id"], {"incarnation": result["incarnation"], "lane": result["lane"], "next_action": result["next_action"], "controlled": True, "authority_created": False})
            elif route == "/api/business/production/factory-test":
                result = run_factory_test(payload)
                emit_event(EVENT_LOG, "production.factory_test_ran", "info", "factory_test", result["run_id"], {"test_id": result["test_id"], "state": result["state"], "market_validation_claimed": False})
            else:
                result = run_evidence_gate(payload)
                emit_event(EVENT_LOG, "production.evidence_gate_ran", "action", "evidence_gate", result["run_id"], {"incarnation": result["incarnation"], "state": result["state"], "authority_created": False})
            self.send_json({"status": "completed", "result": result})
        except (OSError, RuntimeError, ValueError, json.JSONDecodeError) as exc:
            self.send_json({"error": "production_action_blocked", "message": str(exc)}, HTTPStatus.BAD_REQUEST)


def main() -> int:
    parser = argparse.ArgumentParser(description="Serve DIO BUSINESS with production studio")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8767)
    parser.add_argument("--market-port", type=int, default=8771)
    args = parser.parse_args()
    if args.host not in {"127.0.0.1", "localhost", "::1"}:
        raise ValueError("DIO BUSINESS must bind to localhost")
    load_secret_env(overwrite=False)
    portfolio = import_portfolio(force=False)
    server = ThreadingHTTPServer((args.host, args.port), BusinessWorkbenchHandler)
    server.market_port = args.market_port
    server.market_port = args.market_port
    print(f"DIO BUSINESS: http://{args.host}:{args.port}")
    print(f"Portfolio: {portfolio.get('canonical_incarnation_count', 0)} canonical incarnations · Production Studio ACTIVE")
    print("Semantic marketing briefs: ACTIVE · manual audience/pain entry: NOT REQUIRED")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
