__version__ = '0.0.1'

# UNTDID 1001 codes ZATCA uses for a prepayment (advance payment) invoice and for a tax invoice
PREPAYMENT_INVOICE_CODE = '386'
TAX_INVOICE_CODE = '388'

# KSA-2 invoice transaction codes
STANDARD_TRANSACTION_CODE = '0100000'
SIMPLIFIED_TRANSACTION_CODE = '0200000'

# PIH of the first invoice of a chain, as defined by ZATCA (base64 of the hex SHA-256 of "0")
INITIAL_PREVIOUS_INVOICE_HASH = 'NWZlY2ViNjZmZmM4NmYzOGQ5NTI3ODZjNmQ2OTZjNzljMmRiYzIzOWRkNGU5MWI0NjcyOWQ3M2EyN2ZiNTdlOQ=='
