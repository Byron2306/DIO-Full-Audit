"""Authenticated-workbench-only pre-acceptance quotation revision.

Call this module only after BusinessWorkbenchHandler._case_operator() and
_case_post_origin_ok() have both succeeded. Public API must never expose it.
"""
from __future__ import annotations

import json
from pathlib import Path
from datetime import datetime, timezone
from copy import deepcopy

from presence_core.config import state_base
from presence_core.customer_cases import load_case, _case_path
from presence_core.state import file_lock, write_json
from products.vesper_web_chat import append_operator_quote_message
from scripts.quote_revision import build_revision, digest, CASE_ID, OLD_QUOTE_ID


def _paths(root: Path):
    folder = root / 'state/operator_production/quote_revisions'
    return (
        folder / f'{CASE_ID}_revision_proposal.json',
        folder / f'{CASE_ID}_candidate.json',
        folder / f'{CASE_ID}_pre_revision_case.json',
    )


def _load_plan(root):
    proposal_path, candidate_path, _ = _paths(root)
    proposal = json.loads(proposal_path.read_text(encoding='utf-8'))
    candidate = json.loads(candidate_path.read_text(encoding='utf-8'))
    if candidate.get('status') != 'NOT_APPROVED_NOT_PRESENTED':
        raise ValueError('candidate status invalid')
    if candidate.get('original_quote_id') != OLD_QUOTE_ID or candidate.get('original_quote_sha256') is None:
        raise ValueError('candidate original quote invalid')
    if digest(candidate.get('candidate') or {}) != candidate.get('candidate_sha256'):
        raise ValueError('candidate integrity invalid')
    if proposal.get('case_id') != CASE_ID or proposal.get('supersedes_quote_id') != OLD_QUOTE_ID:
        raise ValueError('proposal lineage invalid')
    if digest(proposal) == '':
        raise ValueError('impossible proposal digest')
    return proposal, candidate


def preview(root: Path):
    root = Path(root)
    state = state_base(root) / 'presence'
    with file_lock(state / 'customer_cases' / 'CASE_WRITE.lock'):
        case = load_case(state, CASE_ID)
        if not case:
            raise ValueError('canonical case unavailable')
        proposal, candidate = _load_plan(root)
        quote = (((case.get('commercial') or {}).get('quote_result') or {}).get('quote') or {})
        if case.get('stage') != 'QUOTE_READY' or (case.get('commercial') or {}).get('customer_acceptance', {}).get('accepted_at') or case.get('final_order'):
            raise ValueError('quote no longer eligible for pre-acceptance revision')
        if quote.get('quote_id') != OLD_QUOTE_ID or quote.get('quote_truth_sha256') != candidate.get('original_quote_sha256'):
            raise ValueError('stale quote basis')
        return {
            'case_id': CASE_ID,
            'original_quote_id': OLD_QUOTE_ID,
            'original_quote_sha256': quote['quote_truth_sha256'],
            'candidate_sha256': candidate['candidate_sha256'],
            'proposal_sha256': digest(proposal),
            'amount_zar': proposal['amount'],
            'included_services': proposal['included_services'],
            'exclusions': proposal['exclusions'],
            'assumptions': proposal['assumptions'],
            'delivery_schedule': proposal['delivery_schedule'],
            'authority_created': False,
            'approval_required': True,
        }


def approve(root: Path, *, operator: str, request: dict):
    root = Path(root)
    if request.get('confirmed') is not True:
        raise ValueError('explicit authenticated operator confirmation required')
    if request.get('conditional_schedule_approved') is not True:
        raise ValueError('operator must approve conditional scheduling terms')
    evidence = str(request.get('schedule_authority_ref') or '').strip()
    if len(evidence) < 16:
        raise ValueError('schedule authority reference must be at least 16 characters')
    if not operator or not operator.strip():
        raise ValueError('authenticated operator required')
    state = state_base(root) / 'presence'
    with file_lock(state / 'customer_cases' / 'CASE_WRITE.lock'):
        case = load_case(state, CASE_ID)
        if not case:
            raise ValueError('canonical case unavailable')
        proposal, candidate = _load_plan(root)
        old = (((case.get('commercial') or {}).get('quote_result') or {}).get('quote') or {})
        if old.get('quote_id') != request.get('expected_original_quote_id') or old.get('quote_truth_sha256') != request.get('expected_original_sha256'):
            raise ValueError('stale original quote; refresh preview')
        if digest(proposal) != request.get('expected_proposal_sha256') or candidate['candidate_sha256'] != request.get('expected_candidate_sha256'):
            raise ValueError('stale revised terms; refresh preview')
        stamp = datetime.now(timezone.utc).isoformat()
        updated, new, receipt = build_revision(case, proposal, operator=operator.strip(), conditional_schedule_approved=True, revision_at=stamp)
        if new.get('amount') != 1800 or not new.get('quote_truth_sha256'):
            raise ValueError('replacement quote invalid')
        # Bind the human delivery evidence into the persisted approval, then rehash
        # approval, quote, quote-result, history, and receipt consistently.
        commercial = updated['commercial']
        approval = deepcopy(new['operator_approval'])
        approval.pop('approval_sha256', None)
        approval['schedule_authority_ref'] = evidence
        approval['approval_sha256'] = digest(approval)
        new['operator_approval'] = approval
        new.pop('quote_truth_sha256', None)
        new.pop('quote_id', None)
        new['quote_id'] = 'QUOTE-' + digest(new)[:20].upper()
        new['quote_truth_sha256'] = digest(new)
        result = commercial['quote_result']
        result['quote'] = new
        result['operator_approval'] = approval
        result.pop('quote_result_sha256', None)
        result['quote_result_sha256'] = digest(result)
        commercial['quote_id'] = new['quote_id']
        commercial['operator_quote_approval'] = approval
        history = commercial['quote_history'][-1]
        history.update(replacement_quote_id=new['quote_id'], replacement_quote_sha256=new['quote_truth_sha256'], operator_approval_sha256=approval['approval_sha256'])
        history.pop('history_sha256', None)
        history['history_sha256'] = digest(history)
        receipt.update(replacement_quote_id=new['quote_id'], replacement_quote_sha256=new['quote_truth_sha256'], schedule_authority_ref=evidence)
        receipt.pop('receipt_sha256', None)
        receipt['receipt_sha256'] = digest(receipt)
        case_receipts = updated.get('review_receipts') or []
        case_receipts[-1] = receipt
        # The backup and canonical write occur while holding the same lock
        # used by customer acceptance. Never overwrite a prior backup.
        _, _, backup = _paths(root)
        if backup.exists():
            raise ValueError('pre-revision backup already exists; refusing repeat')
        write_json(backup, case)
        write_json(_case_path(state, CASE_ID), updated)
        check = load_case(state, CASE_ID)
        q = (((check or {}).get('commercial') or {}).get('quote_result') or {}).get('quote') or {}
        if q != new:
            raise RuntimeError('postcommit verification failed: stop and inspect backup')
    # Presentation intentionally occurs after lock release; if it fails the
    # case remains committed and a retry can append idempotently by quote_id.
    presentation = 'PRESENTATION_PENDING'
    try:
        presentation = append_operator_quote_message(CASE_ID, new, state_root=state_base(root))
    except Exception:
        pass  # Never mistake a valid case commit for a rolled-back transaction.
    return {'case_id': CASE_ID, 'new_quote_id': new['quote_id'], 'new_quote_sha256': new['quote_truth_sha256'], 'receipt_sha256': receipt['receipt_sha256'], 'presentation': presentation, 'committed': True, 'external_send_authority': False}


def retry_presentation(root: Path):
    root = Path(root)
    state = state_base(root) / 'presence'
    case = load_case(state, CASE_ID)
    if not case:
        raise ValueError('case unavailable')
    commercial = case.get('commercial') or {}
    quote = ((commercial.get('quote_result') or {}).get('quote') or {})
    if quote.get('supersedes_quote_id') != OLD_QUOTE_ID or not (commercial.get('quote_history') or []):
        raise ValueError('no committed revision to present')
    if digest({k:v for k,v in quote.items() if k != 'quote_truth_sha256'}) != quote.get('quote_truth_sha256'):
        raise ValueError('revised quote integrity invalid')
    return append_operator_quote_message(CASE_ID, quote, state_root=state_base(root))
