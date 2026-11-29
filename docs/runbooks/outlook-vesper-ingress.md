# Outlook to Vesper ingress

The Outlook delta poller stores immutable, content-addressed captures under
`DIO_STATE_ROOT/outlook_captures/`. Capturing a message does not verify who sent
it, create a customer binding, process attachments, issue an invoice, or send a
reply.

## Dispatch one capture

For a customer session already bound by a signed short-lived token, place the
token in the process environment and run:

```bash
export DIO_OUTLOOK_IDENTITY_TOKEN='…'
python scripts/dispatch_outlook_ingress.py MAILCAP-<capture-id>
```

For an operator-verified binding, use the named operator and canonical customer
ID instead:

```bash
python scripts/dispatch_outlook_ingress.py MAILCAP-<capture-id> \
  --operator-id <operator-id> --customer-id <customer-id>
```

Add `--shared-mailbox` for a shared mailbox. Shared mailbox dispatch requires
the identified-operator path. The command's terminal receipt omits message
body, sender address, and attachment contents. It reports attachment count and
keeps all captured attachments held for separate clearance.

## Continue the customer journey

The dispatcher records a canonical Presence conversation and its Vesper case.
Continue customer-visible intake in the persistent Vesper web chat; it exposes
structured scope collection and governed quote preparation. Pricing outside
bounded authority remains in the operator queue. The Business workbench is the
operator surface for invoice drafting/issue and payment reconciliation. A quote
or invoice never authorizes fulfilment release or an Outlook send by itself.

Only the sealed mail-intent workflow may prepare and send a return email. Exact
content approval and provider reconciliation remain required. Do not use the
legacy raw-mail triage job writer for new Graph captures.
