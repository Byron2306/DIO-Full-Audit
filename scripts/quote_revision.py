"""DIO pre-acceptance quote revision, standalone operator CLI.

No mutation unless --approve and exact original quote ID+SHA are supplied.
Existing customer cases and the published quote are not altered during preview.
"""
from __future__ import annotations

import argparse
import json
import hashlib
from copy import deepcopy
from datetime import datetime, timezone, date
from pathlib import Path

CASE_ID = 'CASE-A56C7E333A10E7A2F1B2'
OLD_QUOTE_ID = 'QUOTE-46E034F8665FDE1C6760'


def digest(obj):
    return hashlib.sha256(json.dumps(obj, sort_keys=True, separators=(',', ':'), ensure_ascii=True).encode()).hexdigest()


def stamped():
    return datetime.now(timezone.utc).isoformat()


def build_revision(case, proposal, *, operator, conditional_schedule_approved, revision_at):
    commercial = case.get('commercial') or {}
    result = commercial.get('quote_result') or {}
    old = result.get('quote') or {}
    if case.get('stage') != 'QUOTE_READY' or result.get('decision') != 'ALLOW_PRESENTATION':
        raise ValueError('REFUSE: issued QUOTE_READY state required')
    if (commercial.get('customer_acceptance') or {}).get('accepted_at') or case.get('final_order'):
        raise ValueError('REFUSE: customer already accepted or final order exists')
    if old.get('quote_id') != OLD_QUOTE_ID or old.get('presentation_authority') is not True:
        raise ValueError('REFUSE: unexpected active quote')
    old_sha = old.get('quote_truth_sha256')
    if not old_sha or digest({k: v for k, v in old.items() if k != 'quote_truth_sha256'}) != old_sha:
        raise ValueError('REFUSE: original quote hash mismatch')
    if digest({k: v for k, v in result.items() if k != 'quote_result_sha256'}) != result.get('quote_result_sha256'):
        raise ValueError('REFUSE: quote result hash mismatch')
    if proposal.get('case_id') != CASE_ID or proposal.get('supersedes_quote_id') != OLD_QUOTE_ID:
        raise ValueError('REFUSE: wrong proposal lineage')
    if proposal.get('status') != 'PROPOSAL_ONLY_NOT_APPROVED':
        raise ValueError('REFUSE: unexpected proposal state')
    amount = proposal.get('amount')
    if type(amount) is not int or amount != old.get('amount') or amount != 1800 or proposal.get('currency') != 'ZAR':
        raise ValueError('REFUSE: price or currency altered')
    if proposal.get('document_count') != 12 or proposal.get('maximum_total_pages') != 180:
        raise ValueError('REFUSE: scope bounds changed')
    for field in ('included_services', 'exclusions', 'assumptions'):
        items = proposal.get(field)
        if not isinstance(items, list) or not items or not all(isinstance(i, str) and i.strip() for i in items):
            raise ValueError('REFUSE: incomplete '+field)
    if not conditional_schedule_approved or not operator.strip():
        raise ValueError('REFUSE: named operator and verified delivery commitment required')
    if not str(proposal.get('delivery_schedule') or '').strip():
        raise ValueError('REFUSE: delivery schedule missing')
    if proposal.get('delivery_schedule_basis') != 'conditional_after_source_assessment':
        raise ValueError('REFUSE: conditional schedule basis required')
    schedule = str(proposal.get('delivery_schedule') or '')
    if schedule != 'Delivery date to be confirmed after receipt, security clearance and assessment of all 12 editable source DOCX documents, up to 180 pages. Production begins only after customer acceptance and required operational approvals.':
        raise ValueError('REFUSE: unapproved delivery wording')
    payment_days = proposal.get('payment_terms_days')
    if type(payment_days) is not int or not 1 <= payment_days <= 90:
        raise ValueError('REFUSE: payment terms invalid')
    if str(old.get('valid_until') or '') <= date.today().isoformat():
        raise ValueError('REFUSE: quote validity elapsed')

    scope_summary = (old.get('scope_summary') or '').strip()
    if not scope_summary:
        raise ValueError('REFUSE: signed original lacks scope summary')
    terms = {
        'scope_summary': scope_summary,
        'included_services': deepcopy(proposal['included_services']),
        'exclusions': deepcopy(proposal['exclusions']),
        'assumptions': deepcopy(proposal['assumptions']),
        'delivery_schedule': proposal['delivery_schedule'].strip(),
        'valid_until': old['valid_until'],
        'payment_terms_days': payment_days,
    }
    # Preserve pricing-band and quantity evidence from the original
    # operator approval, while creating a distinct revision decision.
    previous_approval = deepcopy(old.get('operator_approval') or {})
    approval = deepcopy(previous_approval)
    approval.pop('approval_sha256', None)
    approval.update({
        'schema': 'dio.operator_quote_revision_approval.v1',
        'operator': operator.strip(),
        'approved_by': operator.strip(),
        'approved_at': revision_at,
        'case_id': CASE_ID,
        'supersedes_quote_id': old['quote_id'],
        'supersedes_quote_sha256': old_sha,
        'prior_approval_sha256': previous_approval.get('approval_sha256'),
        'amount_zar': amount,
        'approved_amount_zar': amount,
        'operator_terms_sha256': digest(terms),
        'delivery_commitment_verified': False,
        'conditional_schedule_terms_verified': True,
        'delivery_schedule_basis': 'conditional_after_source_assessment',
        'evidence_ref': 'quote_revision:' + digest({
            'case_id': CASE_ID,
            'supersedes_quote_sha256': old_sha,
            'terms_sha256': digest(terms),
            'operator': operator.strip(),
            'approved_at': revision_at,
        }),
    })
    approval['approval_sha256'] = digest(approval)
    new = deepcopy(old)
    new.update(terms)
    new.update({
        'supersedes_quote_id': old['quote_id'],
        'supersedes_quote_sha256': old_sha,
        'revision_number': 2 + len(commercial.get('quote_history') or []),
        'revision_approved_at': revision_at,
        'operator_approval': approval,
        'presentation_authority': True,
        'invoice_issue_authority': False,
        'external_send_authority': False,
        'payment_collection_authority': False,
        'fulfilment_authority_created': False,
        'release_authority_created': False,
        'authority_created': False,
        'external_effects': False,
    })
    new.pop('quote_truth_sha256', None)
    new.pop('quote_id', None)
    # New ID includes revised terms AND approval. Original ID cannot be reused.
    new['quote_id'] = 'QUOTE-' + digest(new)[:20].upper()
    new['quote_truth_sha256'] = digest(new)
    if new['quote_id'] == old['quote_id'] or new['quote_truth_sha256'] == old_sha:
        raise ValueError('REFUSE: revision collision')

    revised_result = deepcopy(result)
    revised_result.update({
        'reason': 'operator_quote_revision_approved',
        'quote': new,
        'operator_approval': approval,
        'supersedes_quote_id': old['quote_id'],
        'authority_created': False,
        'external_effects': False,
    })
    revised_result.pop('quote_result_sha256', None)
    revised_result['quote_result_sha256'] = digest(revised_result)

    old_history = {
        'schema': 'dio.quote_supersession_history.v1',
        'superseded_quote': deepcopy(old),
        'superseded_quote_result_sha256': result['quote_result_sha256'],
        'replacement_quote_id': new['quote_id'],
        'replacement_quote_sha256': new['quote_truth_sha256'],
        'superseded_at': revision_at,
        'operator_approval_sha256': approval['approval_sha256'],
    }
    old_history['history_sha256'] = digest(old_history)
    updated = deepcopy(case)
    c = updated.setdefault('commercial', {})
    c['quote_history'] = [*(c.get('quote_history') or []), old_history]
    c['quote_result'] = revised_result
    c['quote_id'] = new['quote_id']
    c['operator_quote_approval'] = approval
    c['quote_state'] = 'ready_for_presentation'
    c['quote_issue_authority'] = True
    c['amount'] = amount
    c['operator_review_required'] = False
    updated['last_operator_action_at'] = revision_at
    updated['updated_at'] = revision_at
    updated['authority_created'] = False
    receipt = {
        'schema': 'dio.business.operator_quote_revision_receipt.v1',
        'case_id': CASE_ID,
        'action': 'customer_quote_revision',
        'decision': 'APPROVE',
        'operator': operator.strip(),
        'supersedes_quote_id': old['quote_id'],
        'replacement_quote_id': new['quote_id'],
        'replacement_quote_sha256': new['quote_truth_sha256'],
        'approved_at': revision_at,
        'authority_created': False,
    }
    receipt['receipt_sha256'] = digest(receipt)
    updated['review_receipts'] = [*(updated.get('review_receipts') or []), receipt]
    return updated, new, receipt


def load_inputs(repo):
    from presence_core.config import state_base
    from presence_core.customer_cases import load_case
    case = load_case(state_base(repo) / 'presence', CASE_ID)
    if case is None:
        raise ValueError('canonical case not found')
    proposal_path = repo / 'state/operator_production/quote_revisions' / (CASE_ID + '_revision_proposal.json')
    proposal = json.loads(proposal_path.read_text())
    return case, proposal


def main():
    parser = argparse.ArgumentParser(description='Controlled DIO pre-acceptance quote revision')
    parser.add_argument('--repo', type=Path, default=Path.cwd())
    parser.add_argument('--operator', default='byron')
    parser.add_argument('--verify-delivery', action='store_true', help='Operator confirms 5-business-day commitment is achievable')
    parser.add_argument('--approve', action='store_true', help='PERFORMS CANONICAL QUOTE REPLACEMENT')
    parser.add_argument('--expected-original-sha256', default='')
    args = parser.parse_args()
    repo = args.repo.resolve()
    import sys
    sys.path.insert(0, str(repo))
    from presence_core.config import state_base
    from presence_core.customer_cases import load_case, _case_path
    from presence_core.state import file_lock, write_json
    state = state_base(repo) / 'presence'
    lock_path = state / 'customer_cases' / 'CASE_WRITE.lock'

    if args.approve and (not args.verify_delivery or len(args.expected_original_sha256) != 64):
        parser.error('--approve requires --verify-delivery and --expected-original-sha256')

    with file_lock(lock_path):
        case, proposal = load_inputs(repo)
        old = ((case.get('commercial') or {}).get('quote_result') or {}).get('quote') or {}
        original_sha = old.get('quote_truth_sha256') or ''
        if args.approve and args.expected_original_sha256 != original_sha:
            raise ValueError('REFUSE: expected original quote SHA mismatch')
        updated, quote, receipt = build_revision(
            case, proposal, operator=args.operator,
            conditional_schedule_approved=args.verify_delivery,
            revision_at=stamped(),
        ) if args.verify_delivery else (None, None, None)
        if not args.verify_delivery:
            # Non-authoritative preview validates original and candidate integrity.
            candidate_path = repo / 'state/operator_production/quote_revisions' / (CASE_ID + '_candidate.json')
            candidate = json.loads(candidate_path.read_text())
            if digest(candidate['candidate']) != candidate['candidate_sha256']:
                raise ValueError('REFUSE: candidate integrity mismatch')
            if original_sha != candidate['original_quote_sha256']:
                raise ValueError('REFUSE: original quote has changed')
            print('PREVIEW: candidate verified, delivery not yet confirmed')
            print('ORIGINAL_SHA256:', original_sha)
            print('CANONICAL_MUTATED: NO')
            return
        print('PROPOSED_REPLACEMENT:', quote['quote_id'])
        print('NEW_SHA256:', quote['quote_truth_sha256'])
        print('OLD_SHA256:', original_sha)
        if not args.approve:
            print('DRY_RUN: PASS')
            print('CANONICAL_MUTATED: NO')
            return
        # Original evidence is preserved inside quote_history in a single atomic case write.
        case_path = _case_path(state, CASE_ID)
        backup = repo / 'state/operator_production/quote_revisions' / (CASE_ID + '_pre_revision_case.json')
        if backup.exists():
            raise ValueError('REFUSE: immutable pre-revision backup already exists')
        write_json(backup, case)
        write_json(case_path, updated)
        check = load_case(state, CASE_ID)
        if not check or ((check.get('commercial') or {}).get('quote_result') or {}).get('quote', {}).get('quote_id') != quote['quote_id']:
            raise RuntimeError('POSTCOMMIT VERIFICATION FAILED: inspect case and backup')
        print('COMMITTED: YES')
        print('RECEIPT_SHA256:', receipt['receipt_sha256'])
        print('BACKUP:', backup)
        print('VESPER_MESSAGE_APPENDED: NO (separate presentation step)')

if __name__ == '__main__':
    main()
