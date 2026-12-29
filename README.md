# KSA Prepayment

It is a standalone app: it needs ERPNext, not ksa_compliance. All the fields it adds start with `ksa_pp_`, so it can
be installed next to ksa_compliance without triggering it.

## What it does

When a Payment Entry with **Prepayment Invoice (ZATCA XML)** ticked is submitted:

1. The tax row is checked (see *Tax setup* below) and the VAT inclusive paid amount is split into taxable amount and
   VAT, rounded once to 2 decimals as ZATCA requires.
2. The next invoice counter (ICV) and the previous invoice hash (PIH) of the company are taken under a row lock.
3. A UBL 2.1 invoice is rendered: the same structure ksa_compliance generates before signing (seller, buyer, VAT
   breakdown, one invoice line holding the prepayment description).
4. Its invoice hash (base64 SHA-256 of the canonicalized XML) is stored, to be the next invoice's PIH.
5. The XML is attached to the Payment Entry as a private file, and a *Prepayment Invoice XML* record keeps the UUID,
   ICV, hashes, amounts and the XML itself.

If any of this fails, the Payment Entry is not submitted.

The XML is unsigned: it has no `ext:UBLExtensions`, signature or QR code. Because it is exactly what ksa_compliance
hands to the ZATCA CLI for signing, it can be signed with that CLI later if needed.

## Setup

1. Install: `bench get-app` (or copy into `apps/`), then `bench --site <site> install-app ksa_prepayment`.
2. **KSA Prepayment Settings**: create one per company with the seller's legal name, VAT number, commercial
   registration (or another seller ID) and national address. *Invoice Mode* works as in ksa_compliance:
   *Let the system decide* issues a standard (B2B) invoice when the customer has a VAT number or a buyer ID, and a
   simplified one otherwise.
   Set the **VAT on Advances Account** too (see *The advance on the Sales Invoice* below).
3. **Tax Category**: set *ZATCA Category (Prepayment XML)* on the tax category of your VAT template
   (Standard rate, Zero rated, Exempt or Out of scope, with the exemption reason).
4. **Sales Taxes and Charges Template**: one row (the VAT) and a Tax Category. Standard rate needs a rate above 0;
   the other categories need 0.
5. **Customer**: the VAT number goes in the standard **Tax ID** field (15 digits, starting and ending with 3).
   Customers without a VAT number can have a **ZATCA Buyer ID** (CRN, national ID, Iqama...). For standard
   invoices to Saudi customers, the customer address also needs **Building Number** (4 digits), **District**,
   city and a 5 digit postal code.
6. Optional: **Mode of Payment** > *ZATCA Payment Means Code* (10 cash, 30 credit transfer, 42 bank account,
   48 bank card).

## From a Sales Order

On a submitted Sales Order, **Create > Prepayment Invoice** asks for the amount (VAT included; it defaults to what
is left to collect), the VAT template (defaults to the order's), the mode of payment and the description. It opens a
draft Payment Entry against the order with everything set; review it and submit to generate the XML.

The tax row it creates is always *On Paid Amount, Add, Considered In Paid Amount*, and the whole amount, VAT
included, is allocated to the order: a 5,750 prepayment shows 5,750 in the order's Advance Paid.

## The advance on the Sales Invoice (VAT on Advances)

With the VAT *Considered In Paid Amount*, ERPNext on its own credits the customer with the paid amount minus the VAT
(1,000 paid at 15%: 869.57), so the final Sales Invoice could only take 869.57 as an advance. The app adds a row
*VAT on advance (ZATCA prepayment)* to the Payment Entry's **Deductions or Loss**, debiting the VAT to the **VAT on
Advances Account** of KSA Prepayment Settings, so the customer is credited with the whole amount:

| Payment Entry, 1,000 paid | Debit    | Credit   |
|---------------------------|----------|----------|
| Cash                      | 1,000.00 |          |
| VAT on Advances           | 130.43   |          |
| Customer                  |          | 1,000.00 |
| Output VAT                |          | 130.43   |

On the Sales Invoice, **Get Advances Received** brings in the full 1,000. When the invoice is submitted, a Journal
Entry moves the advance's VAT back (Output VAT Dr, VAT on Advances Cr), for the share of the advance the invoice
used; partial invoices add up to the advance's VAT exactly. For a 5,750 invoice (750 VAT) using the 1,000 advance,
the customer owes 4,750, Output VAT ends at 750 in all (130.43 when the advance was received, 619.57 with the
invoice) and VAT on Advances at 0. Cancelling the invoice cancels its Journal Entry. Each prepayment's *Prepayment
Invoice XML* record lists the invoices that released its VAT.

Create the account once, for example "VAT on Advances" under Duties and Taxes, and set it in the settings.
Prepayments submitted before this change credited the customer with the paid amount minus the VAT and are left as
they are.

## Final invoice XML (prepayment deducted)

Submitting a Sales Invoice that uses one of these prepayments as an advance also generates its final invoice XML
(type **388**), the way ksa_compliance builds one, unsigned and not sent. It is attached to the invoice (**Final
Invoice > Download XML**) and kept in a *Final Invoice XML* record. It takes the next ICV and PIH of the same chain
as the prepayment invoices.

- The items are invoiced in full: each line is its net amount after discounts, VAT is charged on the whole invoice,
  and a standard invoice carries the posting date as its supply date (BR-KSA-15).
- Each prepayment used is an extra line with zero amounts that references its prepayment invoice (ID, UUID, issue
  date and time, type 386) and carries the taxable amount and VAT deducted (KSA-31, KSA-32).
- Prepaid amount (BT-113) = the prepayments deducted; Payable amount (BT-115) = what ERPNext says the invoice is
  for (its rounded total when rounding is on) minus the prepaid amount, with any rounding in PayableRoundingAmount.
- The VAT deducted for a prepayment is the share the VAT on Advances Journal Entry moved back, so the XML and the
  books agree. Partial invoices add up to the prepayment's VAT exactly.

Example, 5,750 invoice with a 1,000 prepayment: TaxInclusiveAmount 5,750.00, prepayment line 869.57 + 130.43,
PrepaidAmount 1,000.00, PayableAmount 4,750.00.

Requirements, checked on submit: one VAT category and rate on the invoice (one tax row, *On Net Total*, from a
template with a ZATCA category), the same category and rate as the prepayments it deducts, and the same currency.
Invoices that use no prepayment get no XML from this app, and cancelling one that has its XML is blocked like a
prepayment's.

Tested with the ZATCA CLI (zatca-cli 2.10.0) on standard and simplified invoices, full and partial deductions,
VAT-inclusive prices with a document discount and a rounded total, and zero-rated invoices: XSD, EN, KSA and PIH
checks all pass with no warnings.

## User guide (in the app)

- **Payment Entry > Help > Prepayment Guide**: who sets up what, the steps, the tax row, what happens on submit, and
  what to do about each error message. On a draft, **Show Me On The Form** starts a guided tour that highlights each
  field in turn and won't move on until it is filled in correctly, ending on Save.
- **Sales Order > Help > Prepayment Guide**: the same for prepayments collected on an order, with a **Create
  Prepayment Invoice** button that opens the dialog directly.

The tour is the *Form Tour* "Prepayment Invoice", recreated from `prepayment/tour.py` on every migrate (so edits made
in the Form Tour form are overwritten). Its steps and the guide text are translated with the rest of the app in
`translations/ar.csv`: the first column must match the English string exactly, so update that file whenever an
English string changes.

## Tax setup on the Payment Entry

The paid amount of a prepayment is the amount **including VAT**. Pick the Sales Taxes and Charges Template, then use
one of these two tax rows:

| Charge Type    | Add or Deduct | Considered In Paid Amount | VAT                                         |
|----------------|---------------|---------------------------|---------------------------------------------|
| On Paid Amount | Add           | ticked                    | computed by ERPNext inside the paid amount  |
| Actual         | Deduct        | not ticked                | typed in: Paid − Paid ÷ (1 + rate)          |

For 10,000 SAR at 15%: taxable amount 8,695.65, VAT 1,304.35.

ksa_compliance also accepts *On Paid Amount* without *Considered In Paid Amount*. ERPNext then charges the rate on
top of the paid amount (15% of 10,000 = 1,500) while the invoice treats the paid amount as VAT inclusive, so the XML
fails ZATCA's checks. This app refuses that setup and says what the VAT should be.

## Differences from ksa_compliance

- No signing, no QR code, no Fatoora API, no compliance/onboarding, no background sync.
- Final invoices only when they deduct one of this app's prepayments, with one VAT category and rate, and without
  document or line allowances (discounts are in the line net amounts). Credit and debit notes are not handled.
- No branch configuration: the seller details come from the company's settings.
- Customer VAT number is read from the standard Tax ID field.
- The Arabic exemption reasons of VATEX-SA-29 and VATEX-SA-29-7 are the right way round (they are swapped in
  ksa_compliance).

## License

AGPL-3.0, as ksa_compliance, from which the tax category mapping, the rounding approach and the XML structure are
taken.
