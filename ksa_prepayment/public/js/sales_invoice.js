frappe.ui.form.on("Sales Invoice", {
	async refresh(frm) {
		if (frm.doc.docstatus !== 1 || !(frm.doc.advances || []).length) {
			return;
		}

		const { message } = await frappe.db.get_value(
			"Final Invoice XML",
			{ sales_invoice: frm.doc.name },
			["name", "invoice_counter", "invoice_type", "prepaid_amount", "currency"]
		);
		if (!message || !message.name) {
			return;
		}

		frm.set_intro(
			__("Final invoice XML issued: {0}, ICV {1}, {2} of prepayments deducted. Not sent to Fatoora.", [
				__(message.invoice_type),
				message.invoice_counter,
				format_currency(message.prepaid_amount, message.currency),
			]),
			"blue"
		);
		frm.add_custom_button(
			__("Download XML"),
			() => {
				window.open(
					"/api/method/ksa_prepayment.ksa_prepayment.doctype.final_invoice_xml.final_invoice_xml.download_xml?" +
						new URLSearchParams({ sales_invoice: frm.doc.name })
				);
			},
			__("Final Invoice")
		);
		frm.add_custom_button(
			__("View Record"),
			() => frappe.set_route("Form", "Final Invoice XML", message.name),
			__("Final Invoice")
		);
	},
});
