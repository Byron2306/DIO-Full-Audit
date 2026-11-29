"""Authenticated contact collection for Vesper's post-invoice correspondence.

No email transmission, payment confirmation or attachment custody is performed here.
"""
from __future__ import annotations

import json
from pathlib import Path

from dio_order_mail.pipeline import create_contact_request, OrderMailError


class OrderContactRefused(ValueError):
    pass


def _get_bound_case(repository_root: Path, state_root: Path, conversation_id: str, token: str):
    from products import vesper_public_web
    from presence_core.customer_cases import load_case
    from commerce.invoices import load_invoice
    from presence_core.config import state_base

    session = vesper_public_web.owning_session(conversation_id, token)
    case_id = str(session.get('canonical_case_id') or '')
    if not case_id:
        raise OrderContactRefused('customer case not bound')
    case = load_case(state_base(repository_root) / 'presence', case_id)
    if not case:
        raise OrderContactRefused('customer case unavailable')
    order = case.get('final_order') or {}
    commercial = case.get('commercial') or {}
    order_id = str(order.get('order_id') or '')
    invoice_id = str(commercial.get('invoice_id') or '')
    if not order_id or not invoice_id or commercial.get('invoice_state') != 'issued':
        raise OrderContactRefused('an accepted order and issued invoice are required')
    quote_id = ((commercial.get('quote_result') or {}).get('quote') or {}).get('quote_id')
    if not quote_id or order.get('accepted_quote_id') != quote_id:
        raise OrderContactRefused('accepted quote does not match order')
    invoice = load_invoice(repository_root, invoice_id)
    lineage = invoice.get('lineage') or {}
    if (invoice.get('state') != 'issued' or lineage.get('case_id') != case_id
            or lineage.get('order_id') != order_id or lineage.get('quote_id') != quote_id):
        raise OrderContactRefused('invoice lineage mismatch')
    return case_id, order_id, invoice_id


def capture(repository_root: Path, *, conversation_id: str, token: str,
            customer_name: str, customer_email: str, organisation: str = '',
            consent: bool = False) -> dict:
    from presence_core.config import state_base
    case_id, order_id, invoice_id = _get_bound_case(repository_root, None, conversation_id, token)
    root = state_base(repository_root) / 'vesper_order_correspondence'
    path = root / case_id / 'contact.json'
    if path.exists():
        previous = json.loads(path.read_text(encoding='utf-8'))
        if previous.get('mail_sent') or previous.get('stage') not in (None, 'AWAITING_OPERATOR_EMAIL_APPROVAL'):
            raise OrderContactRefused('existing correspondence already advanced; operator review required')
        if (previous.get('case_id'), previous.get('order_id'), previous.get('invoice_id')) != (case_id, order_id, invoice_id):
            raise OrderContactRefused('previous correspondence reference mismatch')
    contact = create_contact_request(
        root, case_id=case_id, order_id=order_id, invoice_id=invoice_id,
        customer_name=customer_name, customer_email=customer_email,
        organisation=organisation, consent=consent,
    )
    return {
        'state': contact['stage'], 'case_id': case_id, 'order_id': order_id,
        'invoice_id': invoice_id, 'customer_email': contact['customer_email'],
        'consent': True, 'identity_verified': False,
        'mail_sent': False, 'authority_created': False,
    }


def status(repository_root: Path, *, conversation_id: str, token: str) -> dict:
    from presence_core.config import state_base
    case_id, order_id, invoice_id = _get_bound_case(repository_root, None, conversation_id, token)
    p = state_base(repository_root) / 'vesper_order_correspondence' / case_id / 'contact.json'
    if not p.exists():
        return {'state': 'AWAITING_ORDER_CONTACT', 'invoice_id': invoice_id,
                'mail_sent': False, 'authority_created': False}
    record = json.loads(p.read_text(encoding='utf-8'))
    if (record.get('case_id'), record.get('order_id'), record.get('invoice_id')) != (case_id, order_id, invoice_id):
        raise OrderContactRefused('contact record lineage mismatch')
    return {'state': record.get('stage', 'AWAITING_OPERATOR_EMAIL_APPROVAL'),
            'invoice_id': invoice_id, 'customer_email': record.get('customer_email'),
            'mail_sent': bool(record.get('mail_sent')), 'authority_created': False}
