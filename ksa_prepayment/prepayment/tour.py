"""The guided tour of a prepayment Payment Entry (Prepayment Guide > Show Me On The Form).

The Form Tour is created from code after the custom fields, not shipped as a standard JSON record: Form Tour's
before_save looks every step's field up, and standard records are synced before after_install adds the custom
fields, which would break a fresh install. Its module is this app's, so uninstalling removes it.
"""

import frappe

from ksa_prepayment.install import MODULE

TOUR_NAME = 'Prepayment Invoice'


def get_steps() -> list[dict]:
    return [
        {
            'fieldname': 'payment_type',
            'title': 'Payment Type',
            'description': 'Choose <b>Receive</b>: the customer is paying you.',
            'next_step_condition': 'eval:doc.payment_type == "Receive"',
        },
        {
            'fieldname': 'party_type',
            'title': 'Party Type',
            'description': 'Choose <b>Customer</b>.',
            'next_step_condition': 'eval:doc.party_type == "Customer"',
        },
        {
            'fieldname': 'party',
            'title': 'Customer',
            'description': 'Pick the customer who paid the advance.',
            'next_step_condition': 'eval:doc.party',
        },
        {
            'fieldname': 'ksa_pp_prepayment_invoice',
            'title': 'Prepayment Invoice',
            'description': 'Tick this box: when you submit, the ZATCA prepayment invoice XML is created and attached '
            'here.',
            'next_step_condition': 'eval:doc.ksa_pp_prepayment_invoice',
        },
        {
            'fieldname': 'ksa_pp_description',
            'title': 'Prepayment Description',
            'description': 'Describe what the advance is for. It is written as the invoice line.',
            'next_step_condition': 'eval:doc.ksa_pp_description',
        },
        {
            'fieldname': 'mode_of_payment',
            'title': 'Mode of Payment',
            'description': 'How the customer paid. It fills <b>Account Paid To</b>; the tour goes on once that '
            'account is set.',
            'next_step_condition': 'eval:doc.paid_to',
        },
        {
            'fieldname': 'paid_amount',
            'title': 'Paid Amount',
            'description': 'What the customer paid, <b>including VAT</b>.',
            'next_step_condition': 'eval:doc.paid_amount > 0',
        },
        {
            'fieldname': 'sales_taxes_and_charges_template',
            'title': 'VAT Template',
            'description': 'Pick your VAT template. Its tax row is added below.',
            'next_step_condition': 'eval:doc.sales_taxes_and_charges_template',
        },
        {
            # One step for the whole row: child-row steps only work when the table has rows as the tour starts,
            # and here the row comes from the template picked a step earlier
            'fieldname': 'taxes',
            'title': 'VAT Row',
            'description': 'Click the row to open it, then set <b>Type</b>: On Paid Amount, <b>Add Or Deduct</b>: Add, '
            'and tick <b>Considered In Paid Amount</b>. For 10,000 at 15%, the VAT becomes 1,304.35.',
            'next_step_condition': 'eval:(doc.taxes || []).length == 1 && doc.taxes[0].charge_type == "On Paid Amount" '
            '&& doc.taxes[0].add_deduct_tax == "Add" && doc.taxes[0].included_in_paid_amount',
        },
    ]


def sync_form_tour():
    if frappe.db.exists('Form Tour', TOUR_NAME):
        tour = frappe.get_doc('Form Tour', TOUR_NAME)
        tour.set('steps', [])
    else:
        tour = frappe.new_doc('Form Tour')
        tour.name = TOUR_NAME

    tour.update(
        {
            'title': TOUR_NAME,
            'reference_doctype': 'Payment Entry',
            'is_standard': 0,
            'module': MODULE,
            'save_on_complete': 1,
        }
    )
    for step in get_steps():
        tour.append(
            'steps',
            {'position': 'Bottom', 'has_next_condition': 1, 'is_table_field': 0, **step},
        )
    tour.flags.ignore_permissions = True
    tour.save()
