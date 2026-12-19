"""ZATCA VAT category of a Tax Category, adapted from ksa_compliance (standard_doctypes/tax_category.py)."""

from dataclasses import dataclass
from typing import Optional

import frappe
from frappe import _

from ksa_prepayment.install import MANUAL_REASON_CATEGORY

CATEGORY_CODES = {
    'Standard rate': 'S',
    'Exempt from Tax': 'E',
    'Zero rated goods': 'Z',
    'Services outside scope of tax / Not subject to VAT': 'O',
}

# Exemption reason codes (KSA list, BT-121) and the reason text written next to them (BT-120).
# ksa_compliance has the Arabic texts of VATEX-SA-29 and VATEX-SA-29-7 the other way round.
REASONS = {
    'Financial services mentioned in Article 29 of the VAT Regulations': ('VATEX-SA-29', 'الخدمات المالية'),
    'Life insurance services mentioned in Article 29 of the VAT Regulations': (
        'VATEX-SA-29-7',
        'عقد تأمين على الحياة',
    ),
    'Real estate transactions mentioned in Article 30 of the VAT Regulations': (
        'VATEX-SA-30',
        'التوريدات العقارية المعفاة من الضريبة',
    ),
    'Qualified Supply of Goods in Duty Free area': ('VATEX-SA-DUTYFREE', 'التوريد المؤهل للسلع في الأسواق الحرة'),
    'Export of goods': ('VATEX-SA-32', 'صادرات السلع من المملكة'),
    'Export of services': ('VATEX-SA-33', 'صادرات الخدمات من المملكة'),
    'The international transport of Goods': ('VATEX-SA-34-1', 'النقل الدولي للسلع'),
    'International transport of passengers': ('VATEX-SA-34-2', 'النقل الدولي للركاب'),
    'Services directly connected and incidental to a Supply of international passenger transport': (
        'VATEX-SA-34-3',
        'الخدمات المرتبطة مباشرة او عرضيًا بتوريد النقل الدولي للركاب',
    ),
    'Supply of a qualifying means of transport': ('VATEX-SA-34-4', 'توريد وسائل النقل المؤهلة'),
    'Any services relating to Goods or passenger transportation as defined in article twenty five of these '
    'Regulations': (
        'VATEX-SA-34-5',
        'الخدمات ذات الصلة بنقل السلع او الركاب، وفقاً للتعريف الوارد بالمادة الخامسة و العشرين من اللائحة '
        'التنفيذية لنظام ضريبة القيمة المضافة',
    ),
    'Medicines and medical equipment': ('VATEX-SA-35', 'الادوية والمعدات الطبية'),
    'Qualifying metals': ('VATEX-SA-36', 'المعادن المؤهلة'),
    'Private education to citizen': ('VATEX-SA-EDU', 'الخدمات التعليمية الخاصة للمواطنين'),
    'Private healthcare to citizen': ('VATEX-SA-HEA', 'الخدمات الصحية الخاصة للمواطنين'),
    'Supply of qualified military goods': ('VATEX-SA-MLTRY', 'توريد السلع العسكرية المؤهلة'),
}


@dataclass
class ZatcaTaxCategory:
    code: str
    reason_code: Optional[str] = None
    reason: Optional[str] = None


def map_zatca_category(zatca_category: str, manual_reason: Optional[str] = None) -> ZatcaTaxCategory:
    """Turn a 'ZATCA Category' choice into its VAT category code and exemption reason."""
    if not zatca_category or zatca_category == 'Standard rate':
        return ZatcaTaxCategory('S')

    category, reason = zatca_category.split(' || ')
    if zatca_category == MANUAL_REASON_CATEGORY:
        return ZatcaTaxCategory(CATEGORY_CODES[category], 'VATEX-SA-OOS', manual_reason)

    reason_code, reason_text = REASONS[reason]
    return ZatcaTaxCategory(CATEGORY_CODES[category], reason_code, reason_text)


@dataclass
class TemplateTax:
    template: str
    rate: float
    category: ZatcaTaxCategory


def get_template_tax(template: str) -> TemplateTax:
    """VAT rate and ZATCA category of a Sales Taxes and Charges Template, throwing when either is not set up."""
    tax_category = frappe.db.get_value('Sales Taxes and Charges Template', template, 'tax_category')
    if not tax_category:
        frappe.throw(
            _('Please set a Tax Category on Sales Taxes and Charges Template {0}.').format(
                frappe.bold(template)
            ),
            title=_('Missing Tax Category'),
        )

    zatca_category, manual_reason = frappe.db.get_value(
        'Tax Category', tax_category, ['ksa_pp_zatca_category', 'ksa_pp_exemption_reason']
    )
    if not zatca_category:
        frappe.throw(
            _('Please set ZATCA Category (Prepayment XML) on Tax Category {0}.').format(frappe.bold(tax_category)),
            title=_('Missing ZATCA Category'),
        )

    rows = frappe.get_all(
        'Sales Taxes and Charges',
        filters={'parent': template, 'parenttype': 'Sales Taxes and Charges Template'},
        fields=['rate'],
        order_by='idx asc',
    )
    if len(rows) != 1:
        frappe.throw(
            _('Sales Taxes and Charges Template {0} must have exactly one tax row (the VAT) for a prepayment invoice.').format(
                frappe.bold(template)
            ),
            title=_('Invalid Tax Template'),
        )

    category = map_zatca_category(zatca_category, manual_reason)
    rate = abs(rows[0].rate or 0.0)
    if category.code == 'S' and not rate:
        frappe.throw(
            _('Tax Category {0} is Standard rate, so the VAT rate on template {1} must be above 0.').format(
                frappe.bold(tax_category), frappe.bold(template)
            ),
            title=_('Invalid VAT Rate'),
        )
    if category.code != 'S' and rate:
        frappe.throw(
            _('Tax Category {0} is not Standard rate, so the VAT rate on template {1} must be 0.').format(
                frappe.bold(tax_category), frappe.bold(template)
            ),
            title=_('Invalid VAT Rate'),
        )
    return TemplateTax(template=template, rate=rate, category=category)
