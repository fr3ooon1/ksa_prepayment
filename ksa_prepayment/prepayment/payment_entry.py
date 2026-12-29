"""Payment Entry document events (hooks.py > doc_events)."""

import frappe
from frappe import _
from frappe.utils import nowtime

from ksa_prepayment.prepayment.advance_vat import set_advance_vat_deduction
from ksa_prepayment.prepayment.amounts import validate_tax_rows
from ksa_prepayment.prepayment.builder import (
    RECORD_DOCTYPE,
    SETTINGS_DOCTYPE,
    generate_prepayment_xml,
    get_enabled_settings,
    get_tax_and_amounts,
)


def is_prepayment(doc) -> bool:
    return bool(doc.get('ksa_pp_prepayment_invoice'))


def validate(doc, method=None):
    if not is_prepayment(doc):
        # Unticked after a save: take the VAT on advance deduction away with it
        set_advance_vat_deduction(doc, None)
        return

    if doc.payment_type != 'Receive' or doc.party_type != 'Customer':
        frappe.throw(
            _('A prepayment invoice must be a Receive Payment Entry from a Customer.'),
            title=_('Invalid Prepayment Invoice'),
        )
    settings = get_enabled_settings(doc.company)

    if not doc.ksa_pp_posting_time:
        doc.ksa_pp_posting_time = nowtime()

    validate_tax_rows(doc)
    _template_tax, amounts = get_tax_and_amounts(doc)
    if amounts.total <= 0:
        frappe.throw(_('The paid amount of a prepayment invoice must be above 0.'), title=_('Invalid Amount'))

    # Credit the customer with the whole paid amount, VAT included, so that a Sales Invoice gets all of it as an
    # advance (see advance_vat.py)
    set_advance_vat_deduction(doc, settings)


def on_submit(doc, method=None):
    if not is_prepayment(doc):
        return

    # Runs inside the submission's transaction: if the XML can't be generated, the Payment Entry isn't submitted
    record = generate_prepayment_xml(doc)
    frappe.msgprint(
        _('Prepayment invoice XML generated (ICV {0}) and attached to this Payment Entry.').format(
            record.invoice_counter
        ),
        alert=True,
        indicator='green',
    )


def before_cancel(doc, method=None):
    if not is_prepayment(doc) or not frappe.db.exists(RECORD_DOCTYPE, {'payment_entry': doc.name}):
        return

    if frappe.db.get_value(SETTINGS_DOCTYPE, doc.company, 'block_cancellation'):
        frappe.throw(
            _(
                'A prepayment invoice XML was issued for this Payment Entry, so it cannot be cancelled. '
                'ZATCA rules ask for a credit note instead. This check can be turned off in {0}.'
            ).format(_(SETTINGS_DOCTYPE)),
            title=_('This Action Is Not Allowed'),
        )
