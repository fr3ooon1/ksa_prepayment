app_name = 'ksa_prepayment'
app_title = 'KSA Prepayment'
app_publisher = 'dynamic business solutions'
app_description = 'ZATCA prepayment invoice XML (type 386) for ERPNext Payment Entries, without Fatoora submission'
app_email = ''
app_license = 'AGPL-3.0'
required_apps = ['erpnext']

doctype_js = {
    'Payment Entry': ['public/js/prepayment_guide.js', 'public/js/payment_entry.js'],
    'Sales Order': ['public/js/prepayment_guide.js', 'public/js/sales_order.js'],
    'Sales Invoice': 'public/js/sales_invoice.js',
}

after_install = 'ksa_prepayment.install.after_install'
after_migrate = 'ksa_prepayment.install.after_migrate'

doc_events = {
    'Payment Entry': {
        'validate': 'ksa_prepayment.prepayment.payment_entry.validate',
        'on_submit': 'ksa_prepayment.prepayment.payment_entry.on_submit',
        'before_cancel': 'ksa_prepayment.prepayment.payment_entry.before_cancel',
    },
    'Sales Invoice': {
        'on_submit': 'ksa_prepayment.prepayment.sales_invoice.on_submit',
        'before_cancel': 'ksa_prepayment.prepayment.sales_invoice.before_cancel',
        'on_cancel': 'ksa_prepayment.prepayment.sales_invoice.on_cancel',
    },
}

export_python_type_annotations = True
