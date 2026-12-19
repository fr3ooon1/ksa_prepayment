"""Tax rules and amounts of a prepayment Payment Entry.

The paid amount of a prepayment invoice includes VAT, as in ksa_compliance (Tax Amount = Paid Amount - Paid Amount /
(1 + rate)). Two tax setups give ERPNext a VAT amount that agrees with that:

* On Paid Amount, Add, Considered In Paid Amount: ERPNext computes the VAT inside the paid amount.
* Actual, Deduct, not considered in paid amount: the user types the VAT in.

ksa_compliance also lets "On Paid Amount" through without "Considered In Paid Amount". ERPNext then charges the rate
on top of the paid amount (15% of 10,000 = 1,500) while the XML treats the paid amount as VAT inclusive, so the
VAT in the XML is not 15% of the line amount and ZATCA's arithmetic rules fail. Those setups are refused here.

ZATCA accepts at most two decimals and checks its sums (BR-CO-10/13/14/15/16, BR-KSA-51) on the two decimal values
written to the XML, so the amounts are rounded once and every total is built from the rounded values.
"""

from dataclasses import dataclass

import frappe
from frappe import _
from frappe.utils import flt, fmt_money

ZATCA_AMOUNT_PRECISION = 2

# BR-S-09 tolerates count(InvoiceLine) * 0.01 between the category VAT and taxable amount * rate. A prepayment
# invoice has a single line.
VAT_TOLERANCE = 0.01


def zatca_round(value) -> float:
    """Round an amount to the precision ZATCA accepts, with the rounding method set in System Settings."""
    return flt(value, ZATCA_AMOUNT_PRECISION)


@dataclass
class PrepaymentAmounts:
    currency: str
    rate: float
    # VAT inclusive amount paid: line amount with VAT (KSA-12), total with VAT (BT-112), payable amount (BT-115)
    total: float
    # Line net amount (BT-131), sum of lines (BT-106), total without VAT (BT-109), category taxable amount (BT-116)
    taxable: float
    # Line VAT (KSA-11), category VAT (BT-117), VAT total (BT-110)
    vat: float
    # VAT total in SAR (BT-111)
    vat_in_tax_currency: float


def allowed_setups_message() -> str:
    return _(
        'For a prepayment invoice, the tax row must be either:<br>'
        '&bull; <b>On Paid Amount</b>, Add, with <b>Considered In Paid Amount</b> ticked, or<br>'
        '&bull; <b>Actual</b>, Deduct, without Considered In Paid Amount, with the VAT typed in.'
    )


def validate_tax_rows(doc) -> None:
    """Refuse tax setups whose VAT can't be written as a valid prepayment invoice."""
    if not doc.get('sales_taxes_and_charges_template'):
        frappe.throw(
            _('Sales Taxes and Charges Template is mandatory for a prepayment invoice.'),
            title=_('Missing Tax Template'),
        )

    taxes = doc.get('taxes') or []
    if len(taxes) != 1:
        frappe.throw(
            _('A prepayment invoice must have exactly one tax row (the VAT); this Payment Entry has {0}.').format(
                len(taxes)
            ),
            title=_('Invalid Taxes'),
        )

    row = taxes[0]
    inclusive = row.charge_type == 'On Paid Amount' and row.add_deduct_tax == 'Add' and row.included_in_paid_amount
    manual = row.charge_type == 'Actual' and row.add_deduct_tax == 'Deduct' and not row.included_in_paid_amount
    if not (inclusive or manual):
        frappe.throw(allowed_setups_message(), title=_('Invalid Tax Row'))


def get_amounts(doc, rate: float, company_currency: str) -> PrepaymentAmounts:
    """Split the VAT inclusive paid amount of a prepayment Payment Entry into taxable amount and VAT.

    The VAT is ERPNext's own, so the XML agrees with the books; the taxable amount takes the remainder, so that
    taxable + VAT is exactly the amount paid.
    """
    # Amounts in the party account currency: paid_amount is, and ERPNext converts total_taxes_and_charges to it
    currency = doc.paid_from_account_currency
    total = zatca_round(abs(flt(doc.paid_amount)))
    vat = zatca_round(abs(flt(doc.total_taxes_and_charges)))
    taxable = zatca_round(total - vat)

    if currency == 'SAR':
        vat_in_tax_currency = vat
    elif company_currency == 'SAR':
        vat_in_tax_currency = zatca_round(abs(flt(doc.base_total_taxes_and_charges)))
    else:
        frappe.throw(
            _('ZATCA needs the VAT total in SAR. Neither the party account currency {0} nor the company currency {1} is SAR.').format(
                currency, company_currency
            ),
            title=_('Unsupported Currency'),
        )

    return PrepaymentAmounts(
        currency=currency,
        rate=flt(rate),
        total=total,
        taxable=taxable,
        vat=vat,
        vat_in_tax_currency=vat_in_tax_currency,
    )


def expected_vat(total: float, rate: float) -> float:
    """VAT included in a VAT inclusive amount."""
    return zatca_round(total - total / (1 + rate / 100))


def validate_vat_matches_rate(amounts: PrepaymentAmounts) -> None:
    """Throw when the VAT isn't the rate applied to the taxable amount, within what ZATCA tolerates (BR-S-09)."""
    should_be = zatca_round(amounts.taxable * amounts.rate / 100)
    if abs(amounts.vat - should_be) <= VAT_TOLERANCE + 1e-9:
        return

    frappe.throw(
        _(
            'The VAT on this prepayment should be {0}: {1}% included in the paid amount of {2}. '
            'The tax row has {3}.'
        ).format(
            frappe.bold(fmt_money(expected_vat(amounts.total, amounts.rate), currency=amounts.currency)),
            amounts.rate,
            fmt_money(amounts.total, currency=amounts.currency),
            fmt_money(amounts.vat, currency=amounts.currency),
        )
        + '<br><br>'
        + allowed_setups_message(),
        title=_('VAT Does Not Match The Rate'),
    )
