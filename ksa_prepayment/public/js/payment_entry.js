frappe.ui.form.on("Payment Entry", {
	async refresh(frm) {
		if (frm.doc.docstatus !== 1 || !frm.doc.ksa_pp_prepayment_invoice) {
			return;
		}

		const { message } = await frappe.db.get_value(
			"Prepayment Invoice XML",
			{ payment_entry: frm.doc.name },
			["name", "invoice_counter", "invoice_type"]
		);
		if (!message || !message.name) {
			return;
		}

		frm.set_intro(
			__("Prepayment invoice XML issued: {0}, ICV {1}. Not sent to Fatoora.", [
				__(message.invoice_type),
				message.invoice_counter,
			]),
			"blue"
		);
		frm.add_custom_button(
			__("Download XML"),
			() => {
				window.open(
					"/api/method/ksa_prepayment.ksa_prepayment.doctype.prepayment_invoice_xml.prepayment_invoice_xml.download_xml?" +
						new URLSearchParams({ payment_entry: frm.doc.name })
				);
			},
			__("Prepayment Invoice")
		);
		frm.add_custom_button(
			__("View Record"),
			() => frappe.set_route("Form", "Prepayment Invoice XML", message.name),
			__("Prepayment Invoice")
		);
	},
});
