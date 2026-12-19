"""Custom fields this app adds to standard doctypes.

Every fieldname starts with ``ksa_pp_`` so that the app can live next to ksa_compliance without sharing its fields:
ticking ksa_compliance's own ``custom_prepayment_invoice`` would also send the Payment Entry to Fatoora. The fields
are tagged with this app's module, so ``bench uninstall-app`` removes them.
"""

from frappe.custom.doctype.custom_field.custom_field import create_custom_fields

MODULE = 'KSA Prepayment'

# Same choices as ksa_compliance's Tax Category > ZATCA Category, so that both apps read the same way.
ZATCA_CATEGORIES = '\n'.join(
    [
        '',
        'Standard rate',
        'Services outside scope of tax / Not subject to VAT || {manual entry}',
        'Exempt from Tax || Financial services mentioned in Article 29 of the VAT Regulations',
        'Exempt from Tax || Life insurance services mentioned in Article 29 of the VAT Regulations',
        'Exempt from Tax || Real estate transactions mentioned in Article 30 of the VAT Regulations',
        'Exempt from Tax || Qualified Supply of Goods in Duty Free area',
        'Zero rated goods || Export of goods',
        'Zero rated goods || Export of services',
        'Zero rated goods || The international transport of Goods',
        'Zero rated goods || International transport of passengers',
        'Zero rated goods || Services directly connected and incidental to a Supply of international passenger '
        'transport',
        'Zero rated goods || Supply of a qualifying means of transport',
        'Zero rated goods || Any services relating to Goods or passenger transportation as defined in article twenty '
        'five of these Regulations',
        'Zero rated goods || Medicines and medical equipment',
        'Zero rated goods || Qualifying metals',
        'Zero rated goods || Private education to citizen',
        'Zero rated goods || Private healthcare to citizen',
        'Zero rated goods || Supply of qualified military goods',
    ]
)

MANUAL_REASON_CATEGORY = 'Services outside scope of tax / Not subject to VAT || {manual entry}'

PREPAYMENT_DESCRIPTION = (
    '<p>On submit, a ZATCA prepayment invoice XML (type 386) is generated and attached to this Payment Entry. '
    'It is <b>not</b> sent to Fatoora.</p>'
    '<p>The paid amount is the prepayment <b>including VAT</b>. Set exactly one tax row from a Sales Taxes and '
    'Charges Template, in one of these two ways:</p>'
    '<ul>'
    '<li><b>On Paid Amount</b>, Add, with <b>Considered In Paid Amount</b> ticked: ERPNext computes the VAT '
    'inside the paid amount.</li>'
    '<li><b>Actual</b>, Deduct, not considered in paid amount, with the VAT typed in: '
    'Paid Amount &minus; Paid Amount &divide; (1 + rate). For 10,000 at 15%: 1,304.35.</li>'
    '</ul>'
)


def get_custom_fields() -> dict[str, list[dict]]:
    prepayment = 'eval:doc.ksa_pp_prepayment_invoice'
    return {
        'Payment Entry': [
            {
                'fieldname': 'ksa_pp_prepayment_invoice',
                'label': 'Prepayment Invoice (ZATCA XML)',
                'fieldtype': 'Check',
                'insert_after': 'payment_order_status',
                'depends_on': 'eval:doc.payment_type == "Receive" && doc.party_type == "Customer"',
                'description': PREPAYMENT_DESCRIPTION,
            },
            {
                'fieldname': 'ksa_pp_description',
                'label': 'Prepayment Description',
                'fieldtype': 'Small Text',
                'insert_after': 'ksa_pp_prepayment_invoice',
                'depends_on': prepayment,
                'mandatory_depends_on': prepayment,
                'description': 'Written as the invoice line item name.',
            },
            {
                'fieldname': 'ksa_pp_posting_time',
                'label': 'Posting Time',
                'fieldtype': 'Time',
                'insert_after': 'posting_date',
                'default': 'now',
                'depends_on': prepayment,
                'description': 'Issue time of the prepayment invoice. Set to the current time on save when empty.',
            },
        ],
        'Tax Category': [
            {
                'fieldname': 'ksa_pp_zatca_category',
                'label': 'ZATCA Category (Prepayment XML)',
                'fieldtype': 'Select',
                'options': ZATCA_CATEGORIES,
                'insert_after': 'disabled',
            },
            {
                'fieldname': 'ksa_pp_exemption_reason',
                'label': 'Exemption Reason',
                'fieldtype': 'Data',
                'insert_after': 'ksa_pp_zatca_category',
                'depends_on': f'eval:doc.ksa_pp_zatca_category == "{MANUAL_REASON_CATEGORY}"',
                'mandatory_depends_on': f'eval:doc.ksa_pp_zatca_category == "{MANUAL_REASON_CATEGORY}"',
            },
        ],
        'Customer': [
            {
                'fieldname': 'ksa_pp_buyer_id_type',
                'label': 'ZATCA Buyer ID Type',
                'fieldtype': 'Select',
                'options': '\nTIN\nCRN\nMOM\nMLS\n700\nSAG\nNAT\nGCC\nIQA\nPAS\nOTH',
                'insert_after': 'tax_id',
                'description': 'Used when the customer has no VAT number in Tax ID. CRN: Commercial Registration, '
                'NAT: National ID, IQA: Iqama, PAS: Passport, OTH: Other.',
            },
            {
                'fieldname': 'ksa_pp_buyer_id',
                'label': 'ZATCA Buyer ID',
                'fieldtype': 'Data',
                'insert_after': 'ksa_pp_buyer_id_type',
                'depends_on': 'eval:doc.ksa_pp_buyer_id_type',
                'mandatory_depends_on': 'eval:doc.ksa_pp_buyer_id_type',
            },
        ],
        'Address': [
            {
                'fieldname': 'ksa_pp_building_number',
                'label': 'Building Number',
                'fieldtype': 'Data',
                'insert_after': 'address_line2',
                'description': '4 digits. Required on the customer address for standard (B2B) invoices.',
            },
            {
                'fieldname': 'ksa_pp_district',
                'label': 'District',
                'fieldtype': 'Data',
                'insert_after': 'ksa_pp_building_number',
            },
        ],
        'Mode of Payment': [
            {
                'fieldname': 'ksa_pp_payment_means_code',
                'label': 'ZATCA Payment Means Code',
                'fieldtype': 'Select',
                'options': '\n10\n30\n42\n48\n1',
                'insert_after': 'type',
                'description': '10: Cash, 30: Credit transfer, 42: Payment to bank account, 48: Bank card, '
                '1: Not defined.',
            },
        ],
    }


def make_custom_fields():
    fields = get_custom_fields()
    for doctype_fields in fields.values():
        for field in doctype_fields:
            field['module'] = MODULE
    create_custom_fields(fields, update=True)


def after_install():
    make_custom_fields()
    sync_form_tour()


def after_migrate():
    make_custom_fields()
    sync_form_tour()


def sync_form_tour():
    # After the custom fields: the tour points at them
    from ksa_prepayment.prepayment.tour import sync_form_tour as sync

    sync()
