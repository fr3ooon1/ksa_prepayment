"""bench --site <site> run-tests --app ksa_prepayment

These tests build documents in memory and write nothing to the database.
"""

import frappe
from frappe.tests.utils import FrappeTestCase
from lxml import etree

from ksa_prepayment import INITIAL_PREVIOUS_INVOICE_HASH
from ksa_prepayment.prepayment.advance_vat import release_amount
from ksa_prepayment.prepayment.amounts import get_amounts, validate_tax_rows, validate_vat_matches_rate
from ksa_prepayment.prepayment.builder import Buyer, build_context, get_invoice_type
from ksa_prepayment.prepayment.invoice_xml import invoice_hash, render_invoice_xml
from ksa_prepayment.prepayment.tax_category import TemplateTax, map_zatca_category

NS = {
    'inv': 'urn:oasis:names:specification:ubl:schema:xsd:Invoice-2',
    'cac': 'urn:oasis:names:specification:ubl:schema:xsd:CommonAggregateComponents-2',
    'cbc': 'urn:oasis:names:specification:ubl:schema:xsd:CommonBasicComponents-2',
}


def payment_entry(paid, vat, currency='SAR', base_vat=None, **tax_row):
    row = frappe._dict(charge_type='On Paid Amount', add_deduct_tax='Add', included_in_paid_amount=1)
    row.update(tax_row)
    return frappe._dict(
        paid_amount=paid,
        total_taxes_and_charges=vat,
        base_total_taxes_and_charges=vat if base_vat is None else base_vat,
        paid_from_account_currency=currency,
        sales_taxes_and_charges_template='KSA VAT 15%',
        taxes=[row],
    )


SETTINGS = frappe._dict(
    seller_name='Seller & Co',
    vat_registration_number='399999999900003',
    seller_id_type='CRN',
    seller_id='1010010000',
    street='King Fahd Road',
    additional_street='',
    building_number='1234',
    district='Al Olaya',
    city='Riyadh',
    postal_code='12345',
    province='',
    country_code='sa',
)


def render(amounts, buyer=None, category=None, invoice_type='Simplified', counter=1, previous_hash=None):
    doc = frappe._dict(
        name='ACC-PAY-2026-00001',
        posting_date='2026-12-19',
        ksa_pp_posting_time='9:05:07',
        mode_of_payment=None,
        ksa_pp_description='Deposit <first> & only',
    )
    context = build_context(
        doc,
        SETTINGS,
        TemplateTax('KSA VAT 15%', amounts.rate, category or map_zatca_category('Standard rate')),
        amounts,
        buyer or Buyer(name='Walk-in & <Customer>'),
        invoice_type,
        counter,
        previous_hash or INITIAL_PREVIOUS_INVOICE_HASH,
        '8e6d6a1c-0000-4000-8000-000000000001',
    )
    return render_invoice_xml(context)


def text(root, path):
    return root.find(path, NS).text


class TestAmounts(FrappeTestCase):
    def test_vat_inclusive_split(self):
        amounts = get_amounts(payment_entry(10000, 1304.35), 15, 'SAR')
        self.assertEqual((amounts.total, amounts.taxable, amounts.vat), (10000, 8695.65, 1304.35))
        validate_vat_matches_rate(amounts)

    def test_deduct_tax_is_negative_in_erpnext(self):
        # Actual + Deduct: ERPNext stores total_taxes_and_charges as a negative amount
        amounts = get_amounts(payment_entry(10000, -1304.35), 15, 'SAR')
        self.assertEqual((amounts.taxable, amounts.vat), (8695.65, 1304.35))

    def test_split_adds_up_when_rate_cannot_be_exact(self):
        # 869.57 * 15% = 130.4355: no two decimal split of 1000 is exact; the VAT stays ERPNext's 130.43
        amounts = get_amounts(payment_entry(1000, 130.43), 15, 'SAR')
        self.assertEqual((amounts.taxable, amounts.vat), (869.57, 130.43))
        validate_vat_matches_rate(amounts)

    def test_vat_charged_on_top_is_refused(self):
        # On Paid Amount without Considered In Paid Amount: 15% of 10,000 on top of a VAT inclusive amount
        with self.assertRaises(frappe.ValidationError):
            validate_vat_matches_rate(get_amounts(payment_entry(10000, 1500), 15, 'SAR'))

    def test_foreign_currency_takes_vat_in_sar_from_base(self):
        amounts = get_amounts(payment_entry(1000, 130.43, currency='USD', base_vat=489.11), 15, 'SAR')
        self.assertEqual((amounts.vat, amounts.vat_in_tax_currency), (130.43, 489.11))


class TestTaxRows(FrappeTestCase):
    def test_allowed_setups(self):
        validate_tax_rows(payment_entry(10000, 1304.35))
        validate_tax_rows(
            payment_entry(10000, -1304.35, charge_type='Actual', add_deduct_tax='Deduct', included_in_paid_amount=0)
        )

    def test_refused_setups(self):
        refused = [
            dict(included_in_paid_amount=0),
            dict(add_deduct_tax='Deduct', included_in_paid_amount=0),
            dict(charge_type='Actual', add_deduct_tax='Add', included_in_paid_amount=0),
            dict(charge_type='Actual', add_deduct_tax='Deduct', included_in_paid_amount=1),
        ]
        for row in refused:
            with self.subTest(row=row), self.assertRaises(frappe.ValidationError):
                validate_tax_rows(payment_entry(10000, 1304.35, **row))

    def test_exactly_one_row(self):
        doc = payment_entry(10000, 1304.35)
        doc.taxes = doc.taxes * 2
        with self.assertRaises(frappe.ValidationError):
            validate_tax_rows(doc)

    def test_template_is_mandatory(self):
        doc = payment_entry(10000, 1304.35)
        doc.sales_taxes_and_charges_template = None
        with self.assertRaises(frappe.ValidationError):
            validate_tax_rows(doc)


class TestCategories(FrappeTestCase):
    def test_mapping(self):
        self.assertEqual(map_zatca_category('Standard rate').code, 'S')
        zero = map_zatca_category('Zero rated goods || Export of goods')
        self.assertEqual((zero.code, zero.reason_code), ('Z', 'VATEX-SA-32'))
        manual = map_zatca_category(
            'Services outside scope of tax / Not subject to VAT || {manual entry}', 'Out of scope'
        )
        self.assertEqual((manual.code, manual.reason_code, manual.reason), ('O', 'VATEX-SA-OOS', 'Out of scope'))
        financial = map_zatca_category(
            'Exempt from Tax || Financial services mentioned in Article 29 of the VAT Regulations'
        )
        self.assertEqual((financial.code, financial.reason_code, financial.reason), ('E', 'VATEX-SA-29', 'الخدمات المالية'))

    def test_invoice_type(self):
        self.assertEqual(get_invoice_type('Let the system decide (both)', Buyer(name='x')), 'Simplified')
        self.assertEqual(get_invoice_type('Let the system decide (both)', Buyer(name='x', vat_number='3' * 15)), 'Standard')
        self.assertEqual(
            get_invoice_type('Let the system decide (both)', Buyer(name='x', id_type='CRN', id_value='1')), 'Standard'
        )
        self.assertEqual(get_invoice_type('Simplified Tax Invoices', Buyer(name='x', vat_number='3' * 15)), 'Simplified')


class TestXml(FrappeTestCase):
    def test_totals_and_escaping(self):
        xml = render(get_amounts(payment_entry(10000, 1304.35), 15, 'SAR'))
        root = etree.fromstring(xml.encode())
        self.assertEqual(text(root, 'cbc:InvoiceTypeCode'), '386')
        self.assertEqual(root.find('cbc:InvoiceTypeCode', NS).get('name'), '0200000')
        self.assertEqual(text(root, 'cac:LegalMonetaryTotal/cbc:TaxExclusiveAmount'), '8695.65')
        self.assertEqual(text(root, 'cac:LegalMonetaryTotal/cbc:TaxInclusiveAmount'), '10000.00')
        self.assertEqual(text(root, 'cac:LegalMonetaryTotal/cbc:PayableAmount'), '10000.00')
        self.assertEqual(text(root, 'cac:InvoiceLine/cac:TaxTotal/cbc:TaxAmount'), '1304.35')
        self.assertEqual(text(root, 'cac:InvoiceLine/cac:TaxTotal/cbc:RoundingAmount'), '10000.00')
        self.assertEqual(text(root, 'cac:InvoiceLine/cac:Item/cbc:Name'), 'Deposit <first> & only')
        self.assertEqual(
            text(root, 'cac:AccountingCustomerParty/cac:Party/cac:PartyLegalEntity/cbc:RegistrationName'),
            'Walk-in & <Customer>',
        )
        # A buyer without an address gets no empty PostalAddress
        self.assertIsNone(root.find('cac:AccountingCustomerParty/cac:Party/cac:PostalAddress', NS))

    def test_hash_is_pinned(self):
        # The hash the ZATCA CLI (zatca-cli 2.10.0 `sign`) reports for this document. Any change to the template
        # changes it: re-check it with the CLI, then update it here.
        xml = render(get_amounts(payment_entry(10000, 1304.35), 15, 'SAR'))
        self.assertEqual(invoice_hash(xml), 'WOtclU+XplJ/fxKxP0KxUB7tqHc/W4cmE1uCJStXRMc=')

    def test_chain_fields(self):
        xml = render(get_amounts(payment_entry(10000, 1304.35), 15, 'SAR'), counter=7, previous_hash='abc=')
        root = etree.fromstring(xml.encode())
        refs = {
            ref.find('cbc:ID', NS).text: ref for ref in root.findall('cac:AdditionalDocumentReference', NS)
        }
        self.assertEqual(refs['ICV'].find('cbc:UUID', NS).text, '7')
        self.assertEqual(refs['PIH'].find('cac:Attachment/cbc:EmbeddedDocumentBinaryObject', NS).text, 'abc=')


class TestVatRelease(FrappeTestCase):
    def test_one_invoice_takes_all(self):
        self.assertEqual(release_amount(vat=130.43, paid=1000, invoiced=1000, released=0), 130.43)

    def test_partial_invoices_add_up_exactly(self):
        vat, paid, released = 130.43, 1000, 0.0
        steps = []
        for invoiced in (333.33, 666.66, 1000):
            amount = release_amount(vat=vat, paid=paid, invoiced=invoiced, released=released)
            steps.append(amount)
            released = round(released + amount, 2)
        self.assertEqual(steps, [43.48, 43.47, 43.48])
        self.assertEqual(released, 130.43)

    def test_never_more_than_left(self):
        self.assertEqual(release_amount(vat=130.43, paid=1000, invoiced=1000, released=130.43), 0)
        self.assertEqual(release_amount(vat=130.43, paid=1000, invoiced=0, released=0), 0)


class TestFinalInvoiceXml(FrappeTestCase):
    def render_final(self):
        from ksa_prepayment.prepayment.invoice_xml import FINAL_TEMPLATE_NAME

        standard = map_zatca_category('Standard rate')
        context = {
            'invoice': {
                'id': 'ACC-SINV-2026-00001', 'uuid': '8e6d6a1c-0000-4000-8000-000000000002',
                'issue_date': '2026-12-29', 'issue_time': '10:05:07', 'type_code': '388',
                'transaction_code': '0100000', 'counter': 2, 'previous_hash': 'abc=', 'order_reference': None,
                'supply_date': '2026-12-29', 'payment_means_code': None,
            },
            'seller': {'name': 'Seller', 'vat_number': '399999999900003', 'id_type': 'CRN', 'id_value': '1010010000',
                       'street': 'King Fahd Road', 'additional_street': None, 'building_number': '1234',
                       'district': 'Al Olaya', 'city': 'Riyadh', 'postal_code': '12345', 'province': None,
                       'country_code': 'SA'},
            'buyer': {'name': 'Buyer & Co', 'vat_number': '300000000000003', 'id_type': None, 'id_value': None,
                      'has_address': False},
            'tax': {'code': standard.code, 'reason_code': None, 'reason': None},
            'totals': {'currency': 'SAR', 'rate': 15.0, 'taxable': 5000.0, 'vat': 750.0, 'vat_in_tax_currency': 750.0,
                       'tax_inclusive': 5750.0, 'prepaid': 1000.0, 'rounding': 0.0, 'payable': 4750.0},
            'lines': [{'idx': 1, 'qty': 2.5, 'name': 'Chair <oak>', 'net': 5000.0, 'vat': 750.0, 'total': 5750.0}],
            'prepayments': [{'idx': 2, 'payment_entry': 'ACC-PAY-2026-00001', 'uuid': 'u-1', 'issue_date': '2026-12-19',
                             'issue_time': '09:05:07', 'name': 'Deposit', 'allocated': 1000.0, 'taxable': 869.57,
                             'vat': 130.43, 'rate': 15.0,
                             'tax': {'code': 'S', 'reason_code': None, 'reason': None}}],
        }
        return etree.fromstring(render_invoice_xml(context, FINAL_TEMPLATE_NAME).encode())

    def test_prepayment_deducted(self):
        root = self.render_final()
        self.assertEqual(text(root, 'cbc:InvoiceTypeCode'), '388')
        self.assertEqual(text(root, 'cac:Delivery/cbc:ActualDeliveryDate'), '2026-12-29')
        self.assertEqual(text(root, 'cac:LegalMonetaryTotal/cbc:TaxInclusiveAmount'), '5750.00')
        self.assertEqual(text(root, 'cac:LegalMonetaryTotal/cbc:PrepaidAmount'), '1000.00')
        self.assertEqual(text(root, 'cac:LegalMonetaryTotal/cbc:PayableAmount'), '4750.00')
        self.assertIsNone(root.find('cac:LegalMonetaryTotal/cbc:PayableRoundingAmount', NS))
        item, prepayment = root.findall('cac:InvoiceLine', NS)
        self.assertEqual(text(item, 'cbc:InvoicedQuantity'), '2.50')
        self.assertEqual(text(item, 'cac:Item/cbc:Name'), 'Chair <oak>')
        # BR-KSA-82: the prepayment line has zero amounts; BR-KSA-74: it references a 386
        self.assertEqual(text(prepayment, 'cbc:LineExtensionAmount'), '0.00')
        self.assertEqual(text(prepayment, 'cac:TaxTotal/cbc:TaxAmount'), '0.00')
        self.assertEqual(text(prepayment, 'cac:Price/cbc:PriceAmount'), '0.00')
        self.assertEqual(text(prepayment, 'cac:DocumentReference/cbc:ID'), 'ACC-PAY-2026-00001')
        self.assertEqual(text(prepayment, 'cac:DocumentReference/cbc:DocumentTypeCode'), '386')
        self.assertEqual(text(prepayment, 'cac:TaxTotal/cac:TaxSubtotal/cbc:TaxableAmount'), '869.57')
        self.assertEqual(text(prepayment, 'cac:TaxTotal/cac:TaxSubtotal/cbc:TaxAmount'), '130.43')

    def test_quantity_format(self):
        from ksa_prepayment.prepayment.invoice_xml import _quantity

        self.assertEqual([_quantity(q) for q in (1, 2.5, 0.125, 3.0)], ['1.00', '2.50', '0.125', '3.00'])
