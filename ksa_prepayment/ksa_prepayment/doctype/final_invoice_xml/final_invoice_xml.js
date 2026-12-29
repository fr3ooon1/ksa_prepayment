// Copyright (c) 2026, dynamic business solutions and contributors
// For license information, please see license.txt

frappe.ui.form.on("Final Invoice XML", {
	refresh(frm) {
		frm.add_custom_button(__("Download XML"), () => {
			window.open(
				"/api/method/ksa_prepayment.ksa_prepayment.doctype.final_invoice_xml.final_invoice_xml.download_xml?" +
					new URLSearchParams({ sales_invoice: frm.doc.sales_invoice })
			);
		});
	},
});
