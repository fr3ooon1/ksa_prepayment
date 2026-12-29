# Copyright (c) 2026, dynamic business solutions and contributors
# For license information, please see license.txt

from frappe.model.document import Document


class PrepaymentVATRelease(Document):
    # begin: auto-generated types
    # This code is auto-generated. Do not modify anything in this block.

    from typing import TYPE_CHECKING

    if TYPE_CHECKING:
        from frappe.types import DF

        amount: DF.Currency
        journal_entry: DF.Link | None
        parent: DF.Data
        parentfield: DF.Data
        parenttype: DF.Data
        posting_date: DF.Date | None
        sales_invoice: DF.Link | None
    # end: auto-generated types

    pass
