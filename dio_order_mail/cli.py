"""Offline, operator-led Vesper order correspondence CLI. No SMTP/IMAP network operations."""
import argparse
import json
from pathlib import Path
from .pipeline import (create_contact_request, prepare_invitation, stage_reply_eml,
                       OrderMailError)

def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--root', type=Path, required=True)
    sub = ap.add_subparsers(dest='command', required=True)
    x = sub.add_parser('contact')
    for field in ('case-id', 'order-id', 'invoice-id', 'customer-name', 'customer-email'):
        x.add_argument('--' + field, required=True)
    x.add_argument('--organisation', default='')
    x.add_argument('--consent', action='store_true')
    y = sub.add_parser('draft')
    for field in ('case-id','order-id','invoice-id','customer-email','from-email','reply-to'):
        y.add_argument('--' + field, required=True)
    y.add_argument('--resume-url-file', type=Path, required=True,
                   help='Secure local file containing a freshly issued single-use resume URL')
    z = sub.add_parser('import-eml')
    z.add_argument('--case-id', required=True)
    z.add_argument('--file', type=Path, required=True)
    args = ap.parse_args()
    kw = vars(args)
    root = kw['root']
    try:
        if args.command == 'contact':
            obj = create_contact_request(root, case_id=args.case_id, order_id=args.order_id,
                    invoice_id=args.invoice_id, customer_name=args.customer_name,
                    customer_email=args.customer_email, organisation=args.organisation,
                    consent=args.consent)
        elif args.command == 'draft':
            url = args.resume_url_file.read_text().strip()
            obj = prepare_invitation(root, case_id=args.case_id, order_id=args.order_id,
                    invoice_id=args.invoice_id, customer_email=args.customer_email,
                    resume_url=url, from_email=args.from_email, reply_to=args.reply_to)
            obj = {'case_id': obj['case_id'], 'order_id': obj['order_id'],
                   'state': 'MAIL_INTENT_PREPARED_NOT_SENT',
                   'intent_path': str(root / args.case_id / 'mail_intent.json')}
        else:
            obj = stage_reply_eml(root, case_id=args.case_id, eml_path=args.file)
        print(json.dumps(obj, indent=2))
    except (OrderMailError, OSError, ValueError, KeyError) as e:
        ap.exit(2, f'REFUSE: {e}\n')
if __name__ == '__main__':
    main()
