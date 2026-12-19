frappe.provide("ksa_prepayment");

frappe.ui.form.on("Sales Order", {
	refresh(frm) {
		const doc = frm.doc;
		if (doc.docstatus < 2) {
			frm.add_custom_button(
				__("Prepayment Guide"),
				() => ksa_prepayment.guide.show_for_sales_order(frm),
				__("Help")
			);
		}

		if (doc.docstatus !== 1 || ["Closed", "On Hold", "Completed"].includes(doc.status)) {
			return;
		}
		const total = doc.disable_rounded_total ? doc.grand_total : doc.rounded_total || doc.grand_total;
		const to_collect = flt(total - flt(doc.advance_paid), precision("grand_total"));
		if (to_collect <= 0 || !frappe.model.can_create("Payment Entry")) {
			return;
		}

		frm.add_custom_button(
			__("Prepayment Invoice"),
			() => ksa_prepayment.open_prepayment_dialog(frm),
			__("Create")
		);
	},
});

ksa_prepayment.open_prepayment_dialog = async (frm) => {
	// advance_paid leaves out the VAT included in earlier prepayments; the server adds it back
	const { message } = await frappe.call({
		method: "ksa_prepayment.prepayment.sales_order.get_prepayment_defaults",
		args: { sales_order: frm.doc.name },
	});
	if (message.amount_to_collect <= 0) {
		frappe.msgprint(__("Nothing is left to collect on this Sales Order."));
		return;
	}
	make_prepayment_dialog(frm, message.amount_to_collect);
};

function make_prepayment_dialog(frm, to_collect) {
	const dialog = new frappe.ui.Dialog({
		title: __("Prepayment Invoice"),
		fields: [
			{
				fieldname: "amount",
				fieldtype: "Currency",
				label: __("Amount (VAT Included)"),
				reqd: 1,
				default: to_collect,
				description: __("Left to collect on this order: {0}", [
					format_currency(to_collect, frm.doc.currency),
				]),
			},
			{
				fieldname: "sales_taxes_and_charges_template",
				fieldtype: "Link",
				label: __("VAT Template"),
				options: "Sales Taxes and Charges Template",
				reqd: 1,
				default: frm.doc.taxes_and_charges,
				get_query: () => ({ filters: { company: frm.doc.company } }),
			},
			{
				fieldname: "mode_of_payment",
				fieldtype: "Link",
				label: __("Mode of Payment"),
				options: "Mode of Payment",
			},
			{
				fieldname: "description",
				fieldtype: "Small Text",
				label: __("Description"),
				reqd: 1,
				default: __("Advance payment for Sales Order {0}", [frm.doc.name]),
			},
		],
		primary_action_label: __("Create Payment Entry"),
		primary_action(values) {
			frappe.call({
				method: "ksa_prepayment.prepayment.sales_order.make_prepayment_entry",
				args: { sales_order: frm.doc.name, ...values },
				freeze: true,
				callback(r) {
					if (r.message) {
						dialog.hide();
						frappe.model.sync(r.message);
						frappe.set_route("Form", r.message.doctype, r.message.name);
					}
				},
			});
		},
	});
	dialog.show();
}
