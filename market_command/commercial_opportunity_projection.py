"""Read-only, fail-closed commercial-opportunity projection for DIO.

Input: a verified-offline HiveNance dossier file, source triage, and existing native
execution receipts. The projection is advisory: no sends, approvals or registrations.
"""
from __future__ import annotations
import hashlib
import json
from pathlib import Path
from typing import Any

SCHEMA = 'dio.market_command.commercial_opportunity_projection.v1'
REFUSE = 'REFUSE'
SOURCES = {
    'HOMS_LEARNING': 'deliverables/homs_learning_studio_grade_batch_20261104_V31/HOMS_LEARNING_STUDIO_GRADE_BATCH_RECEIPT.json',
    'HOMS_ASSESSMENT': 'deliverables/phase2_demo/homs/homs-1e1edf822a1e85c11170/HOMS_RUN_RECEIPT.json',
    'EVIDEX_EXECUTION': 'deliverables/phase2_demo/evidex/evidex-120d089d3bce3548e92d/EVIDEX_RUN_RECEIPT.json',
    'EVIDEX_SERVICE': 'deliverables/phase2_demo/evidex/evidex-120d089d3bce3548e92d/PHASE2_EVIDEX_RECEIPT.json',
    'DOCUMENT_STUDIO': 'deliverables/document_studio/DIO-DOC-GOLDEN-001/DOCUMENT_STUDIO_RECEIPT.json',
}
EXPECTED = {
    'TURNING_POINT_NPO': ('Evidex', 'Document Studio'),
    'TWINKL_EDUCATION': ('HOMS',),
    'CAPSCRIBE_BENCHMARK': ('HOMS',),
}

def digest_json(value: Any) -> str:
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(',', ':'), ensure_ascii=False).encode()).hexdigest()

def _within(root: Path, relative: str) -> Path:
    raw = root / relative
    if raw.is_symlink():
        raise ValueError('SYMLINK_RECEIPT_REFUSED')
    p = raw.resolve()
    if not p.is_relative_to(root.resolve()):
        raise ValueError('PATH_ESCAPE_REFUSED')
    return p

def _read_receipt(root: Path, key: str) -> dict:
    try:
        path = _within(root, SOURCES[key])
    except ValueError:
        return {'source': SOURCES[key], 'state': 'MISSING', 'digest': None}
    if not path.is_file() or path.is_symlink():
        return {'source': SOURCES[key], 'state': 'MISSING', 'digest': None}
    raw = path.read_bytes()
    if len(raw) > 10_000_000:
        return {'source': SOURCES[key], 'state': 'OVERSIZED', 'digest': hashlib.sha256(raw).hexdigest()}
    try:
        doc = json.loads(raw)
    except (ValueError, UnicodeDecodeError):
        return {'source': SOURCES[key], 'state': 'INVALID_JSON', 'digest': hashlib.sha256(raw).hexdigest()}
    if not isinstance(doc, dict):
        return {'source': SOURCES[key], 'state': 'INVALID_SHAPE', 'digest': hashlib.sha256(raw).hexdigest()}
    state = 'INSPECTED_ONLY'
    facts: dict[str, Any] = {}
    if key == 'HOMS_LEARNING':
        facts = {k: doc.get(k) for k in ('grade_count','all_grades_built','educator_review_required','classroom_release_authorized')}
        if doc.get('classroom_release_authorized') is not False:
            state = 'REQUIRES_MANUAL_REVIEW'
        else:
            state = 'DRAFT_PACKS_REVIEW_REQUIRED'
    elif key == 'HOMS_ASSESSMENT':
        facts = {'status': doc.get('status')}
        state = 'PREPARED_ONLY' if doc.get('status') == 'prepared_request_only' else 'REQUIRES_MANUAL_REVIEW'
    elif key == 'EVIDEX_EXECUTION':
        facts = {'returncode': doc.get('returncode')}
        state = 'EXECUTION_RETURNED_ZERO_UNVERIFIED' if doc.get('returncode') == 0 else 'EXECUTION_NOT_PROVED'
    elif key == 'EVIDEX_SERVICE':
        facts = {'status': doc.get('status')}
        state = 'SERVICE_LAYER_REPORTED_READY' if doc.get('status') == 'service_layer_ready' else 'REQUIRES_MANUAL_REVIEW'
    elif key == 'DOCUMENT_STUDIO':
        facts = {'status': doc.get('status')}
        state = 'LINGUISTIC_APPROVAL_OTHER_REVIEW_PENDING' if doc.get('status') == 'linguistic_approved_pending_remaining_review' else 'REQUIRES_MANUAL_REVIEW'
    return {'source': SOURCES[key], 'state': state, 'digest': hashlib.sha256(raw).hexdigest(), 'facts': facts,
            'mechanically_verified_by_projection': False, 'human_accepted_by_projection': False,
            'release_authorized_by_projection': False}

def _safe_dossiers(value: dict) -> list[dict]:
    if not isinstance(value, dict) or value.get('schema') != 'dio.hivenance.commercial_investigation.v2':
        raise ValueError('DOSSIER_SCHEMA_REFUSED')
    if value.get('release') != 'REFUSE' or value.get('external_effects') is not False:
        raise ValueError('DOSSIER_AUTHORITY_REFUSED')
    if value.get('native_integration') != 'NOT_DEPLOYED':
        raise ValueError('UNEXPECTED_NATIVE_INTEGRATION_CLAIM')
    dossiers = value.get('dossiers')
    if not isinstance(dossiers, list) or len(dossiers) != 3:
        raise ValueError('DOSSIER_COUNT_REFUSED')
    ids = [d.get('id') for d in dossiers if isinstance(d, dict)]
    if len(ids) != 3 or set(ids) != set(EXPECTED):
        raise ValueError('DOSSIER_IDS_REFUSED')
    for d in dossiers:
        mc, mt, hv = d.get('market_command') or {}, d.get('metamorphosis') or {}, d.get('hivenance') or {}
        if any((mc.get('send_permitted') is not False, mc.get('draft_permitted') is not False,
                mt.get('composition_tested') is not False, mt.get('registered_new_product') is not False,
                d.get('buyer_verified') is not False, d.get('partner_verified') is not False,
                d.get('market_demand_proved') is not False, d.get('external_effects') is not False)):
            raise ValueError('DOSSIER_CLAIM_INFLATION_REFUSED')
        if not hv.get('counter_hypothesis') or not hv.get('decisive_test'):
            raise ValueError('ADVERSARIAL_TEST_MISSING')
        if set(mt.get('candidate_products') or ()) != set(EXPECTED[d['id']]):
            raise ValueError('COMPOSITION_DRIFT_REFUSED')
        if not d.get('triage_matches') or not d.get('observed_sources'):
            raise ValueError('SOURCE_BINDING_MISSING')
    return dossiers

def _read_truth(root: Path) -> dict:
    return {key: _read_receipt(root, key) for key in SOURCES}

def _commercial_item(d: dict, proofs: dict) -> dict:
    ident = d['id']; baseline = d.get('atlas_only') or {}; hv = d['hivenance']; mt = d['metamorphosis']
    keys = {'TURNING_POINT_NPO': ('EVIDEX_EXECUTION','EVIDEX_SERVICE','DOCUMENT_STUDIO'),
            'TWINKL_EDUCATION': ('HOMS_ASSESSMENT','HOMS_LEARNING'),
            'CAPSCRIBE_BENCHMARK': ('HOMS_ASSESSMENT','HOMS_LEARNING')}[ident]
    evidence = {k: proofs[k] for k in keys}
    # A proposed different test is not verified commercial incremental value.
    return {'id': ident, 'organisation': d['name'], 'relationship_research_role': d['commercial_role'],
        'sources': d['observed_sources'], 'triage_matches': d['triage_matches'],
        'atlas_baseline': {'products': baseline.get('candidate_products'), 'next_action': baseline.get('next_action')},
        'hivenance': {'hypothesis': hv['hypothesis'], 'counter_hypothesis': hv['counter_hypothesis'],
                     'decisive_test': hv['decisive_test'], 'test_type': hv.get('test_type'),
                     'incremental_value': 'NOT_OUTCOME_VERIFIED'},
        'metamorphosis': {'proposed_products': mt['candidate_products'], 'integration_verified': False,
                         'new_product_registered': False},
        'capability_proof': evidence, 'next_action': hv.get('next_action') or 'RESEARCH',
        'commercial_priority': 'RESEARCH_ONLY', 'qualified_lead': False, 'partner_confirmed': False,
        'campaign_approved': False, 'creative_direction': 'NOT_AUTHORISED',
        'channel_publication_authorized': False, 'contact_authorized': False,
        'requires_operator_review': True, 'external_release': REFUSE}

def build_projection(root: Path, dossier: dict, *, triage: dict | None = None) -> dict:
    root = Path(root).resolve()
    ds = _safe_dossiers(dossier)
    if triage is not None:
        if not isinstance(triage, dict) or triage.get('external_release') != 'REFUSE' or triage.get('verified_leads') != 0:
            raise ValueError('TRIAGE_TRUTH_REFUSED')
        # Dossier must be demonstrably derived from the supplied triage file.
        if digest_json(triage) != dossier.get('input_triage_digest'):
            raise ValueError('TRIAGE_DIGEST_MISMATCH')
    proofs = _read_truth(root)
    items = [_commercial_item(d, proofs) for d in ds]
    report = {'schema': SCHEMA, 'source_dossier_sha256': digest_json(dossier),
              'source_triage_sha256': dossier.get('input_triage_digest'),
              'source_repository': str(root), 'items': items,
              'organ_views': {
                  'sensorium': {'source_records_used': sum(len(x['triage_matches']) for x in items), 'new_public_observations_claimed': 0},
                  'atlas': {'domain_matches': len(items), 'qualified_buyers': 0},
                  'hivenance': {'different_test_types': len(set(x['hivenance']['test_type'] for x in items)), 'outcome_value_verified': 0},
                  'goldeneye': {'ranked_sales_leads': 0, 'priority_mode': 'OPERATOR_RESEARCH_NOT_SALES'},
                  'metamorphosis': {'proposed_compositions': sum(len(x['metamorphosis']['proposed_products']) > 1 for x in items), 'verified_compositions': 0},
                  'market_command': {'action_plane': 'UNMODIFIED', 'approval_required': True},
                  'nichefoundry': {'creative_briefs_authorized': 0, 'publication_authorized': False},
                  'vesper': {'operator_read_only': True, 'claims_restricted_to_evidence': True},
              }, 'verified_leads': 0, 'confirmed_partners': 0, 'external_effects': False,
              'release': REFUSE}
    report['sha256'] = digest_json(report)
    return report

def render_markdown(value: dict) -> str:
    lines = ['# DIO Commercial Opportunity Review', '',
             'Research-only projection. No contacts, publication, investment claims or approvals.', '']
    for item in value['items']:
        lines.extend([f"## {item['organisation']} · {item['relationship_research_role']}",
          f"- ATLAS: {', '.join(item['atlas_baseline']['products'] or [])}",
          f"- HiveNance: {item['hivenance']['hypothesis']}",
          f"- Challenge: {item['hivenance']['counter_hypothesis']}",
          f"- Decisive test: {item['hivenance']['decisive_test']}",
          '- Proof states: ' + '; '.join(k+'='+p['state'] for k,p in item['capability_proof'].items()),
          '- Metamorphosis integration: UNVERIFIED', '- GoldenEye: RESEARCH_ONLY',
          '- NicheFoundry creative production: NOT AUTHORISED', '- Market Command: operator review required', ''])
    lines.append('EXTERNAL RELEASE: REFUSE')
    return '\n'.join(lines) + '\n'
