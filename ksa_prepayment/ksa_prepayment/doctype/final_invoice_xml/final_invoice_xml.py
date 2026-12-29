# Copyright (c) 2026, dynamic business solutions and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document


class FinalInvoiceXML(Document):
    # begin: auto-generated types
    # This code is auto-generated. Do not modify anything in this block.

    from typing import TYPE_CHECKING

    if TYPE_CHECKING:
        from frappe.types import DF

        from ksa_prepayment.ksa_prepayment.doctype.final_invoice_prepayment.final_invoice_prepayment import (
            FinalInvoicePrepayment,
        )

        company: DF.Link | None
        currency: DF.Link | None
        customer: DF.Link | None
        invoice_counter: DF.Int
        invoice_hash: DF.Data | None
        invoice_type: DF.Literal['Simplified', 'Standard']
        invoice_type_code: DF.Data | None
        invoice_xml: DF.LongText | None
        issue_time: DF.Data | None
        payable_amount: DF.Currency
        posting_date: DF.Date | None
        prepaid_amount: DF.Currency
        prepayments: DF.Table[FinalInvoicePrepayment]
        previous_invoice_hash: DF.Data | None
        sales_invoice: DF.Link
        settings: DF.Link | None
        tax_category_code: DF.Data | None
        taxable_amount: DF.Currency
        total_amount: DF.Currency
        uuid: DF.Data | None
        vat_amount: DF.Currency
        vat_rate: DF.Percent
        xml_file: DF.Attach | None
    # end: auto-generated types

    def on_trash(self):
        # The next invoice takes its counter and previous hash from the last record of the chain
        if not frappe.flags.in_uninstall:
            frappe.throw(_('Final Invoice XML records cannot be deleted; they form the invoice chain.'))


@frappe.whitelist()
def download_xml(sales_invoice: str):
    """Download the final invoice XML of a Sales Invoice."""
    record = frappe.get_doc('Final Invoice XML', {'sales_invoice': sales_invoice})
    record.check_permission('read')

    frappe.response.filename = f'{record.sales_invoice}.xml'
    frappe.response.filecontent = record.invoice_xml
    frappe.response.type = 'download'
    frappe.response.display_content_as = 'attachment'
