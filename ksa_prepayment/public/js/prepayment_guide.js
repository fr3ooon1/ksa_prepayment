// Prepayment Guide: Help > Prepayment Guide on Payment Entry and Sales Order.
// Every string goes through __(), translated in ksa_prepayment/translations/<lang>.csv.

frappe.provide("ksa_prepayment.guide");

ksa_prepayment.guide.TOUR_NAME = "Prepayment Invoice";

ksa_prepayment.guide.payment_entry_content = () => ({
	intro: __(
		"Use this when a customer pays you in advance. When you submit, the ZATCA prepayment invoice XML (type 386) is created and attached to the Payment Entry. Nothing is sent to ZATCA."
	),
	before: [
		__(
			"<b>KSA Prepayment Settings</b> exist for your company, with the seller's name, VAT number, commercial registration and address."
		),
		__("The Tax Category of your VAT template has a <b>ZATCA Category (Prepayment XML)</b>."),
		__(
			"<b>VAT on Advances Account</b> is set in KSA Prepayment Settings. It holds the VAT of each prepayment until the Sales Invoice uses the advance."
		),
		__(
			"Business customers have their VAT number in <b>Tax ID</b>, and an address with <b>Building Number</b> and <b>District</b>."
		),
	],
	steps: [
		__(
			"<b>Payment Type</b>: Receive. <b>Party Type</b>: Customer. <b>Party</b>: the customer who paid."
		),
		__(
			"Tick <b>Prepayment Invoice (ZATCA XML)</b> and write the <b>Prepayment Description</b>; it is written as the invoice line."
		),
		__("Pick the <b>Mode of Payment</b> and check <b>Account Paid To</b>."),
		__("Enter the <b>Paid Amount</b>: what the customer paid, <b>including VAT</b>."),
		__("Pick your VAT template in <b>Sales Taxes and Charges Template</b>."),
		__(
			"Open the tax row and set <b>Type</b>: On Paid Amount, <b>Add Or Deduct</b>: Add, and tick <b>Considered In Paid Amount</b>."
		),
		__(
			"<b>Save</b> and check the VAT: for 10,000 at 15%, the VAT is 1,304.35 and the taxable amount 8,695.65."
		),
		__(
			"<b>Submit</b>. The XML is attached to the Payment Entry; download it from <b>Prepayment Invoice > Download XML</b>."
		),
	],
	notes: [
		__(
			"A submitted prepayment invoice cannot be cancelled; ZATCA rules ask for a credit note instead."
		),
		__(
			"On save, a row <b>VAT on advance (ZATCA prepayment)</b> is added under <b>Deductions or Loss</b>: it lets the customer be credited with the whole paid amount. Leave it as it is."
		),
		__(
			"On the Sales Invoice, <b>Get Advances Received</b> brings in the whole prepayment, VAT included (1,000 paid: 1,000). When the invoice is submitted, the VAT already declared on the advance is moved back to the VAT account by a Journal Entry, which is cancelled with the invoice."
		),
		__(
			"Submitting the Sales Invoice that uses the advance creates its final invoice XML (type 388) with the prepayment deducted, attached to the invoice: <b>Final Invoice > Download XML</b>."
		),
		__(
			"Prepayment invoices are numbered in sequence (ICV) for each company; all of them are listed in <b>Prepayment Invoice XML</b>."
		),
		__(
			"Collecting an advance on a Sales Order? Use <b>Create > Prepayment Invoice</b> on the order: it fills all of this for you."
		),
	],
	errors: [
		[
			__("For a prepayment invoice, the tax row must be either..."),
			__("Set the tax row as in step 6."),
		],
		[
			__("The VAT on this prepayment should be..."),
			__("The VAT does not match the rate. Set the tax row as in step 6 and the VAT is computed for you."),
		],
		[
			__("Please create KSA Prepayment Settings... / Missing ZATCA Category"),
			__("The setup is not finished: ask your administrator (see Before you start)."),
		],
		[
			__("Please set the VAT on Advances Account..."),
			__("The setup is not finished: ask your administrator to set it in KSA Prepayment Settings."),
		],
		[
			__("Customer address is mandatory... / Invalid Customer Address"),
			__(
				"The customer has a VAT number, so the invoice is a standard (B2B) one: complete the customer address (4 digit Building Number, District, City, 5 digit postal code)."
			),
		],
		[
			__("Tax ID ... is not a Saudi VAT number"),
			__("Correct the customer's Tax ID, or clear it and set a ZATCA Buyer ID instead."),
		],
	],
});

ksa_prepayment.guide.sales_order_content = () => ({
	intro: __(
		"Collect an advance on this order as a ZATCA prepayment invoice. The XML is created when the Payment Entry is submitted; nothing is sent to ZATCA."
	),
	before: [
		__(
			"<b>KSA Prepayment Settings</b> exist for your company, and the order's VAT template has a Tax Category with a <b>ZATCA Category (Prepayment XML)</b>."
		),
		__(
			"<b>VAT on Advances Account</b> is set in KSA Prepayment Settings. It holds the VAT of each prepayment until the Sales Invoice uses the advance."
		),
		__(
			"Business customers have their VAT number in <b>Tax ID</b>, and an address with <b>Building Number</b> and <b>District</b>."
		),
	],
	steps: [
		__("Submit the Sales Order, then click <b>Create > Prepayment Invoice</b>."),
		__(
			"Enter the <b>Amount</b> the customer pays now, <b>including VAT</b>. It starts at what is left to collect on the order."
		),
		__(
			"Check the <b>VAT Template</b> (the order's by default), pick the <b>Mode of Payment</b> and adjust the <b>Description</b>."
		),
		__(
			"Click <b>Create Payment Entry</b>. It opens with the customer, the order, the amount and the VAT row already set."
		),
		__("Review it, <b>Save</b>, then <b>Submit</b>. The XML is attached to the Payment Entry."),
		__(
			"For another prepayment on the same order, start again from step 1: the amount left to collect is updated."
		),
	],
	notes: [
		__(
			"The order's <b>Advance Paid</b> shows each prepayment in full, VAT included."
		),
		__(
			"On the Sales Invoice, <b>Get Advances Received</b> brings in the whole prepayment, VAT included (1,000 paid: 1,000). When the invoice is submitted, the VAT already declared on the advance is moved back to the VAT account by a Journal Entry, which is cancelled with the invoice."
		),
		__(
			"Submitting the Sales Invoice that uses the advance creates its final invoice XML (type 388) with the prepayment deducted, attached to the invoice: <b>Final Invoice > Download XML</b>."
		),
		__(
			"The button shows on submitted orders that are not closed, on hold or fully collected."
		),
		__("A submitted prepayment invoice cannot be cancelled."),
	],
	errors: [
		[
			__("The prepayment amount ... is more than what is left to collect"),
			__("Lower the amount to what is left to collect."),
		],
		[
			__("Please choose a Sales Taxes and Charges Template for the prepayment VAT."),
			__("The order has no VAT template: pick one in the dialog."),
		],
		[
			__("A prepayment can only be deducted on an invoice with the same VAT category and rate."),
			__("Use the same VAT template on the Sales Invoice as on the prepayment."),
		],
		[
			__("Prepayment ... credited the customer with ... of the ... paid"),
			__("That prepayment was made before the VAT on Advances Account existed: remove it from the invoice's advances, or cancel and amend it."),
		],
		[
			__("Pick a Mode of Payment with a default account..."),
			__("Choose a Mode of Payment that has an account for your company."),
		],
		[
			__("Please create KSA Prepayment Settings... / Missing ZATCA Category"),
			__("The setup is not finished: ask your administrator (see Before you start)."),
		],
	],
});

ksa_prepayment.guide.render = (content) => {
	const list = (items, tag) =>
		`<${tag} class="ksa-pp-guide-list">${items.map((i) => `<li>${i}</li>`).join("")}</${tag}>`;
	const errors = content.errors
		.map(
			([message, fix]) =>
				`<tr><td class="text-muted">${message}</td><td>${fix}</td></tr>`
		)
		.join("");
	return `
		<div class="ksa-pp-guide">
			<style>
				.ksa-pp-guide { line-height: 1.6; }
				.ksa-pp-guide h5 { margin: var(--margin-lg) 0 var(--margin-sm); font-weight: 600; }
				.ksa-pp-guide-list { padding-inline-start: 1.4em; margin-bottom: 0; }
				.ksa-pp-guide-list li { margin-bottom: var(--margin-xs); }
				.ksa-pp-guide .ksa-pp-before { background: var(--subtle-fg); border-radius: var(--border-radius-md); padding: var(--padding-sm) var(--padding-md); }
				.ksa-pp-guide table { width: 100%; font-size: var(--text-sm); }
				.ksa-pp-guide td { padding: var(--padding-xs) var(--padding-sm); border-top: 1px solid var(--border-color); vertical-align: top; width: 50%; }
			</style>
			<p>${content.intro}</p>
			<div class="ksa-pp-before">
				<h5 style="margin-top: 0">${__("Before you start (once, by an administrator)")}</h5>
				${list(content.before, "ul")}
			</div>
			<h5>${__("Steps")}</h5>
			${list(content.steps, "ol")}
			<h5>${__("Good to know")}</h5>
			${list(content.notes, "ul")}
			<h5>${__("If you see this message")}</h5>
			<table><tbody>${errors}</tbody></table>
		</div>`;
};

ksa_prepayment.guide.show = ({ title, content, action_label, action }) => {
	const dialog = new frappe.ui.Dialog({
		title,
		size: "large",
		fields: [{ fieldname: "guide", fieldtype: "HTML", options: ksa_prepayment.guide.render(content) }],
		primary_action_label: action_label || __("Close"),
		primary_action() {
			dialog.hide();
			if (action) action();
		},
	});
	if (action) {
		dialog.set_secondary_action_label(__("Close"));
		dialog.set_secondary_action(() => dialog.hide());
	}
	dialog.show();
	return dialog;
};

ksa_prepayment.guide.show_for_payment_entry = (frm) => {
	const can_tour = frm.doc.docstatus === 0;
	ksa_prepayment.guide.show({
		title: __("Prepayment Invoice Guide"),
		content: ksa_prepayment.guide.payment_entry_content(),
		action_label: can_tour ? __("Show Me On The Form") : null,
		action: can_tour ? () => ksa_prepayment.guide.start_tour(frm) : null,
	});
};

ksa_prepayment.guide.start_tour = async (frm) => {
	await frm.tour.init({ tour_name: ksa_prepayment.guide.TOUR_NAME });
	// The tour opens every section when it starts, but Payment Entry collapses "Accounts" and "Taxes and
	// Charges" again as the form is filled in, and a step on a hidden field can't be reached. Open them again
	// before each move.
	frm.tour.driver_steps.forEach((step) => {
		const on_next = step.onNext;
		step.onNext = (...args) => {
			frm.layout.sections.forEach((section) => section.collapse(false));
			return on_next && on_next(...args);
		};
	});
	frm.tour.update_driver_steps();
	frm.tour.start();
};

ksa_prepayment.guide.show_for_sales_order = (frm) => {
	const can_create =
		frm.doc.docstatus === 1 && !["Closed", "On Hold", "Completed"].includes(frm.doc.status);
	ksa_prepayment.guide.show({
		title: __("Prepayment Invoice Guide"),
		content: ksa_prepayment.guide.sales_order_content(),
		action_label: can_create ? __("Create Prepayment Invoice") : null,
		action: can_create ? () => ksa_prepayment.open_prepayment_dialog(frm) : null,
	});
};
