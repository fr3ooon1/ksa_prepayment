"""VAT on advances: the customer is credited with the whole prepayment, VAT included.

With the VAT "Considered In Paid Amount", ERPNext credits the customer with the paid amount minus the VAT (1,000 paid
at 15%: 869.57), so a Sales Invoice can only take 869.57 of it as an advance. A deduction row debits that VAT to the
VAT on Advances account of KSA Prepayment Settings, and the customer is credited with the full 1,000:

    Cash 1,000.00 Dr | VAT on Advances 130.43 Dr | Customer 1,000.00 Cr | Output VAT 130.43 Cr

The Output VAT on the advance is declared when it is received, as ZATCA requires. When a Sales Invoice uses the
advance, sales_invoice.py moves that VAT back (Output VAT Dr, VAT on Advances Cr), so that the invoice's full VAT
minus the advance's is what is left to declare.
"""

import frappe
from frappe import _
from frappe.utils import flt

DEDUCTION_DESCRIPTION = 'VAT on advance (ZATCA prepayment)'


def is_advance_vat_row(row, advance_vat_account=None) -> bool:
    if row.get('is_exchange_gain_loss'):
        return False
    return row.get('description') == DEDUCTION_DESCRIPTION or bool(
        advance_vat_account and row.get('account') == advance_vat_account
    )


def get_advance_vat_row(doc):
    return next((row for row in doc.get('deductions') or [] if is_advance_vat_row(row)), None)


def set_advance_vat_deduction(doc, settings=None) -> None:
    """Make the deduction row hold the VAT included in the paid amount, or remove it when there is none.

    Run after ERPNext has computed the taxes and the allocation: it recomputes the unallocated and difference
    amounts with the new row.
    """
    account = settings.advance_vat_account if settings else None
    others = [row for row in doc.get('deductions') or [] if not is_advance_vat_row(row, account)]
    had_row = len(others) != len(doc.get('deductions') or [])

    included_vat = flt(doc.get_included_taxes(), doc.precision('amount', 'deductions')) if settings else 0
    if not included_vat:
        if had_row:
            doc.set('deductions', others)
            doc.set_unallocated_amount()
            doc.set_difference_amount()
        return

    if not account:
        frappe.throw(
            _('Please set the VAT on Advances Account in {0} for company {1}.').format(
                _('KSA Prepayment Settings'), frappe.bold(doc.company)
            ),
            title=_('Missing VAT on Advances Account'),
        )

    tax_row = doc.taxes[0]
    doc.set('deductions', others)
    doc.append(
        'deductions',
        {
            'account': account,
            'cost_center': tax_row.get('cost_center')
            or doc.get('cost_center')
            or frappe.get_cached_value('Company', doc.company, 'cost_center'),
            'amount': included_vat,
            'description': DEDUCTION_DESCRIPTION,
        },
    )
    doc.set_unallocated_amount()
    doc.set_difference_amount()


def release_amount(vat: float, paid: float, invoiced: float, released: float, precision: int = 2) -> float:
    """VAT on advance to move back, once invoices have used `invoiced` of an advance of `paid`.

    The share used so far, minus what earlier invoices already moved back, so that partial invoices add up to the
    advance's VAT exactly, and the invoice that uses the rest of the advance takes whatever rounding is left.
    """
    if paid <= 0 or invoiced <= 0:
        return 0.0
    if invoiced >= paid - 10 ** -precision / 2:
        target = vat
    else:
        target = flt(vat * invoiced / paid, precision)
    return max(flt(min(target, vat) - released, precision), 0.0)


def invoiced_from_advance(payment_entry: str) -> float:
    """How much of a Payment Entry's advance submitted Sales Invoices use, this one included (party currency)."""
    return flt(
        frappe.db.sql(
            """
            select coalesce(sum(adv.allocated_amount), 0)
            from `tabSales Invoice Advance` adv
            join `tabSales Invoice` si on si.name = adv.parent
            where adv.parenttype = 'Sales Invoice' and adv.reference_type = 'Payment Entry'
                and adv.reference_name = %s and si.docstatus = 1 and si.is_return = 0
            """,
            payment_entry,
        )[0][0]
    )
