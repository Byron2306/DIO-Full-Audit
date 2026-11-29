"""Read-only commercial research interpretations. Never creates customer or campaign authority."""
from __future__ import annotations
from copy import deepcopy

ALLOWED_ROLES = {
    'COMPLEMENTARY_PROVIDER_RESEARCH': ('SERVICE_COMPLEMENTARITY', 'PARTNER_WORKFLOW_DEMONSTRATION_RESEARCH', 'Compare a consented anonymised workflow with native capability receipts.'),
    'PARTNERSHIP_AND_COMPETITIVE_RESEARCH': ('DIFFERENTIATION', 'SOURCE_CITED_PARTNERSHIP_MATRIX_RESEARCH', 'Establish verified HOMS differentiation before evaluating partnership eligibility.'),
    'DIRECT_COMPETITIVE_RESEARCH': ('COMPETITIVE_BENCHMARK', 'INTERNAL_FEATURE_BENCHMARK_RESEARCH', 'Compare demonstrated HOMS functionality against the provider’s public claims.'),
}


def interpret(data: dict) -> dict:
    """Accept ONLY a previously verified client projection, preserve original fields.

    Caller MUST invoke commercial_opportunity_read.load_projection before this function.
    This defensive check prevents treating caller-supplied JSON as verified evidence.
    """
    if data.get('release') != 'REFUSE' or data.get('external_effects') is not False:
        raise ValueError('RESEARCH_AUTHORITY_REFUSED')
    if not isinstance(data.get('items'), list) or not isinstance(data.get('sha256'), str) or len(data['sha256']) != 64:
        raise ValueError('UNVERIFIED_RESEARCH_ENVELOPE')
    out = deepcopy(data)
    for item in out['items']:
        if any(item.get(k) is not False for k in ('qualified_lead','partner_confirmed')) or item.get('external_release') != 'REFUSE':
            raise ValueError('ITEM_AUTHORITY_REFUSED')
        role = item.get('relationship_research_role')
        if role not in ALLOWED_ROLES:
            raise ValueError('UNKNOWN_COMMERCIAL_ROLE')
        test_family, treatment, research_goal = ALLOWED_ROLES[role]
        proofs = item.get('capability_proof') or {}
        if not isinstance(proofs, dict) or not proofs:
            raise ValueError('NO_NATIVE_PROOF_CONTEXT')
        blockers = []
        for name, proof in sorted(proofs.items()):
            if not isinstance(proof, dict):
                raise ValueError('INVALID_PROOF_RECORD')
            if proof.get('human_accepted_by_projection') is not True:
                blockers.append(f'{name}: human acceptance not established')
            if proof.get('mechanically_verified_by_projection') is not True:
                blockers.append(f'{name}: mechanical verification not established by projection')
        mt = item.get('metamorphosis') or {}
        if mt.get('integration_verified') is not False:
            raise ValueError('COMPOSITION_TRUTH_REFUSED')
        if len(mt.get('proposed_products') or []) > 1:
            blockers.append('Cross-capability integration not verified')
        sources = item.get('sources') or []
        source_count = len({s.get('url') for s in sources if isinstance(s, dict) and isinstance(s.get('url'), str)})
        if source_count == 0:
            blockers.append('No public source references')
        hv = item.get('hivenance') or {}
        if not hv.get('counter_hypothesis') or not hv.get('decisive_test'):
            raise ValueError('UNFALSIFIABLE_HIVENANCE')
        # Transparent research sequencing, NOT lead quality or buying probability.
        # Benchmark tests first when the underlying product claim is still unverified,
        # service-boundary work next, large-provider partnership comparison thereafter.
        urgency = {'DIRECT_COMPETITIVE_RESEARCH': 3, 'COMPLEMENTARY_PROVIDER_RESEARCH': 2,
                   'PARTNERSHIP_AND_COMPETITIVE_RESEARCH': 1}[role]
        item['commercial_decision_v3'] = {
            'research_focus': test_family,
            'goldeneye': {
                'priority_basis': 'RESEARCH_TEST_SEQUENCE_NOT_SALES_RANK',
                'sequence_weight': urgency,
                'source_count': source_count,
                'blocker_count': len(blockers),
                'rationale': 'Prioritises resolving product-proof and competitive uncertainty; no buyer likelihood or market demand inferred.',
            },
            'hivenance': {
                'decision': 'RUN_BOUNDED_RESEARCH_TEST',
                'atlas_only_next_action': (item.get('atlas_baseline') or {}).get('next_action') or 'UNKNOWN',
                'incremental_value': 'DISTINCT_TEST_PROPOSED_OUTCOME_UNVERIFIED',
                'falsifier': hv['counter_hypothesis'],
                'test': hv['decisive_test'],
            },
            'nichefoundry': {
                'suggested_treatment': treatment,
                'production_authorized': False,
                'public_campaign_authorized': False,
                'research_goal': research_goal,
            },
            'metamorphosis': {'proposed_only': True, 'integration_verified': False},
            'vesper': {'briefing_state': 'READ_ONLY_OPERATOR_RESEARCH', 'next_message': research_goal},
            'blockers': blockers,
            'operator_action': 'REVIEW_TEST_EVIDENCE',
            'outreach_authorized': False,
            'release': 'REFUSE',
        }
    out['items'].sort(key=lambda row: (-row['commercial_decision_v3']['goldeneye']['sequence_weight'], row['id']))
    out['decision_layer_v3'] = {
        'state': 'RESEARCH_ONLY', 'basis': 'TRANSPARENT_TEST_SEQUENCE',
        'ranked_sales_leads': 0, 'authorized_creative_briefs': 0,
        'outreach_authorized': False, 'publication_authorized': False,
        'original_projection_sha256': data['sha256'],
    }
    return out
