"""Explicit customer packet contracts over DIO's registered 68-offer portfolio."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any, Mapping

ROOT = Path(__file__).resolve().parents[1]
READINESS = {'Corporate Readiness', 'Finance Readiness', 'Finance Readiness Studio', 'POPIA Readiness', 'InvestorProof', 'EntrepreneurProof'}
REPORTS = {'Report & Pitch Studio', 'Article Publication', 'Article Publication Studio'}
CORRESPONDENCE = {'Professional Correspondence', 'Professional Correspondence Studio'}
DOCUMENT_SERVICES = {'Document Studio Edit': 'technical_edit', 'Document Studio Localize': 'translation'}
ACCESSIBLE_PUBLISH = {'Accessible Publish'}
AGENT_AUTHORITY = {'Agent Authority'}
CAMPAIGN_LAB = {'Campaign Lab'}
CHANGE_PROOF = {'ChangeProof'}
CONTRACT_PROOF = {'ContractProof'}
OBLIGATION_FAMILY_CUSTOMER = {'GrantProof', 'PermitProof', 'PolicyProof', 'TenderProof'}
NATIVE_PACKET_CUSTOMER = {'DIO AI Assurance', 'DIO RegOps', 'DossierOps', 'Offer Lab', 'Site Studio', 'Vesper Desk', 'Market Radar', 'Opportunity Foundry', 'CPDProof', 'PromotionProof', 'Sophia Integrity', 'Sophia Research', 'Sophia Review', 'Sophia Supervisor', 'Sophia Tutor'}
ACCREDITATION = {'HOMS Accreditation'}
HOMS_CURRICULUM = {'HOMS Curriculum'}
HOMS_LEARNING_STUDIO = {'HOMS Learning Studio'}
HOMS_EXAM = {'HOMS Exam'}
HOMS_MODERATE = {'HOMS Moderate'}
HOMS_ASSESS = {'HOMS Assess'}
DOCUMENT_STUDIO_PUBLISH = {'Document Studio Publish'}
EVIDENCE_STUDIO_PILOTS = frozenset({
    'AuditProof', 'QualityProof', 'VendorProof', 'AssuranceRoom', 'CertificationProof',
    'DiligenceRoom', 'DonorProof', 'ImpactProof', 'ProgrammeProof',
})


def _finish_evidence_pilot(product_name: str, packet: Mapping[str, Any], out: Path, receipt: dict[str, Any]) -> dict[str, Any]:
    """Bind the original customer artifacts to a real held Production Studio finish."""
    from presence_core.shared_production_finish import render_held_artifacts_for_review

    declared = receipt.get('outputs') or []
    if not isinstance(declared, list) or not declared:
        raise ValueError('customer evidence package has no declared rendered outputs')
    checked_outputs = []
    for row in declared:
        relative = Path(str(row.get('path') or ''))
        if relative.is_absolute() or '..' in relative.parts:
            raise ValueError('unsafe customer evidence output path')
        file = (out / relative).resolve()
        if not file.is_relative_to(out) or not file.is_file():
            raise ValueError('customer evidence output missing or outside job directory')
        actual = hashlib.sha256(file.read_bytes()).hexdigest()
        if actual != row.get('sha256'):
            raise ValueError('customer evidence output hash mismatch')
        checked_outputs.append({'path': str(relative), 'sha256': actual})

    native_paths = [out / 'REVIEW_CONTENT.json', out / 'CUSTOMER_PACKAGE_RECEIPT.json']
    native_artifacts = []
    for file in native_paths:
        if not file.is_file():
            raise ValueError(f'customer evidence source missing: {file.name}')
        native_artifacts.append({
            'artifact_id': 'CUSTOMER-' + file.stem,
            'kind': 'held_customer_evidence',
            'file_name': file.name,
            'path': str(file),
            'sha256': hashlib.sha256(file.read_bytes()).hexdigest(),
            'release_state': 'HELD',
        })

    packet_sha = hashlib.sha256(json.dumps(packet, sort_keys=True, ensure_ascii=False, separators=(',', ':')).encode()).hexdigest()
    shared = render_held_artifacts_for_review(
        state_root=out / 'shared_production_finish',
        case_id=str(receipt.get('case_id') or ''),
        source_sha256=packet_sha,
        product_name=product_name,
        artifacts=native_artifacts,
    )
    if [row.get('organ') for row in shared.get('organ_steps') or []] != ['format_core', 'production_studio'] or any(row.get('state') != 'PASS' for row in shared['organ_steps']):
        raise ValueError('shared evidence studio finishing did not verify both required organs')
    proof = {
        'schema': 'dio.customer_evidence_shared_finish.v1',
        'product_name': product_name,
        'source_packet_sha256': packet_sha,
        'customer_outputs': checked_outputs,
        'production_studio': shared,
        'human_review_required': True,
        'release_authorized': False,
        'external_effects': False,
        'commercial_validation': 'UNPROVED',
    }
    (out / 'CUSTOMER_SHARED_FINISH_RECEIPT.json').write_text(json.dumps(proof, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
    return shared


def customer_product_catalog() -> list[dict[str, Any]]:
    from presence_core.product_binding_registry import build_phase8_binding_registry
    routes = json.loads((ROOT / 'config/professional_evidence_portfolio/v1/routes.json').read_text())['routes']
    result = []
    for binding in build_phase8_binding_registry(ROOT)['bindings']:
        name = binding['product_name']
        native = routes.get(name, {})
        contract = ''
        if name == 'Contract Desk': contract = 'source_contract'
        elif name in READINESS: contract = 'requirements_and_evidence'
        elif name in REPORTS: contract = 'source_report_and_pitch'
        elif name in CORRESPONDENCE: contract = 'source_correspondence'
        elif name == 'FundingFinder': contract = 'applicant_and_official_opportunities'
        elif name == 'Launch Studio': contract = 'source_offer_and_owned_brand_asset'
        elif name == 'Evidex EvidenceOps': contract = 'source_evidence_records'
        elif name == 'VAMP Performance': contract = 'source_objectives_review_period_and_consents'
        elif name in DOCUMENT_SERVICES: contract = 'document_studio_request'
        elif name in ACCESSIBLE_PUBLISH: contract = 'accessibility_publication_request'
        elif name in AGENT_AUTHORITY: contract = 'agent_authority_assessment'
        elif name in CAMPAIGN_LAB: contract = 'source_anchored_campaign_brief'
        elif name in CHANGE_PROOF: contract = 'model_change_assessment'
        elif name in CONTRACT_PROOF: contract = 'source_contract_and_evidence'
        elif name in OBLIGATION_FAMILY_CUSTOMER: contract = 'source_instrument_and_mapped_evidence_review'
        elif name in NATIVE_PACKET_CUSTOMER: contract = 'manifest_bound_native_customer_packet'
        elif name in ACCREDITATION: contract = 'accreditation_framework_and_source_mapped_evidence'
        elif name in HOMS_CURRICULUM: contract = 'customer_plan_and_official_caps_source_or_randomized_grade_exam_spine'
        elif name in HOMS_LEARNING_STUDIO: contract = 'randomized_grade_exam_memo_and_caps_spine'
        elif name in HOMS_EXAM: contract = 'randomized_grade_draft_exam_and_memo'
        elif name in HOMS_MODERATE: contract = 'randomized_grade_exam_memo_consistency_review'
        elif name in HOMS_ASSESS: contract = 'manifest_bound_learner_submissions_local_marking_review'
        elif name in DOCUMENT_STUDIO_PUBLISH: contract = 'approved_manuscript_format_only_publication_package'
        elif native.get('route') in {'evidence_profile', 'high_risk_profile', 'education_research_profile'}:
            contract = 'requirements_and_evidence_profile'
        result.append({'product_name': name, 'customer_packet_contract': contract or None,
                       'customer_packet_execution_available': bool(contract), 'existing_route': native.get('route'),
                       'existing_journey_route': binding['fulfilment_profile']['route_id'],
                       'quality_state': 'REVIEW_REQUIRED' if contract else 'USE_EXISTING_NATIVE_PROTOCOL',
                       'commercial_validation': 'UNPROVED', 'release_authorized': False})
    return result


def _document(name: str, packet: Mapping[str, Any], out: Path) -> dict[str, Any]:
    from adapters.document_studio.pipeline import run_document_studio
    request = dict(packet)
    request['service'] = DOCUMENT_SERVICES[name]
    source = Path(str(request.get('document_path') or '')).resolve()
    if not source.is_file(): raise ValueError('document_path must identify the supplied customer document')
    actual_hash = hashlib.sha256(source.read_bytes()).hexdigest()
    if request.get('source_sha256') and request['source_sha256'] != actual_hash:
        raise ValueError('customer document source hash mismatch')
    request['source_sha256'] = actual_hash
    request['document_path'] = str(source)
    request.setdefault('provider', 'ollama')
    if name == 'Document Studio Localize':
        request.setdefault('target_language', 'Afrikaans')
        request.setdefault('translation_engine', 'lingua')
        request.setdefault('lingua_translation_backend', 'marian_local')
        request.setdefault('lingua_terminology_profile', 'professional_af_v1')
        request.setdefault('automated_language_critic', False)
        request.setdefault('remote_processing_approved', False)
    out.mkdir(parents=True, exist_ok=True, mode=0o700)
    request_path = out / 'CUSTOMER_DOCUMENT_REQUEST.json'
    request_path.write_text(json.dumps(request, indent=2, ensure_ascii=False) + '\n')
    job = run_document_studio(request, request_path, out / 'document_studio')
    return json.loads((job / 'DOCUMENT_STUDIO_RECEIPT.json').read_text())


def run_customer_product(product_name: str, packet: Mapping[str, Any], output_dir: str | Path, *, render_pdf: bool = True, ostium_evidence_capture: bool = False, ostium_quality_inspection: bool = False) -> dict[str, Any]:
    """Prepare a local job from caller-supplied sources without fixture fallback.

    Caller attestation permits local processing only. It grants no professional
    conclusion, publication, send, payment or external release authority.
    """
    row = next((r for r in customer_product_catalog() if r['product_name'] == product_name), None)
    if row is None: raise ValueError(f'unknown product: {product_name}')
    if packet.get('owner_authorized') is not True:
        raise ValueError('owner_authorized=true must explicitly authorize source processing')
    if not row['customer_packet_execution_available']:
        raise NotImplementedError(f'{product_name} has no customer packet contract in this entry point; use its existing native protocol')
    out = Path(output_dir).resolve()
    if out.exists() and (not out.is_dir() or any(out.iterdir())):
        raise ValueError('customer output directory must be empty')
    if product_name == 'Contract Desk':
        from products.customer_specialist_pathways import build_contract_desk_package
        receipt = build_contract_desk_package(packet, out, render_pdf=render_pdf)
    elif product_name in ACCREDITATION:
        from products.customer_specialist_pathways import build_accreditation_customer_package
        receipt = build_accreditation_customer_package(packet, out, render_pdf=render_pdf)
    elif product_name in HOMS_CURRICULUM:
        if packet.get('randomized_exam_spine') is True:
            from products.homs_curriculum_grade_spine import build_homs_curriculum_grade_spine_package
            receipt = build_homs_curriculum_grade_spine_package(packet, out)
        else:
            from products.homs_curriculum_customer import build_homs_curriculum_customer_package
            receipt = build_homs_curriculum_customer_package(packet, out)
    elif product_name in HOMS_LEARNING_STUDIO:
        from products.homs_learning_studio_customer import build_homs_learning_studio_customer_package
        receipt = build_homs_learning_studio_customer_package(packet, out)
    elif product_name in HOMS_EXAM:
        from products.homs_exam_customer import build_homs_exam_customer_package
        receipt = build_homs_exam_customer_package(packet, out)
    elif product_name in HOMS_MODERATE:
        from products.homs_moderate_customer import build_homs_moderate_customer_package
        receipt = build_homs_moderate_customer_package(packet, out)
    elif product_name in HOMS_ASSESS:
        from products.homs_assess_customer import build_homs_assess_customer_package
        receipt = build_homs_assess_customer_package(packet, out)
    elif product_name in DOCUMENT_STUDIO_PUBLISH:
        from products.document_studio_publish import build_publication_package
        receipt = build_publication_package(packet, out)
    elif product_name in READINESS:
        from products.customer_specialist_pathways import build_readiness_package
        receipt = build_readiness_package(product_name, packet, out, render_pdf=render_pdf)
    elif product_name in REPORTS:
        from products.report_pitch_pipeline import build_report_pitch_package
        receipt = build_report_pitch_package(packet, out, render_pdf=render_pdf)
    elif product_name in CORRESPONDENCE:
        from products.customer_specialist_pathways import build_correspondence_package
        receipt = build_correspondence_package(packet, out, render_pdf=render_pdf)
    elif product_name == 'FundingFinder':
        from products.funding_finder_pipeline import build_funding_shortlist
        fetch_public = packet.get('fetch_public', False)
        if not isinstance(fetch_public, bool):
            raise ValueError('fetch_public must be an explicit boolean')
        receipt = build_funding_shortlist(packet, out, as_of=packet.get('as_of'), fetch_public=fetch_public, render_pdf=render_pdf)
    elif product_name == 'Launch Studio':
        from products.customer_launch_pipeline import build_customer_launch_package
        receipt = build_customer_launch_package(packet, out, render_media=False)
    elif product_name == 'Evidex EvidenceOps':
        from products.customer_specialist_pathways import build_evidex_customer_package
        receipt = build_evidex_customer_package(packet, out, render_pdf=render_pdf)
    elif product_name == 'VAMP Performance':
        from products.customer_specialist_pathways import build_vamp_customer_package
        receipt = build_vamp_customer_package(packet, out, render_pdf=render_pdf)
    elif product_name in DOCUMENT_SERVICES:
        receipt = _document(product_name, packet, out)
    elif product_name in ACCESSIBLE_PUBLISH:
        from products.accessible_publish import build_accessible_publish_package
        receipt = build_accessible_publish_package(packet, out)
    elif product_name in AGENT_AUTHORITY:
        from products.agent_authority_customer import build_agent_authority_package
        receipt = build_agent_authority_package(packet, out)
    elif product_name in CAMPAIGN_LAB:
        from products.customer_campaign_lab import build_campaign_lab_package
        receipt = build_campaign_lab_package(packet, out)
    elif product_name in CHANGE_PROOF:
        from products.ai_trust.customer_runner import run_customer_ai_trust_product
        receipt = run_customer_ai_trust_product(product_name, packet, out)
    elif product_name in CONTRACT_PROOF:
        from products.contractproof.customer_runner import run_customer_contractproof
        receipt = run_customer_contractproof(packet, out)
    elif product_name in OBLIGATION_FAMILY_CUSTOMER:
        from products.obligationfamily.customer_runner import build_obligation_family_customer_package
        receipt = build_obligation_family_customer_package(product_name, packet, out)
    elif product_name in NATIVE_PACKET_CUSTOMER:
        from products.native_customer_runner import run_native_customer_packet
        receipt = run_native_customer_packet(product_name, packet, out)
    else:
        from products.customer_specialist_pathways import build_evidence_review_package
        receipt = build_evidence_review_package(product_name, packet, out, render_pdf=render_pdf)
    shared_finish = _finish_evidence_pilot(product_name, packet, out, receipt) if product_name in EVIDENCE_STUDIO_PILOTS else None
    inventory = [{'path': str(p.relative_to(out)), 'bytes': p.stat().st_size, 'sha256': hashlib.sha256(p.read_bytes()).hexdigest()}
                 for p in sorted(out.rglob('*')) if p.is_file()]
    if ostium_quality_inspection and not ostium_evidence_capture:
        raise ValueError('OSTIUM inspection requires evidence capture')
    ostium_inspection = None
    ostium_capture = None
    if ostium_evidence_capture:
        from presence_core.ostium_quality_hook import capture_product_evidence
        packet_hash = hashlib.sha256(
            json.dumps(packet, sort_keys=True, ensure_ascii=False,
                       separators=(',', ':')).encode()
        ).hexdigest()
        ostium_capture = capture_product_evidence(
            product_name=product_name,
            output_dir=out,
            packet_sha256=packet_hash,
            product_receipt=receipt,
            inventory=inventory,
        )
        evidence_file = out / ostium_capture['path']
        inventory.append({
            'path': evidence_file.name,
            'bytes': evidence_file.stat().st_size,
            'sha256': hashlib.sha256(evidence_file.read_bytes()).hexdigest(),
        })
    if ostium_quality_inspection:
        from presence_core.ostium_quality_inspection import inspect_customer_evidence
        ostium_inspection = inspect_customer_evidence(out)
        inspection_file = out / ostium_inspection['path']
        inventory.append({
            'path': inspection_file.name,
            'bytes': inspection_file.stat().st_size,
            'sha256': hashlib.sha256(inspection_file.read_bytes()).hexdigest(),
        })
    result = {'schema': 'dio.customer_product_execution.v1', 'requested_product': product_name,
              'customer_packet_contract': row['customer_packet_contract'], 'output_dir': str(out),
              'customer_packet_sha256': hashlib.sha256(json.dumps(packet, sort_keys=True, ensure_ascii=False, separators=(',', ':')).encode()).hexdigest(),
              'receipt': receipt, 'artifacts': inventory, 'human_review_required': True,
              'commercial_validation': 'UNPROVED', 'release_authorized': False, 'external_effects': False}
    if shared_finish is not None:
        result['shared_production_finish'] = shared_finish
    if ostium_capture is not None:
        result['ostium_evidence_capture'] = ostium_capture
    if ostium_inspection is not None:
        result['ostium_quality_inspection'] = ostium_inspection
    (out / 'CUSTOMER_EXECUTION_RECEIPT.json').write_text(json.dumps(result, indent=2, ensure_ascii=False) + '\n')
    return result
