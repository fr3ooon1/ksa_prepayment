# Copyright (c) 2026, dynamic business solutions and contributors
# For license information, please see license.txt

from frappe.model.document import Document


class FinalInvoicePrepayment(Document):
    # begin: auto-generated types
    # This code is auto-generated. Do not modify anything in this block.

    from typing import TYPE_CHECKING

    if TYPE_CHECKING:
        from frappe.types import DF

        allocated_amount: DF.Currency
        parent: DF.Data
        parentfield: DF.Data
        parenttype: DF.Data
        payment_entry: DF.Link | None
        prepayment_uuid: DF.Data | None
        taxable_amount: DF.Currency
        vat_amount: DF.Currency
    # end: auto-generated types

    pass
