# SME AI Integration Toolkit

A privacy-first, offline starter toolkit for small and medium businesses that
need to reconcile invoice exports from different systems, build clear summaries,
and prepare payment follow-up drafts for a human to review.

**Status:** v0.1.0, initial working release. No production deployment,
adoption, or external integration is claimed. All bundled data is fictional.

## What works today

- Normalize configurable ERP invoice CSV exports to a documented JSON contract.
- Import a narrowly defined subset of Tally sales-voucher XML exports.
- Validate dates, amounts, currency codes, statuses and duplicate invoice IDs.
- Report invoiced, open, overdue and unknown-due balances separately by currency.
- Produce review-only email and WhatsApp payment reminders; never send anything.
- Optionally pseudonymize customer and invoice identifiers before local analysis.

This toolkit has no runtime third-party dependencies and does not make network
calls. It is not affiliated with Tally, WhatsApp or OpenAI.

## Quick start

Use Python 3.10 or newer. From the checked-out repository:

```sh
python -m sme_toolkit normalize examples/invoices.csv --format csv -o normalized.json
python -m sme_toolkit report normalized.json --as-of 2026-03-01
python -m sme_toolkit draft normalized.json --as-of 2026-03-01 --channel whatsapp
python -m sme_toolkit normalize examples/tally_sales.xml --format tally-xml --currency USD
python -m unittest discover -s tests -v
```

If desired, install the package locally with `pip install .` and use the
`sme-toolkit` command. The direct module commands require no install.

The example report shows USD 2,000.50 open (USD 1,250.50 overdue and USD
750.00 with unknown due date) and INR 45,000 open, not overdue.

## Bringing your own data

CSV fields are case-sensitive:

| Column | Required | Format |
|---|---|---|
| invoice_id | yes | Unique ID within the file |
| date | yes | YYYY-MM-DD or YYYYMMDD |
| customer | yes | Customer label |
| currency | yes | Three-letter currency code |
| amount | yes | Non-negative decimal; no separators |
| due_date | no | Same as date; empty if unknown |
| status | no | open, paid or void; default open |

Map your ERP's own exports to the contract before import. The normalized JSON
output is a list of these fields; amounts are strings so decimals remain exact.
Separate entities or fiscal years if invoice numbers are not globally unique.

For Tally XML, use the structure shown in `examples/tally_sales.xml`: a
VOUCHER with VOUCHERTYPENAME=Sales, VOUCHERNUMBER, DATE, PARTYLEDGERNAME,
and one LEDGERENTRIES.LIST or ALLLEDGERENTRIES.LIST entry matching the
party name. The absolute value of the party amount is the invoice amount.
Cancelled vouchers and other voucher types are skipped. Imported vouchers
are marked open and due dates are unknown because this subset does not
derive settlement or aging from receipt allocations. Reconcile against
actual ledgers before interpreting open balances. A single source currency
must be supplied; do not use this adapter for mixed-currency exports.

The toolkit does not yet support credit notes, part payments, exchange-rate
conversion, automated bank reconciliation or live ERP/Tally endpoints. It is
not accounting, tax or legal advice.

## Privacy and safety

Real data stays on your machine. Use synthetic samples in issues and tests.
Never commit credentials, ERP exports, names, invoices, WhatsApp logs or
email addresses. Pseudonymization can reduce direct identifiers but does not
anonymize amounts, dates or patterns. Use a strong random key from your local
secure environment, not the command line, and do not share it:

```sh
# Set SME_PSEUDONYM_KEY securely in your environment first.
python -m sme_toolkit normalize examples/invoices.csv --format csv --pseudonymize
```

Output files are created exclusively to avoid silent overwrites. Always review
drafts and reconcile payment status before sending through an external system.

## Roadmap

Open issues and contributions are welcome. Proposed work includes optional
adapter interfaces for live systems, receipt-allocation reconciliation,
configurable field mappings, privacy-aware structured AI features, export
document validation, and real-world compatibility testing using sanitized fixtures.
No planned feature is represented as already implemented.

See [CONTRIBUTING.md](CONTRIBUTING.md) and [SECURITY.md](SECURITY.md).
Released under the MIT license.
