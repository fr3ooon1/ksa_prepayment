"""Final invoice XML (type 388) of a Sales Invoice that deducts prepayments, unsigned and never sent.

The same structure as ksa_compliance's final invoice: the items are invoiced in full (VAT on their whole amount), and
each prepayment used is an extra invoice line with zero amounts that references its prepayment invoice (386) and
carries the taxable amount and VAT deducted (KSA-31, KSA-32). The prepaid amount (BT-113) is their sum and comes off
the amount payable (BR-CO-16).

Amounts are rounded once to two decimals and every total is built from the rounded values (see amounts.py). The VAT
deducted for a prepayment is the share its Journal Entry moved back to the VAT account (sales_invoice.py), so the XML
and the books agree.

Supported: one VAT category and rate per invoice, from its Sales Taxes and Charges Template, as for prepayments.
Item and document discounts are part of the line net amounts, so no allowance is written.
"""

from __future__ import annotations

import json
import uuid
from collections import defaultdict
from dataclasses import asdict, dataclass

import frappe
from frappe import _
from frappe.utils import flt, fmt_money, get_link_to_form, get_time, getdate, strip

from ksa_prepayment import SIMPLIFIED_TRANSACTION_CODE, STANDARD_TRANSACTION_CODE, TAX_INVOICE_CODE
from ksa_prepayment.prepayment.advance_vat import invoiced_from_advance, release_amount
from ksa_prepayment.prepayment.amounts import zatca_round
from ksa_prepayment.prepayment.builder import (
    FINAL_RECORD_DOCTYPE,
    RECORD_DOCTYPE,
    SETTINGS_DOCTYPE,
    attach_xml,
    get_buyer,
    get_buyer_context,
    get_invoice_type,
    get_seller_context,
    lock_chain,
    validate_standard_buyer,
)
from ksa_prepayment.prepayment.invoice_xml import FINAL_TEMPLATE_NAME, invoice_hash, render_invoice_xml
from ksa_prepayment.prepayment.tax_category import TemplateTax, get_template_tax

RELEASE_DOCTYPE = 'Prepayment VAT Release'
DEDUCTION_DOCTYPE = 'Final Invoice Prepayment'


@dataclass
class InvoiceLine:
    idx: int
    qty: float
    name: str
    net: float
    vat: float
    total: float


@dataclass
class PrepaymentDeduction:
    idx: int
    payment_entry: str
    uuid: str
    issue_date: str
    issue_time: str
    name: str
    allocated: float
    taxable: float
    vat: float
    rate: float
    tax: dict


@dataclass
class Totals:
    currency: str
    rate: float
    taxable: float
    vat: float
    vat_in_tax_currency: float
    tax_inclusive: float
    prepaid: float
    rounding: float
    payable: float


def get_prepayment_allocations(doc) -> dict[str, float]:
    """Payment Entries with a prepayment invoice that the Sales Invoice uses, and how much of each."""
    allocated = defaultdict(float)
    for row in doc.get('advances') or []:
        if row.reference_type == 'Payment Entry' and flt(row.allocated_amount) > 0:
            if frappe.db.exists(RECORD_DOCTYPE, {'payment_entry': row.reference_name}):
                allocated[row.reference_name] += flt(row.allocated_amount)
    return dict(allocated)


def get_invoice_tax(doc) -> TemplateTax:
    """The invoice's single VAT category and rate, throwing when its taxes can't be written as one."""
    if not doc.taxes_and_charges:
        frappe.throw(
            _(
                'Sales Invoice {0} deducts a prepayment, so its final invoice XML needs a Sales Taxes and Charges '
                'Template.'
            ).format(doc.name),
            title=_('Missing Tax Template'),
        )
    template_tax = get_template_tax(doc.taxes_and_charges)

    taxes = doc.get('taxes') or []
    if len(taxes) != 1 or taxes[0].charge_type != 'On Net Total' or abs(flt(taxes[0].rate) - template_tax.rate) > 1e-9:
        frappe.throw(
            _(
                'For its final invoice XML, the Sales Invoice must have exactly one tax row (the VAT), On Net Total '
                'at {0}% as in template {1}.'
            ).format(template_tax.rate, frappe.bold(doc.taxes_and_charges)),
            title=_('Invalid Taxes'),
        )

    vat_account = taxes[0].account_head
    for item in doc.items:
        item_rates = json.loads(item.item_tax_rate or '{}')
        if vat_account in item_rates and abs(flt(item_rates[vat_account]) - template_tax.rate) > 1e-9:
            frappe.throw(
                _(
                    'Item {0} (row {1}) has a VAT rate of {2}%, and the invoice {3}%. The final invoice XML supports '
                    'one VAT rate per invoice.'
                ).format(frappe.bold(item.item_code), item.idx, item_rates[vat_account], template_tax.rate),
                title=_('Several VAT Rates'),
            )
    return template_tax


def get_lines(doc, rate: float) -> list[InvoiceLine]:
    lines = []
    for item in doc.items:
        # Net of the item and document discounts, VAT excluded, as ERPNext computes it
        net = zatca_round(abs(flt(item.net_amount)))
        vat = zatca_round(net * rate / 100)
        lines.append(
            InvoiceLine(
                idx=item.idx,
                qty=abs(flt(item.qty)),
                name=strip(item.item_name or '') or item.item_code,
                net=net,
                vat=vat,
                total=zatca_round(net + vat),
            )
        )
    return lines


def _party_credit(payment_entry) -> float:
    """What the Payment Entry credited the customer with, in the party account's currency."""
    return flt(
        frappe.db.sql(
            """select coalesce(sum(credit_in_account_currency - debit_in_account_currency), 0) from `tabGL Entry`
            where voucher_type = 'Payment Entry' and voucher_no = %s and party_type = 'Customer' and party = %s
                and is_cancelled = 0""",
            (payment_entry.name, payment_entry.party),
        )[0][0]
    )


def _deducted_by_other_invoices(payment_entry: str, sales_invoice: str) -> float:
    return flt(
        frappe.db.sql(
            f"""select coalesce(sum(deduction.vat_amount), 0)
            from `tab{DEDUCTION_DOCTYPE}` deduction
            join `tab{FINAL_RECORD_DOCTYPE}` record on record.name = deduction.parent
            join `tabSales Invoice` si on si.name = record.sales_invoice
            where deduction.payment_entry = %s and si.docstatus = 1 and si.name != %s""",
            (payment_entry, sales_invoice),
        )[0][0]
    )


def get_deduction(doc, payment_entry_name: str, allocated: float, idx: int, invoice_tax: TemplateTax):
    """The prepayment line of one Payment Entry, for the part of its advance the invoice uses."""
    record = frappe.get_doc(RECORD_DOCTYPE, {'payment_entry': payment_entry_name})
    pe = frappe.get_doc('Payment Entry', payment_entry_name)
    pe_link = get_link_to_form('Payment Entry', pe.name)

    if record.currency != doc.currency:
        frappe.throw(
            _('Prepayment {0} is in {1} and the invoice in {2}. Both must be in the same currency.').format(
                pe_link, record.currency, doc.currency
            ),
            title=_('Currency Mismatch'),
        )

    paid = flt(pe.paid_amount)
    credited = _party_credit(pe)
    if abs(credited - paid) > 0.01:
        frappe.throw(
            _(
                'Prepayment {0} credited the customer with {1} of the {2} paid: it was submitted before the VAT on '
                'Advances Account was introduced, so its full amount, VAT included, can\'t be deducted. Remove it '
                'from the advances, or cancel and amend it.'
            ).format(
                pe_link,
                fmt_money(credited, currency=record.currency),
                fmt_money(paid, currency=record.currency),
            ),
            title=_('Prepayment Cannot Be Deducted'),
        )

    prepayment_tax = get_template_tax(pe.sales_taxes_and_charges_template)
    if prepayment_tax.category.code != invoice_tax.category.code or abs(prepayment_tax.rate - invoice_tax.rate) > 1e-9:
        frappe.throw(
            _(
                'Prepayment {0} is VAT category {1} at {2}%, and the invoice category {3} at {4}%. A prepayment can '
                'only be deducted on an invoice with the same VAT category and rate.'
            ).format(
                pe_link,
                prepayment_tax.category.code,
                prepayment_tax.rate,
                invoice_tax.category.code,
                invoice_tax.rate,
            ),
            title=_('VAT Category Mismatch'),
        )

    if flt(record.advance_vat_amount):
        # The share sales_invoice.py has just moved back to the VAT account for this invoice
        vat = flt(
            frappe.db.get_value(
                RELEASE_DOCTYPE,
                {'parenttype': RECORD_DOCTYPE, 'parent': record.name, 'sales_invoice': doc.name},
                'amount',
            )
        )
    else:
        vat = release_amount(
            vat=flt(record.vat_amount),
            paid=paid,
            invoiced=invoiced_from_advance(pe.name),
            released=_deducted_by_other_invoices(pe.name, doc.name),
        )

    gross = zatca_round(allocated)
    return PrepaymentDeduction(
        idx=idx,
        payment_entry=pe.name,
        uuid=record.uuid,
        issue_date=getdate(record.posting_date).isoformat(),
        issue_time=record.issue_time,
        name=strip(pe.ksa_pp_description or '') or pe.name,
        allocated=gross,
        taxable=zatca_round(gross - vat),
        vat=zatca_round(vat),
        rate=prepayment_tax.rate,
        tax=asdict(prepayment_tax.category),
    )


def get_totals(doc, lines: list[InvoiceLine], deductions: list[PrepaymentDeduction], rate: float) -> Totals:
    taxable = zatca_round(sum(line.net for line in lines))
    # BR-S-09: the category VAT is the rate applied once to the category's taxable amount
    vat = zatca_round(taxable * rate / 100)
    tax_inclusive = zatca_round(taxable + vat)
    prepaid = zatca_round(sum(d.taxable + d.vat for d in deductions))

    if doc.currency == 'SAR':
        vat_in_tax_currency = vat
    elif frappe.get_cached_value('Company', doc.company, 'default_currency') == 'SAR':
        vat_in_tax_currency = zatca_round(abs(flt(doc.base_total_taxes_and_charges)))
    else:
        frappe.throw(
            _('ZATCA needs the VAT total in SAR. Neither the invoice currency {0} nor the company currency is SAR.').format(
                doc.currency
            ),
            title=_('Unsupported Currency'),
        )

    # What the customer owes on this invoice according to ERPNext, before any advance; the payable rounding amount
    # (BT-114) takes ERPNext's rounded total and what two decimals can't express
    grand_total = doc.grand_total if doc.disable_rounded_total else (doc.rounded_total or doc.grand_total)
    payable = zatca_round(abs(flt(grand_total)) - prepaid)
    rounding = zatca_round(payable - (tax_inclusive - prepaid))
    return Totals(
        currency=doc.currency,
        rate=rate,
        taxable=taxable,
        vat=vat,
        vat_in_tax_currency=vat_in_tax_currency,
        tax_inclusive=tax_inclusive,
        prepaid=prepaid,
        rounding=rounding,
        payable=payable,
    )


def _payment_means_code(doc):
    if doc.get('is_pos') and doc.get('payments'):
        return frappe.db.get_value('Mode of Payment', doc.payments[0].mode_of_payment, 'ksa_pp_payment_means_code')
    return None


def generate_final_invoice_xml(doc):
    """Generate, store and attach the final invoice XML of a submitted Sales Invoice that deducts prepayments.

    Returns None when the invoice uses no prepayment, or the company's prepayment invoices are disabled.
    """
    allocations = get_prepayment_allocations(doc)
    if not allocations:
        return None
    if not frappe.db.get_value(SETTINGS_DOCTYPE, {'name': doc.company, 'enabled': 1}):
        return None
    settings = frappe.get_cached_doc(SETTINGS_DOCTYPE, doc.company)

    invoice_tax = get_invoice_tax(doc)
    lines = get_lines(doc, invoice_tax.rate)
    deductions = [
        get_deduction(doc, payment_entry, allocated, len(lines) + n, invoice_tax)
        for n, (payment_entry, allocated) in enumerate(allocations.items(), start=1)
    ]
    totals = get_totals(doc, lines, deductions, invoice_tax.rate)

    buyer = get_buyer(doc.customer)
    invoice_type = get_invoice_type(settings.invoice_mode, buyer)
    if invoice_type == 'Standard':
        validate_standard_buyer(buyer, doc.customer)

    counter, previous_hash = lock_chain(settings.name)
    invoice_uuid = str(uuid.uuid4())
    issue_date = getdate(doc.posting_date).isoformat()
    context = {
        'invoice': {
            'id': doc.name,
            'uuid': invoice_uuid,
            'issue_date': issue_date,
            # Not get_time_str: it drops leading zeros (0:4:5), which ZATCA can't parse
            'issue_time': get_time(doc.posting_time).strftime('%H:%M:%S'),
            'type_code': TAX_INVOICE_CODE,
            'transaction_code': STANDARD_TRANSACTION_CODE if invoice_type == 'Standard' else SIMPLIFIED_TRANSACTION_CODE,
            'counter': counter,
            'previous_hash': previous_hash,
            'order_reference': strip(doc.po_no or '') or None,
            # BR-KSA-15: a standard tax invoice has a supply date
            'supply_date': issue_date if invoice_type == 'Standard' else None,
            'payment_means_code': _payment_means_code(doc) or None,
        },
        'seller': get_seller_context(settings),
        'buyer': get_buyer_context(buyer),
        'tax': asdict(invoice_tax.category),
        'totals': asdict(totals),
        'lines': [asdict(line) for line in lines],
        'prepayments': [asdict(d) for d in deductions],
    }
    xml = render_invoice_xml(context, FINAL_TEMPLATE_NAME)

    record = frappe.get_doc(
        {
            'doctype': FINAL_RECORD_DOCTYPE,
            'sales_invoice': doc.name,
            'company': doc.company,
            'customer': doc.customer,
            'settings': settings.name,
            'posting_date': doc.posting_date,
            'issue_time': context['invoice']['issue_time'],
            'invoice_type': invoice_type,
            'invoice_type_code': TAX_INVOICE_CODE,
            'invoice_counter': counter,
            'uuid': invoice_uuid,
            'previous_invoice_hash': previous_hash,
            'invoice_hash': invoice_hash(xml),
            'currency': totals.currency,
            'taxable_amount': totals.taxable,
            'vat_amount': totals.vat,
            'total_amount': totals.tax_inclusive,
            'prepaid_amount': totals.prepaid,
            'payable_amount': totals.payable,
            'vat_rate': totals.rate,
            'tax_category_code': invoice_tax.category.code,
            'prepayments': [
                {
                    'payment_entry': d.payment_entry,
                    'prepayment_uuid': d.uuid,
                    'allocated_amount': d.allocated,
                    'taxable_amount': d.taxable,
                    'vat_amount': d.vat,
                }
                for d in deductions
            ],
            'invoice_xml': xml,
        }
    )
    record.insert(ignore_permissions=True)
    record.db_set('xml_file', attach_xml(doc, xml))
    return record
