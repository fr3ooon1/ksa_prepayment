"""Create a prepayment Payment Entry from a Sales Order (Sales Order > Create > Prepayment Invoice)."""

import frappe
from erpnext.accounts.doctype.payment_entry.payment_entry import get_payment_entry
from erpnext.accounts.doctype.sales_invoice.sales_invoice import get_bank_cash_account
from erpnext.accounts.utils import get_account_currency
from frappe import _
from frappe.utils import flt, fmt_money, nowdate, nowtime, strip

from ksa_prepayment.prepayment.advance_vat import set_advance_vat_deduction
from ksa_prepayment.prepayment.builder import get_enabled_settings
from ksa_prepayment.prepayment.tax_category import get_template_tax


def get_amount_to_collect(so) -> float:
    """What is left to collect on the order, VAT included, in the order's currency.

    Prepayments made with this app credit the order with the whole amount paid. Older ones credited it with the
    paid amount minus the VAT (10,000 paid at 15% showed as 8,695.65): each allocation is grossed up by its Payment
    Entry's paid amount over what the customer was credited, which is 1 for the current ones.
    """
    total = so.grand_total if so.disable_rounded_total else (so.rounded_total or so.grand_total)
    rows = frappe.db.sql(
        """
        select ref.allocated_amount, pe.paid_amount, pe.total_allocated_amount, pe.unallocated_amount
        from `tabPayment Entry Reference` ref
        join `tabPayment Entry` pe on pe.name = ref.parent
        where ref.reference_doctype = 'Sales Order' and ref.reference_name = %s and pe.docstatus = 1
        """,
        so.name,
        as_dict=True,
    )
    collected = 0.0
    for row in rows:
        credited = flt(row.total_allocated_amount) + flt(row.unallocated_amount)
        ratio = flt(row.paid_amount) / credited if credited > 0 else 1
        collected += flt(row.allocated_amount) * ratio
    return flt(total - collected, so.precision('grand_total'))


@frappe.whitelist()
def get_prepayment_defaults(sales_order: str) -> dict:
    so = frappe.get_doc('Sales Order', sales_order)
    so.check_permission('read')
    return {'amount_to_collect': get_amount_to_collect(so)}


@frappe.whitelist()
def make_prepayment_entry(
    sales_order: str,
    amount: float,
    sales_taxes_and_charges_template: str | None = None,
    mode_of_payment: str | None = None,
    description: str | None = None,
):
    """Return a draft Payment Entry that collects `amount` (VAT included) in advance against the Sales Order.

    The tax row is always "On Paid Amount, Add, Considered In Paid Amount": ERPNext computes the VAT inside the
    paid amount and credits it to the VAT account. The order is credited with the whole amount, and the prepayment
    invoice XML is generated on submit.
    """
    so = frappe.get_doc('Sales Order', sales_order)
    so.check_permission('read')
    frappe.has_permission('Payment Entry', 'create', throw=True)

    if so.docstatus != 1 or so.status in ('Closed', 'On Hold', 'Completed'):
        frappe.throw(_('Sales Order {0} must be submitted and open.').format(so.name))
    settings = get_enabled_settings(so.company)

    template = sales_taxes_and_charges_template or so.taxes_and_charges
    if not template:
        frappe.throw(_('Please choose a Sales Taxes and Charges Template for the prepayment VAT.'))
    template_tax = get_template_tax(template)
    tax_row = frappe.get_all(
        'Sales Taxes and Charges',
        filters={'parent': template, 'parenttype': 'Sales Taxes and Charges Template'},
        fields=['account_head', 'description', 'cost_center'],
        limit=1,
    )[0]

    amount = flt(amount, so.precision('grand_total'))
    to_collect = get_amount_to_collect(so)
    if amount <= 0:
        frappe.throw(_('The prepayment amount must be above 0.'))
    if amount > to_collect:
        frappe.throw(
            _('The prepayment amount {0} is more than what is left to collect on {1}: {2}.').format(
                fmt_money(amount, currency=so.currency), so.name, fmt_money(to_collect, currency=so.currency)
            )
        )

    pe = get_payment_entry('Sales Order', so.name, party_amount=amount)
    pe.posting_date = nowdate()
    pe.ksa_pp_posting_time = nowtime()

    if mode_of_payment:
        pe.mode_of_payment = mode_of_payment
        account = get_bank_cash_account(mode_of_payment, so.company)['account']
        if account != pe.paid_to:
            pe.paid_to = account
            pe.paid_to_account_currency = get_account_currency(account)
            pe.paid_to_account_type = frappe.db.get_value('Account', account, 'account_type')
    if not pe.paid_to:
        frappe.throw(
            _('Pick a Mode of Payment with a default account, or set a default cash account on company {0}.').format(
                so.company
            ),
            title=_('Missing Account'),
        )

    pe.ksa_pp_prepayment_invoice = 1
    pe.ksa_pp_description = strip(description or '') or _('Advance payment for Sales Order {0}').format(so.name)
    pe.sales_taxes_and_charges_template = template
    pe.set('taxes', [])
    pe.append(
        'taxes',
        {
            'charge_type': 'On Paid Amount',
            'add_deduct_tax': 'Add',
            'included_in_paid_amount': 1,
            'account_head': tax_row.account_head,
            'description': tax_row.description,
            'cost_center': tax_row.cost_center or frappe.get_cached_value('Company', so.company, 'cost_center'),
            'rate': template_tax.rate,
        },
    )

    pe.set_exchange_rate()
    pe.set_amounts()
    pe.apply_taxes()
    pe.set_amounts_after_tax()

    # The whole amount, VAT included, goes to the order: the VAT on advance deduction balances it
    for ref in pe.references:
        if ref.reference_doctype == 'Sales Order' and ref.reference_name == so.name:
            ref.allocated_amount = amount
    pe.set_amounts()
    set_advance_vat_deduction(pe, settings)
    return pe
