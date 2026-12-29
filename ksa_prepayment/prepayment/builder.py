"""Collect a prepayment Payment Entry's data, render its XML and store it."""

from __future__ import annotations

import re
import uuid
from dataclasses import asdict, dataclass
from typing import Literal, Optional

import frappe
from frappe import _
from frappe.utils import get_link_to_form, get_time, get_url_to_list, getdate, strip

from ksa_prepayment import (
    INITIAL_PREVIOUS_INVOICE_HASH,
    PREPAYMENT_INVOICE_CODE,
    SIMPLIFIED_TRANSACTION_CODE,
    STANDARD_TRANSACTION_CODE,
)
from ksa_prepayment.prepayment.advance_vat import get_advance_vat_row
from ksa_prepayment.prepayment.amounts import PrepaymentAmounts, get_amounts, validate_vat_matches_rate
from ksa_prepayment.prepayment.invoice_xml import invoice_hash, render_invoice_xml
from ksa_prepayment.prepayment.tax_category import TemplateTax, get_template_tax

SETTINGS_DOCTYPE = 'KSA Prepayment Settings'
RECORD_DOCTYPE = 'Prepayment Invoice XML'
FINAL_RECORD_DOCTYPE = 'Final Invoice XML'

InvoiceType = Literal['Simplified', 'Standard']

SAUDI_VAT_NUMBER = re.compile(r'^3\d{13}3$')


@dataclass
class Buyer:
    name: str
    vat_number: Optional[str] = None
    id_type: Optional[str] = None
    id_value: Optional[str] = None
    address_name: Optional[str] = None
    street: Optional[str] = None
    additional_street: Optional[str] = None
    building_number: Optional[str] = None
    district: Optional[str] = None
    city: Optional[str] = None
    postal_code: Optional[str] = None
    province: Optional[str] = None
    country_code: Optional[str] = None

    @property
    def has_address(self) -> bool:
        return any(
            [self.street, self.additional_street, self.building_number, self.district, self.city, self.postal_code]
        )

    @property
    def is_b2b(self) -> bool:
        return bool(self.vat_number or (self.id_type and self.id_value))


def get_enabled_settings(company: str):
    """KSA Prepayment Settings of the company, throwing when there are none or they are disabled."""
    if not frappe.db.exists(SETTINGS_DOCTYPE, company):
        frappe.throw(
            _('Please create {0} for company {1} before issuing prepayment invoices.').format(
                f'<a href="{get_url_to_list(SETTINGS_DOCTYPE)}">{_(SETTINGS_DOCTYPE)}</a>', frappe.bold(company)
            ),
            title=_('Missing KSA Prepayment Settings'),
        )
    settings = frappe.get_cached_doc(SETTINGS_DOCTYPE, company)
    if not settings.enabled:
        frappe.throw(
            _('Prepayment invoices are disabled in {0}.').format(get_link_to_form(SETTINGS_DOCTYPE, company)),
            title=_('Prepayment Invoices Disabled'),
        )
    return settings


def get_tax_and_amounts(doc) -> tuple[TemplateTax, PrepaymentAmounts]:
    template_tax = get_template_tax(doc.sales_taxes_and_charges_template)
    company_currency = frappe.get_cached_value('Company', doc.company, 'default_currency')
    amounts = get_amounts(doc, template_tax.rate, company_currency)
    validate_vat_matches_rate(amounts)
    return template_tax, amounts


def get_buyer(customer_name: str) -> Buyer:
    customer = frappe.get_doc('Customer', customer_name)
    vat_number = strip(customer.get('tax_id') or '') or None
    if vat_number and not SAUDI_VAT_NUMBER.match(vat_number):
        frappe.throw(
            _(
                'Tax ID {0} of customer {1} is not a Saudi VAT number (15 digits, starting and ending with 3). '
                'For other customers, clear Tax ID and set ZATCA Buyer ID instead.'
            ).format(frappe.bold(vat_number), get_link_to_form('Customer', customer.name)),
            title=_('Invalid Customer VAT Number'),
        )

    buyer = Buyer(
        name=customer.customer_name,
        vat_number=vat_number,
        id_type=customer.get('ksa_pp_buyer_id_type') or None,
        id_value=strip(customer.get('ksa_pp_buyer_id') or '') or None,
    )

    address_name = customer.customer_primary_address or frappe.db.get_value(
        'Dynamic Link',
        {'parenttype': 'Address', 'link_doctype': 'Customer', 'link_name': customer.name},
        'parent',
    )
    if address_name:
        address = frappe.get_doc('Address', address_name)
        buyer.address_name = address.name
        buyer.street = strip(address.address_line1 or '') or None
        buyer.additional_street = strip(address.address_line2 or '') or None
        buyer.building_number = strip(address.get('ksa_pp_building_number') or '') or None
        buyer.district = strip(address.get('ksa_pp_district') or '') or None
        buyer.city = strip(address.city or '') or None
        buyer.postal_code = strip(address.pincode or '') or None
        buyer.province = strip(address.state or '') or None
        country_code = frappe.db.get_value('Country', address.country, 'code') if address.country else None
        buyer.country_code = country_code.upper() if country_code else None
    return buyer


def get_invoice_type(invoice_mode: str, buyer: Buyer) -> InvoiceType:
    """Same choice as ksa_compliance: the settings decide, or the buyer's identification does."""
    if invoice_mode == 'Standard Tax Invoices':
        return 'Standard'
    if invoice_mode == 'Simplified Tax Invoices':
        return 'Simplified'
    return 'Standard' if buyer.is_b2b else 'Simplified'


def validate_standard_buyer(buyer: Buyer, customer_name: str) -> None:
    """A standard (B2B) invoice needs the buyer's identification and address (BR-KSA-63 for Saudi buyers)."""
    customer_link = get_link_to_form('Customer', customer_name)
    if not buyer.is_b2b:
        frappe.throw(
            _('Customer {0} needs a VAT number in Tax ID, or a ZATCA Buyer ID, for a standard invoice.').format(
                customer_link
            ),
            title=_('Missing Buyer Identification'),
        )
    if not buyer.address_name:
        frappe.throw(
            _('Customer address is mandatory for a standard invoice; please add an address to customer {0}.').format(
                customer_link
            ),
            title=_('Address Not Found'),
        )

    messages = []
    if not buyer.country_code:
        messages.append(_('Please set the country on the customer address.'))
    if buyer.country_code == 'SA':
        if not buyer.street:
            messages.append(_('Please set Address Line 1 on the customer address.'))
        if not (buyer.building_number and re.fullmatch(r'\d{4}', buyer.building_number)):
            messages.append(_('Please set a 4 digit Building Number on the customer address.'))
        if not buyer.city:
            messages.append(_('Please set the city on the customer address.'))
        if not (buyer.postal_code and re.fullmatch(r'\d{5}', buyer.postal_code)):
            messages.append(_('Please set a 5 digit postal code on the customer address.'))
        if not buyer.district:
            messages.append(_('Please set the District on the customer address.'))
    if messages:
        messages.append(get_link_to_form('Address', buyer.address_name, _('Update Address')))
        frappe.throw('<hr>'.join(messages), title=_('Invalid Customer Address'))


def get_seller_context(settings) -> dict:
    return {
        'name': settings.seller_name,
        'vat_number': settings.vat_registration_number,
        'id_type': settings.seller_id_type,
        'id_value': settings.seller_id,
        'street': settings.street,
        'additional_street': settings.additional_street or None,
        'building_number': settings.building_number,
        'district': settings.district,
        'city': settings.city,
        'postal_code': settings.postal_code,
        'province': settings.province or None,
        'country_code': (settings.country_code or 'SA').upper(),
    }


def get_buyer_context(buyer: Buyer) -> dict:
    context = asdict(buyer)
    context['has_address'] = buyer.has_address
    return context


def build_context(
    doc,
    settings,
    template_tax: TemplateTax,
    amounts: PrepaymentAmounts,
    buyer: Buyer,
    invoice_type: InvoiceType,
    counter: int,
    previous_hash: str,
    invoice_uuid: str,
) -> dict:
    payment_means_code = None
    if doc.mode_of_payment:
        payment_means_code = frappe.db.get_value('Mode of Payment', doc.mode_of_payment, 'ksa_pp_payment_means_code')

    buyer_context = get_buyer_context(buyer)
    return {
        'invoice': {
            'id': doc.name,
            'uuid': invoice_uuid,
            'issue_date': getdate(doc.posting_date).isoformat(),
            # Not get_time_str: it drops leading zeros (0:4:5), which ZATCA can't parse
            'issue_time': get_time(doc.ksa_pp_posting_time).strftime('%H:%M:%S'),
            'type_code': PREPAYMENT_INVOICE_CODE,
            'transaction_code': STANDARD_TRANSACTION_CODE if invoice_type == 'Standard' else SIMPLIFIED_TRANSACTION_CODE,
            'counter': counter,
            'previous_hash': previous_hash,
            'payment_means_code': payment_means_code or None,
        },
        'seller': get_seller_context(settings),
        'buyer': buyer_context,
        'tax': asdict(template_tax.category),
        'amounts': asdict(amounts),
        'line': {'name': strip(doc.ksa_pp_description or '') or doc.name},
    }


def lock_chain(settings_name: str) -> tuple[int, str]:
    """Lock the company's invoice chain until the transaction ends, and return the next ICV and the PIH.

    Prepayment and final invoices share one chain. Locking reads see the latest committed rows, so two documents
    submitted at the same time can't take the same counter, whatever the isolation level.
    """
    frappe.db.sql(f'select name from `tab{SETTINGS_DOCTYPE}` where name = %s for update', settings_name)
    last = []
    for doctype in (RECORD_DOCTYPE, FINAL_RECORD_DOCTYPE):
        last += frappe.db.sql(
            f"""select invoice_counter, invoice_hash from `tab{doctype}`
            where settings = %s order by invoice_counter desc limit 1 for update""",
            settings_name,
            as_dict=True,
        )
    if not last:
        return 1, INITIAL_PREVIOUS_INVOICE_HASH
    latest = max(last, key=lambda row: row.invoice_counter)
    return latest.invoice_counter + 1, latest.invoice_hash


def attach_xml(doc, xml: str) -> str:
    """Attach the XML to the document as a private file and return its URL."""
    file = frappe.get_doc(
        {
            'doctype': 'File',
            'file_name': f'{doc.name}.xml',
            'attached_to_doctype': doc.doctype,
            'attached_to_name': doc.name,
            'is_private': 1,
            'content': xml,
        }
    )
    file.insert(ignore_permissions=True)
    return file.file_url


def generate_prepayment_xml(doc):
    """Generate, store and attach the prepayment invoice XML of a submitted Payment Entry."""
    settings = get_enabled_settings(doc.company)
    template_tax, amounts = get_tax_and_amounts(doc)
    buyer = get_buyer(doc.party)
    invoice_type = get_invoice_type(settings.invoice_mode, buyer)
    if invoice_type == 'Standard':
        validate_standard_buyer(buyer, doc.party)

    counter, previous_hash = lock_chain(settings.name)
    invoice_uuid = str(uuid.uuid4())
    context = build_context(
        doc, settings, template_tax, amounts, buyer, invoice_type, counter, previous_hash, invoice_uuid
    )
    xml = render_invoice_xml(context)
    advance_vat_row = get_advance_vat_row(doc)

    record = frappe.get_doc(
        {
            'doctype': RECORD_DOCTYPE,
            'payment_entry': doc.name,
            'company': doc.company,
            'customer': doc.party,
            'settings': settings.name,
            'posting_date': doc.posting_date,
            'issue_time': context['invoice']['issue_time'],
            'invoice_type': invoice_type,
            'invoice_type_code': PREPAYMENT_INVOICE_CODE,
            'invoice_counter': counter,
            'uuid': invoice_uuid,
            'previous_invoice_hash': previous_hash,
            'invoice_hash': invoice_hash(xml),
            'currency': amounts.currency,
            'taxable_amount': amounts.taxable,
            'vat_amount': amounts.vat,
            'total_amount': amounts.total,
            'vat_rate': amounts.rate,
            'tax_category_code': template_tax.category.code,
            'vat_account': doc.taxes[0].account_head,
            'advance_vat_account': advance_vat_row.account if advance_vat_row else None,
            'advance_vat_amount': advance_vat_row.amount if advance_vat_row else 0,
            'invoice_xml': xml,
        }
    )
    record.insert(ignore_permissions=True)
    record.db_set('xml_file', attach_xml(doc, xml))
    return record
