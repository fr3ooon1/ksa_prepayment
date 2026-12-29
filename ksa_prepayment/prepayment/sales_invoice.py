"""Sales Invoice document events: when an invoice uses a prepayment, move its VAT back and issue the final invoice XML.

A prepayment credits the customer with the whole amount paid and keeps its VAT in the VAT on Advances account (see
advance_vat.py). The invoice that uses the advance charges VAT on its full amount, so the VAT already declared on the
advance comes off it: a Journal Entry debits the VAT account and credits VAT on Advances with the share of the
advance's VAT the invoice used. It is cancelled with the invoice.

For a 1,000 advance (130.43 VAT) used by a 5,750 invoice (750 VAT): Output VAT 130.43 + 750 - 130.43 = 750 in all,
VAT on Advances back to 0, and the customer owes 4,750.
"""

from collections import defaultdict

import frappe
from frappe import _
from frappe.utils import flt

from ksa_prepayment.prepayment.advance_vat import invoiced_from_advance, release_amount
from ksa_prepayment.prepayment.builder import FINAL_RECORD_DOCTYPE, RECORD_DOCTYPE, SETTINGS_DOCTYPE
from ksa_prepayment.prepayment.final_invoice import generate_final_invoice_xml

RELEASE_DOCTYPE = 'Prepayment VAT Release'


def on_submit(doc, method=None):
    if doc.get('is_return') or not doc.get('advances'):
        return

    # Release first: the final invoice XML deducts the VAT the release moved back
    release_advance_vat(doc)
    record = generate_final_invoice_xml(doc)
    if record:
        frappe.msgprint(
            _('Final invoice XML generated (ICV {0}), with {1} of prepayments deducted, and attached to this invoice.').format(
                record.invoice_counter,
                frappe.format_value(record.prepaid_amount, {'fieldtype': 'Currency', 'options': 'currency'}, record),
            ),
            alert=True,
            indicator='green',
        )


def before_cancel(doc, method=None):
    if not frappe.db.exists(FINAL_RECORD_DOCTYPE, {'sales_invoice': doc.name}):
        return
    if frappe.db.get_value(SETTINGS_DOCTYPE, doc.company, 'block_cancellation'):
        frappe.throw(
            _(
                'A final invoice XML was issued for this Sales Invoice, so it cannot be cancelled. ZATCA rules ask '
                'for a credit note instead. This check can be turned off in {0}.'
            ).format(_(SETTINGS_DOCTYPE)),
            title=_('This Action Is Not Allowed'),
        )


def release_advance_vat(doc):

    allocated = defaultdict(float)
    for row in doc.advances:
        if row.reference_type == 'Payment Entry' and flt(row.allocated_amount) > 0:
            allocated[row.reference_name] += flt(row.allocated_amount)

    releases = []
    for payment_entry in allocated:
        record_name = frappe.db.get_value(RECORD_DOCTYPE, {'payment_entry': payment_entry})
        if not record_name:
            continue
        record = frappe.get_doc(RECORD_DOCTYPE, record_name)
        if not (record.advance_vat_amount and record.advance_vat_account and record.vat_account):
            continue

        amount = release_amount(
            vat=flt(record.advance_vat_amount),
            paid=flt(frappe.db.get_value('Payment Entry', payment_entry, 'paid_amount')),
            invoiced=invoiced_from_advance(payment_entry),
            released=flt(record.vat_released),
            precision=record.precision('advance_vat_amount'),
        )
        if amount > 0:
            releases.append((record, amount))

    if not releases:
        return

    totals = defaultdict(float)
    for record, amount in releases:
        totals[(record.vat_account, record.advance_vat_account)] += amount

    cost_center = doc.get('cost_center') or frappe.get_cached_value('Company', doc.company, 'cost_center')
    je = frappe.new_doc('Journal Entry')
    je.update(
        {
            'voucher_type': 'Journal Entry',
            'company': doc.company,
            'posting_date': doc.posting_date,
            'user_remark': _('VAT on advances used by Sales Invoice {0} ({1}), moved back to the VAT account.').format(
                doc.name, ', '.join(record.payment_entry for record, _amount in releases)
            ),
        }
    )
    for (vat_account, advance_vat_account), amount in totals.items():
        amount = flt(amount, je.precision('total_debit'))
        je.append('accounts', {'account': vat_account, 'debit_in_account_currency': amount, 'cost_center': cost_center})
        je.append(
            'accounts',
            {'account': advance_vat_account, 'credit_in_account_currency': amount, 'cost_center': cost_center},
        )
    je.flags.ignore_permissions = True
    je.insert()
    je.submit()

    for record, amount in releases:
        record.append(
            'vat_releases',
            {'sales_invoice': doc.name, 'posting_date': doc.posting_date, 'amount': amount, 'journal_entry': je.name},
        )
        record.save(ignore_permissions=True)

    frappe.msgprint(
        _('VAT on advance of {0} moved back to the VAT account in {1}.').format(
            frappe.format_value(sum(amount for _record, amount in releases), {'fieldtype': 'Currency'}),
            frappe.utils.get_link_to_form('Journal Entry', je.name),
        ),
        alert=True,
        indicator='green',
    )


def on_cancel(doc, method=None):
    rows = frappe.get_all(
        RELEASE_DOCTYPE,
        filters={'parenttype': RECORD_DOCTYPE, 'sales_invoice': doc.name},
        fields=['parent', 'journal_entry'],
    )
    if not rows:
        return

    for journal_entry in {row.journal_entry for row in rows if row.journal_entry}:
        je = frappe.get_doc('Journal Entry', journal_entry)
        if je.docstatus == 1:
            je.flags.ignore_permissions = True
            je.cancel()

    for parent in {row.parent for row in rows}:
        record = frappe.get_doc(RECORD_DOCTYPE, parent)
        record.set('vat_releases', [row for row in record.vat_releases if row.sales_invoice != doc.name])
        record.save(ignore_permissions=True)
