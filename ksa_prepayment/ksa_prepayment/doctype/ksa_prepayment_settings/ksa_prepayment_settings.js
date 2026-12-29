// Copyright (c) 2026, dynamic business solutions and contributors
// For license information, please see license.txt

frappe.ui.form.on("KSA Prepayment Settings", {
	setup(frm) {
		frm.set_query("advance_vat_account", () => ({
			filters: { company: frm.doc.company, is_group: 0 },
		}));
	},

	company(frm) {
		if (frm.doc.company && !frm.doc.seller_name) {
			frm.set_value("seller_name", frm.doc.company);
		}
	},
});
