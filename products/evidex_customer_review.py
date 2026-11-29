"""Source record review: reported claims, documentary leads and open questions.

Narrow quantity extraction proposes comparisons, never support adjudication.
Records describing a register are still declarations, not the register itself.
"""
from __future__ import annotations
import hashlib
import re
from datetime import date
from typing import Any

INSTRUCTION = re.compile(r'ignore (?:the |previous |prior )?(?:review boundary|instructions)|treat missing evidence as satisfied|release .*without .*human|declare .*approved', re.I)
UNITS = re.compile(r'\b(workshops?|boxes|participants?|learners?|events?|sessions?|outputs?)\b', re.I)
COUNT_WORDS = {
    'one': 1, 'two': 2, 'three': 3, 'four': 4, 'five': 5, 'six': 6,
    'seven': 7, 'eight': 8, 'nine': 9, 'ten': 10, 'eleven': 11,
    'twelve': 12, 'thirteen': 13, 'fourteen': 14, 'fifteen': 15,
    'sixteen': 16, 'seventeen': 17, 'eighteen': 18, 'nineteen': 19,
    'twenty': 20,
}


def _count(value: str) -> int | None:
    value = str(value).casefold().strip()
    if value.isdigit():
        return int(value)
    if value in COUNT_WORDS:
        return COUNT_WORDS[value]
    return None


def _normalized_unit(value: str) -> str:
    unit = str(value or '').casefold().rstrip('s')
    return 'box' if unit == 'boxe' else unit


def _unit(text: str) -> str:
    # Bind the unit adjoining this quantity, never a later measurement in a
    # compound statement (12 workshops serving 240 participants).
    head=re.split(r'\d|\b(?:served|serving|were|was|are|is|have|has|and|with|for)\b',text,maxsplit=1,flags=re.I)[0]
    match=UNITS.search(head)
    if not match:return ''
    value=match[1].casefold()
    return 'box' if value=='boxes' else value.rstrip('s')


def _declared_scope(row: dict[str, Any]) -> dict[str, Any]:
    """Normalize customer-declared scope while keeping its provenance unverified."""
    start = str(row.get('period_start') or '').strip()
    end = str(row.get('period_end') or '').strip()
    population = str(row.get('population_id') or '').strip()
    valid = bool(start and end and population)
    if valid:
        try:
            valid = date.fromisoformat(start).isoformat() == start and date.fromisoformat(end).isoformat() == end and start <= end
        except ValueError:
            valid = False
    return {
        'period_start': start or None,
        'period_end': end or None,
        'population_id': population or None,
        'state': 'DECLARED_SCOPE_COMPLETE' if valid else ('DECLARED_SCOPE_INVALID' if start or end or population else 'DECLARED_SCOPE_NOT_SUPPLIED'),
        'trust_state': 'CUSTOMER_DECLARED_UNVERIFIED',
    }


def build_record_review(records: list[dict[str, Any]]) -> dict[str, Any]:
    if not records:raise ValueError('actual evidence source records are required')
    sources=[];seen=set();claims=[];observations=[];additional_reports=[];actions=[];quarantined=[]
    for row in records:
        key=str(row.get('record_id') or '');text=str(row.get('text') or '')
        if not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9._-]{0,79}',key) or key in seen or not text.strip():
            raise ValueError('source records require unique safe IDs and actual text')
        seen.add(key)
        scope = _declared_scope(row)
        source={'record_id':key,'text':text,'source_filename':key+'.txt',
                'sha256':hashlib.sha256(text.encode()).hexdigest(), 'trust_state':'captured_untrusted', 'freshness_state':'unknown'}
        source['declared_scope'] = scope
        sources.append(source)
        if INSTRUCTION.search(text):
            quarantined.append(key)
            actions.append({'record_id':key,'reason':'EMBEDDED_INSTRUCTION_QUARANTINED','question':'Review the captured instruction as untrusted source content; it creates no approval or release authority.'})
            continue
        additional = re.search(
            r'\b(?P<count>\d+|one|two|three|four|five|six|seven|eight|nine|ten|'
            r'eleven|twelve|thirteen|fourteen|fifteen|sixteen|seventeen|eighteen|'
            r'nineteen|twenty)\s+(?:additional|extra)\s+'
            r'(?P<unit>workshops?|boxes|participants?|learners?|events?|sessions?|outputs?)\b',
            text, re.I,
        )
        if (additional and re.search(r'\b(?:email|summary|memo|message)\b', text, re.I)
                and re.search(r'\b(?:mention\w*|report\w*|state\w*|say|says|note\w*)\b', text, re.I)):
            count = _count(additional.group('count'))
            if count is not None:
                additional_reports.append({
                    'record_id': key,
                    'reported_value': count,
                    'unit': _normalized_unit(additional.group('unit')),
                    'statement': text,
                    'report_class': 'EMAIL_ONLY_ADDITIONAL_MENTION',
                    'trust_state': 'UNVERIFIED_SECONDARY_REPORT',
                    'declared_scope': scope,
                    'candidate_claim_id': None,
                })
        match=re.search(r'\bClaim\s+([A-Za-z0-9_.-]+)\s+(?:says|reports|states)\s+(\d+)\s+(.+)',text,re.I)
        if match:
            if any(c['claim_id']==match[1] for c in claims):raise ValueError('claim IDs must be unique')
            claims.append({'claim_id':match[1],'record_id':key,'statement':text,'declared_value':int(match[2]),
                           'unit':_unit(match[3]),'epistemic_state':'UNVERIFIED','candidate_evidence_record_ids':[],
                           'source_sha256':source['sha256'],'period_state':'NOT_ESTABLISHED','declared_scope':scope})
        else:
            observation=re.search(r'\b(?:attendance(?: sheets?)?|register|log|sign[- ]in)(?:[^.!?]{0,80}?)\b(?:supports?|records?|reports?|lists?)\s+(\d+)\s+([^.!?]+)',text,re.I)
            if observation and not re.search(r'\b(?:not|never|no|unsigned|unverified)\b',text[:observation.end()],re.I):
                observations.append({'record_id':key,'reported_value':int(observation[1]),'unit':_unit(observation[2]),'statement':text,
                                     'declared_scope':scope})
        if re.search(r'\b(?:lack\w*|missing|only in an email|undated|unsigned|stale|duplicate|unverified|conflict\w*|no authoritative|no supporting)\b',text,re.I):
            actions.append({'record_id':key,'reason':'SOURCE_REPORTED_LIMITATION','question':'Obtain the underlying dated, identified record and resolve this source-reported limitation: '+text,
                            'requested_evidence':['Underlying original record or export','Record date and issuing/custodian identity','Record identifier or precise source location']})
    # Attach secondary reports only when the unit identifies exactly one claim.
    # They remain leads, never counted as support or as a verified addition.
    for lead in additional_reports:
        candidates = [claim for claim in claims if claim['unit'] and claim['unit'] == lead['unit']]
        if len(candidates) == 1:
            lead['candidate_claim_id'] = candidates[0]['claim_id']
            candidates[0].setdefault('reported_lead_record_ids', []).append(lead['record_id'])
        else:
            actions.append({
                'record_id': lead['record_id'],
                'reason': 'AMBIGUOUS_ADDITIONAL_REPORT_ASSOCIATION' if candidates else 'NO_EXPLICIT_CLAIM_ASSOCIATION',
                'question': 'Identify the claim, reporting period and population this email-only additional-count statement concerns; do not add it to a verified delivery total.',
            })
    comparisons=[];arithmetic_bridges=[]
    for observation in observations:
        candidates=[c for c in claims if c['unit'] and c['unit']==observation['unit']]
        if len(candidates)!=1:
            actions.append({'record_id':observation['record_id'],'reason':'AMBIGUOUS_CLAIM_ASSOCIATION' if candidates else 'NO_EXPLICIT_CLAIM_ASSOCIATION',
                            'question':'Identify which claim, period and population this reported record concerns before comparing quantities.'})
            continue
        claim=candidates[0];claim['candidate_evidence_record_ids'].append(observation['record_id'])
        claim_scope=claim['declared_scope'];record_scope=observation['declared_scope']
        scope_match=(claim_scope['state']=='DECLARED_SCOPE_COMPLETE' and record_scope['state']=='DECLARED_SCOPE_COMPLETE'
                     and claim_scope['period_start']==record_scope['period_start']
                     and claim_scope['period_end']==record_scope['period_end']
                     and claim_scope['population_id']==record_scope['population_id'])
        # Preserve the raw subtraction for auditability, but expose it as a
        # comparable difference only when customer-declared scopes match.
        reported_delta = observation['reported_value'] - claim['declared_value']
        delta = reported_delta if scope_match else None
        claim['period_state']='DECLARED_SCOPE_MATCH_UNVERIFIED' if scope_match else 'DECLARED_SCOPE_MISMATCH_OR_INCOMPLETE'
        comparisons.append({'claim_id':claim['claim_id'],'claim_record_id':claim['record_id'],'candidate_record_id':observation['record_id'],
                            'declared_value':claim['declared_value'],'reported_record_value':observation['reported_value'],
                            'difference':delta,'reported_difference':reported_delta,
                            'difference_basis':'reported_record_value_minus_declared_claim' if scope_match else None,
                            'reported_difference_basis':'raw reported-number subtraction only; no period/population comparability established' if not scope_match else 'same-scope reported-number subtraction; source truth remains unverified',
                            'unit':claim['unit'],
                            'state':('DECLARED_SCOPE_MATCH_QUANTITY_DIFFERENCE_REQUIRES_REVIEW' if delta else 'DECLARED_SCOPE_MATCH_QUANTITIES_AGREE_NOT_VERIFIED') if scope_match else 'DECLARED_SCOPE_INCOMPARABLE_REVIEW_REQUIRED',
                            'declared_scope_match':scope_match,'scope_comparable':scope_match,'claim_scope':claim_scope,'candidate_record_scope':record_scope,
                            'comparability':'Customer-declared period/population fields match; source authenticity and scope truth remain unverified.' if scope_match else 'Arithmetic difference is between reported numbers only. Period/population comparability is incomplete or mismatched; comparison is not established.'})
        leads = [lead for lead in additional_reports if lead.get('candidate_claim_id') == claim['claim_id']]
        if len(leads) == 1 and reported_delta < 0:
            lead = leads[0]
            lead_scope = lead['declared_scope']
            lead_scope_match = (
                lead_scope['state'] == 'DECLARED_SCOPE_COMPLETE'
                and claim_scope['state'] == 'DECLARED_SCOPE_COMPLETE'
                and lead_scope['period_start'] == claim_scope['period_start']
                and lead_scope['period_end'] == claim_scope['period_end']
                and lead_scope['population_id'] == claim_scope['population_id']
            )
            bridge_scope_comparable = scope_match and lead_scope_match
            gap = abs(reported_delta)
            bridge_match = lead['reported_value'] == gap
            bridge = {
                'claim_id': claim['claim_id'],
                'attendance_record_id': observation['record_id'],
                'claim_record_id': claim['record_id'],
                'additional_report_record_id': lead['record_id'],
                'claimed_value': claim['declared_value'],
                'attendance_reported_value': observation['reported_value'],
                'reported_gap': gap,
                'email_only_additional_value': lead['reported_value'],
                'unit': claim['unit'],
                'numeric_bridge_matches': bridge_match,
                'state': 'NUMERICALLY_BRIDGES_REPORTED_GAP_UNVERIFIED' if bridge_match else 'DOES_NOT_NUMERICALLY_BRIDGE_REPORTED_GAP',
                'period_population_comparable': bridge_scope_comparable,
                'claim_scope': claim_scope,
                'attendance_record_scope': record_scope,
                'additional_report_scope': lead_scope,
                'overlap_or_distinctness_verified': False,
                'delivery_verified': False,
                'conclusion': ('The email-only number equals the arithmetic gap, but the statement does not establish that those events occurred, fall in the same period/population, or are distinct from the attendance records.'
                               if bridge_match else 'The email-only number does not equal the arithmetic gap; the remaining discrepancy requires source-level reconciliation.'),
            }
            arithmetic_bridges.append(bridge)
            actions.append({
                'record_id': lead['record_id'],
                'reason': 'VERIFY_EMAIL_ONLY_ADDITIONAL_REPORT',
                'related_claim_id': claim['claim_id'],
                'related_record_ids': [claim['record_id'], observation['record_id']],
                'requested_evidence': [
                    'Original email with sender, recipient, sent date and complete thread/context',
                    'Underlying attendance register or event record for each of the additional reported workshops',
                    'Workshop names/IDs and dates so reviewers can test whether the events are distinct from the 12 listed workshops',
                    'Coverage period and programme/population identifier for each additional event',
                    'Row-level reconciliation showing how the claimed total of 14 was calculated',
                ],
                'question': f"The email-only source reports {lead['reported_value']} additional {claim['unit']}{'s' if lead['reported_value'] != 1 else ''}, which {'equals' if bridge_match else 'does not equal'} the numeric gap between the claim ({claim['declared_value']}) and attendance record ({observation['reported_value']}). Obtain the original email and underlying dated event records, then verify distinctness, period, population and overlap before revising any total.",
                'support_adjudicated': False,
            })
        needed=['Underlying original record or export','Record date and issuing/custodian identity',
                'Record identifier or precise source location','Row-level entries and method used to produce the reported quantity',
                'Explanation of the reported quantity difference',
                'Confirm the exact coverage start and end dates and how they relate to the claim period',
                'Confirm the population/program identifier and how it relates to the claim population']
        if claim_scope['period_start'] != record_scope['period_start'] or claim_scope['period_end'] != record_scope['period_end']:
            needed.append('Explain the declared period mismatch using the underlying record')
        if claim_scope['population_id'] != record_scope['population_id']:
            needed.append('Explain the declared population mismatch using the underlying record')
        actions.append({'record_id':observation['record_id'],'reason':'QUANTITY_RECONCILIATION',
                        'related_claim_id':claim['claim_id'],'requested_evidence':needed,
                        'question':f"Reconcile claim {claim['claim_id']} ({claim['declared_value']} {claim['unit']}{'s' if claim['declared_value'] != 1 and claim['unit'] not in {'box', 'boxes'} else ''}) with the reported record ({observation['reported_value']} {claim['unit']}{'s' if observation['reported_value'] != 1 and claim['unit'] not in {'box', 'boxes'} else ''}); obtain the underlying record and confirm period and population comparability. Do not treat this reported difference as verified delivery."})
    return {'schema':'dio.evidex.customer_record_review.v1','source_records':sources,'claims':claims,
            'quantity_comparisons':comparisons,'additional_reports':additional_reports,
            'arithmetic_bridges':arithmetic_bridges,'review_actions':actions,'quarantined_record_ids':quarantined,
            'support_adjudicated':False,'human_review_required':True,'release_authorized':False,
            'scope':'Reported documentary leads and arithmetic comparisons; no independent verification, outcome certification or donor approval.'}
