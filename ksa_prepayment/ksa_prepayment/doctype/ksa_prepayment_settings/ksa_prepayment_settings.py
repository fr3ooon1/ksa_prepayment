# Copyright (c) 2026, dynamic business solutions and contributors
# For license information, please see license.txt

import re

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import strip


class KSAPrepaymentSettings(Document):
    # begin: auto-generated types
    # This code is auto-generated. Do not modify anything in this block.

    from typing import TYPE_CHECKING

    if TYPE_CHECKING:
        from frappe.types import DF

        additional_street: DF.Data | None
        advance_vat_account: DF.Link
        block_cancellation: DF.Check
        building_number: DF.Data
        city: DF.Data
        company: DF.Link
        country_code: DF.Data
        district: DF.Data
        enabled: DF.Check
        invoice_mode: DF.Literal['Let the system decide (both)', 'Simplified Tax Invoices', 'Standard Tax Invoices']
        postal_code: DF.Data
        province: DF.Data | None
        seller_id: DF.Data
        seller_id_type: DF.Literal['CRN', 'MOM', 'MLS', '700', 'SAG', 'OTH']
        seller_name: DF.Data
        street: DF.Data
        vat_registration_number: DF.Data
    # end: auto-generated types

    def validate(self):
        for fieldname in (
            'seller_name',
            'vat_registration_number',
            'seller_id',
            'street',
            'additional_street',
            'building_number',
            'district',
            'city',
            'postal_code',
            'province',
            'country_code',
        ):
            self.set(fieldname, strip(self.get(fieldname) or ''))
        self.country_code = self.country_code.upper()

        # The ZATCA rules each check enforces
        messages = []
        if not re.fullmatch(r'3\d{13}3', self.vat_registration_number):
            messages.append(_('VAT Registration Number must be 15 digits, starting and ending with 3 (BR-KSA-39/40).'))
        if not re.fullmatch(r'[A-Za-z0-9]+', self.seller_id):
            messages.append(_('Seller ID must contain letters and digits only (BR-KSA-08).'))
        if not re.fullmatch(r'\d{4}', self.building_number):
            messages.append(_('Building Number must be 4 digits (BR-KSA-37).'))
        if self.country_code == 'SA' and not re.fullmatch(r'\d{5}', self.postal_code):
            messages.append(_('Postal Code must be 5 digits (BR-KSA-66).'))
        if not re.fullmatch(r'[A-Z]{2}', self.country_code):
            messages.append(_('Country Code must be a 2 letter ISO code, such as SA.'))
        if messages:
            frappe.throw('<br>'.join(messages), title=_('Invalid Seller Details'))

        self.validate_advance_vat_account()

    def validate_advance_vat_account(self):
        if not self.advance_vat_account:
            return
        company, is_group, currency = frappe.db.get_value(
            'Account', self.advance_vat_account, ['company', 'is_group', 'account_currency']
        )
        company_currency = frappe.get_cached_value('Company', self.company, 'default_currency')
        if company != self.company or is_group or currency != company_currency:
            frappe.throw(
                _('VAT on Advances Account must be a ledger (not group) account of company {0}, in {1}.').format(
                    frappe.bold(self.company), company_currency
                ),
                title=_('Invalid VAT on Advances Account'),
            )
