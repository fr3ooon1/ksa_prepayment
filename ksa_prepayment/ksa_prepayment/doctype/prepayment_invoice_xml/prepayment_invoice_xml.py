# Copyright (c) 2026, dynamic business solutions and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document


class PrepaymentInvoiceXML(Document):
    # begin: auto-generated types
    # This code is auto-generated. Do not modify anything in this block.

    from typing import TYPE_CHECKING

    if TYPE_CHECKING:
        from frappe.types import DF

        from ksa_prepayment.ksa_prepayment.doctype.prepayment_vat_release.prepayment_vat_release import (
            PrepaymentVATRelease,
        )

        advance_vat_account: DF.Link | None
        advance_vat_amount: DF.Currency
        company: DF.Link | None
        currency: DF.Link | None
        customer: DF.Link | None
        invoice_counter: DF.Int
        invoice_hash: DF.Data | None
        invoice_type: DF.Literal['Simplified', 'Standard']
        invoice_type_code: DF.Data | None
        invoice_xml: DF.LongText | None
        issue_time: DF.Data | None
        payment_entry: DF.Link
        posting_date: DF.Date | None
        previous_invoice_hash: DF.Data | None
        settings: DF.Link | None
        tax_category_code: DF.Data | None
        taxable_amount: DF.Currency
        total_amount: DF.Currency
        uuid: DF.Data | None
        vat_account: DF.Link | None
        vat_amount: DF.Currency
        vat_released: DF.Currency
        vat_releases: DF.Table[PrepaymentVATRelease]
        vat_rate: DF.Percent
        xml_file: DF.Attach | None
    # end: auto-generated types

    def validate(self):
        self.vat_released = sum(row.amount for row in self.vat_releases)

    def on_trash(self):
        # The next invoice takes its counter and previous hash from the last record of the chain
        if not frappe.flags.in_uninstall:
            frappe.throw(_('Prepayment Invoice XML records cannot be deleted; they form the invoice chain.'))


@frappe.whitelist()
def download_xml(payment_entry: str):
    """Download the prepayment invoice XML of a Payment Entry."""
    record = frappe.get_doc('Prepayment Invoice XML', {'payment_entry': payment_entry})
    record.check_permission('read')

    frappe.response.filename = f'{record.payment_entry}.xml'
    frappe.response.filecontent = record.invoice_xml
    frappe.response.type = 'download'
    frappe.response.display_content_as = 'attachment'
