// Copyright (c) 2026, dynamic business solutions and contributors
// For license information, please see license.txt

frappe.ui.form.on("Prepayment Invoice XML", {
	refresh(frm) {
		frm.add_custom_button(__("Download XML"), () => {
			window.open(
				"/api/method/ksa_prepayment.ksa_prepayment.doctype.prepayment_invoice_xml.prepayment_invoice_xml.download_xml?" +
					new URLSearchParams({ payment_entry: frm.doc.payment_entry })
			);
		});
	},
});
