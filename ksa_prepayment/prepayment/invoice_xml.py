"""Render the prepayment invoice XML and compute its ZATCA invoice hash."""

import base64
import hashlib
import os
from functools import lru_cache

from jinja2 import Environment, FileSystemLoader, StrictUndefined
from lxml import etree

TEMPLATES_PATH = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'templates')
TEMPLATE_NAME = 'prepayment_invoice.xml'


def _amount(value) -> str:
    """Two decimals, the format ZATCA expects for amounts; adding 0.0 turns -0.0 into 0.0."""
    return f'{float(value) + 0.0:.2f}'


@lru_cache(maxsize=1)
def _get_environment() -> Environment:
    # Autoescape, so that names and descriptions with &, < or > can't break the XML. StrictUndefined, so that a
    # missing value fails loudly instead of rendering an empty element.
    env = Environment(
        loader=FileSystemLoader(TEMPLATES_PATH),
        autoescape=True,
        trim_blocks=True,
        lstrip_blocks=True,
        undefined=StrictUndefined,
        keep_trailing_newline=True,
    )
    env.filters['amount'] = _amount
    return env


def render_invoice_xml(context: dict) -> str:
    return _get_environment().get_template(TEMPLATE_NAME).render(context)


def invoice_hash(invoice_xml: str) -> str:
    """ZATCA invoice hash: base64 of the SHA-256 digest of the canonicalized invoice.

    ZATCA leaves out ext:UBLExtensions, cac:Signature and the QR document reference before hashing. An unsigned
    invoice has none of them, so the whole document is hashed. C14N 1.0 and 1.1 give the same bytes for these
    documents, which carry no xml:id or xml:base attributes.
    """
    root = etree.fromstring(invoice_xml.encode('utf-8'))
    canonical = etree.tostring(root, method='c14n')
    return base64.b64encode(hashlib.sha256(canonical).digest()).decode('ascii')
