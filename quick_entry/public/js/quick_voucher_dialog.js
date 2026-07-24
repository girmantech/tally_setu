export class QuickVoucherDialog {
	constructor(payment_type) {
		this.payment_type = payment_type; // "Pay" or "Receive"
		this.default_party_type = payment_type === "Receive" ? "Customer" : "Supplier";
		this.log = [];
		this.make_dialog();
	}

	make_dialog() {
		// NOTE: labels reflect the temporary Alt+P / Alt+R test bindings —
		// update alongside quick_entry.bundle.js if you switch back to F5/F6.
		const title =
			this.payment_type === "Receive"
				? __("Quick Receipt (Alt+R)")
				: __("Quick Payment (Alt+P)");

		this.dialog = new frappe.ui.Dialog({
			title,
			fields: [
				{
					fieldtype: "Select",
					fieldname: "party_type",
					label: __("Party Type"),
					options: ["Customer", "Supplier"],
					default: this.default_party_type,
					reqd: 1,
					change: () => this.dialog.set_value("party", ""),
				},
				{
					fieldtype: "Dynamic Link",
					fieldname: "party",
					label: __("Party"),
					options: "party_type",
					reqd: 1,
				},
				{ fieldtype: "Column Break" },
				{
					fieldtype: "Link",
					fieldname: "mode_of_payment",
					label: __("Mode of Payment"),
					options: "Mode of Payment",
					reqd: 1,
				},
				{
					fieldtype: "Currency",
					fieldname: "amount",
					label: __("Amount"),
					reqd: 1,
				},
				{ fieldtype: "Section Break", collapsible: 1, label: __("More options") },
				{
					fieldtype: "Data",
					fieldname: "reference_no",
					label: __("Reference No"),
				},
				{ fieldtype: "Column Break" },
				{
					// Not reqd: a `collapsible` Section Break containing a
					// mandatory field crashes frappe.ui.Dialog's construction
					// (has_missing_mandatory() reads this.layout.doc, which is
					// still undefined at that point for a bare Dialog). The
					// default below guarantees a value without needing reqd.
					fieldtype: "Date",
					fieldname: "posting_date",
					label: __("Posting Date"),
					default: frappe.datetime.get_today(),
				},
				{
					fieldtype: "Small Text",
					fieldname: "remarks",
					label: __("Remarks"),
				},
				{ fieldtype: "Section Break" },
				{ fieldtype: "HTML", fieldname: "session_log" },
			],
			primary_action_label:
				this.payment_type === "Receive" ? __("Create Receipt") : __("Create Payment"),
			primary_action: () => this.submit(),
		});

		this.dialog.show();
		this.bind_enter_to_submit();
		this.dialog.get_field("party").set_focus();
	}

	bind_enter_to_submit() {
		// Lets the accountant hit Enter after typing the amount instead of
		// reaching for the mouse — mirrors Tally staying fully on the keyboard.
		this.dialog.get_field("amount").$input.on("keydown", (e) => {
			if (e.key === "Enter") {
				e.preventDefault();
				this.submit();
			}
		});
	}

	submit() {
		const values = this.dialog.get_values();
		if (!values) return;

		this.dialog.disable_primary_action();
		frappe.call({
			method: "quick_entry.api.create_voucher",
			args: {
				payment_type: this.payment_type,
				party_type: values.party_type,
				party: values.party,
				amount: values.amount,
				mode_of_payment: values.mode_of_payment,
				reference_no: values.reference_no,
				remarks: values.remarks,
				posting_date: values.posting_date,
			},
			callback: (r) => {
				this.dialog.enable_primary_action();
				if (!r.exc && r.message) {
					this.on_created(r.message, values.party_type);
				}
			},
			error: () => this.dialog.enable_primary_action(),
		});
	}

	on_created(result, party_type) {
		this.log.unshift(result);
		frappe.show_alert(
			{
				message: __("{0} created for {1}: {2}", [
					result.name,
					result.party,
					format_currency(result.amount),
				]),
				indicator: "green",
			},
			4
		);
		this.reset_for_next_entry(party_type);
	}

	reset_for_next_entry(party_type) {
		// Tally never leaves you on a "saved" screen — it re-presents a blank
		// voucher immediately so the accountant stays in keyboard flow.
		this.dialog.clear();
		this.dialog.set_value("party_type", party_type);
		this.dialog.set_value("posting_date", frappe.datetime.get_today());
		this.render_log();
		this.dialog.get_field("party").set_focus();
	}

	render_log() {
		const field = this.dialog.get_field("session_log");
		if (!this.log.length) {
			field.$wrapper.html("");
			return;
		}
		const rows = this.log
			.slice(0, 5)
			.map(
				(row) =>
					`<div class="text-muted small">${frappe.utils.escape_html(row.name)} — ${frappe.utils.escape_html(
						row.party
					)} — ${format_currency(row.amount)}</div>`
			)
			.join("");
		field.$wrapper.html(
			`<div class="text-muted" style="margin-top: -10px;"><strong>${__(
				"This session"
			)}:</strong>${rows}</div>`
		);
	}
}
