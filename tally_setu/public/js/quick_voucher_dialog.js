import { get_key_label } from "./shortcut_registry";

const KIND_LABEL = {
	pay: __("Payment"),
	receive: __("Receipt"),
	contra: __("Contra"),
	journal: __("Journal"),
	sales: __("Sales"),
	purchase: __("Purchase"),
};

const KIND_FIRST_FIELD = {
	pay: "party",
	receive: "party",
	contra: "mode_of_payment_from",
	journal: "debit_account",
	sales: "customer",
	purchase: "supplier",
};

// Field that Enter-to-submit listens on — the last field a fast typist reaches.
const KIND_SUBMIT_FIELD = {
	pay: "amount",
	receive: "amount",
	contra: "amount",
	journal: "amount",
	sales: "rate",
	purchase: "rate",
};

// Accounts eligible for a quick Journal line — a party-specific adjustment
// (Receivable/Payable) belongs on a Payment Entry, not a generic journal.
const NON_PARTY_ACCOUNT_QUERY = () => ({
	filters: { is_group: 0, account_type: ["not in", ["Receivable", "Payable"]] },
});

export class QuickVoucherDialog {
	constructor(kind, log) {
		this.log = log || [];
		this.switch_kind(kind);
	}

	switch_kind(kind) {
		if (this.dialog && this.kind === kind) {
			// Already showing this voucher type — just get the cursor back in place.
			this.focus_first_field();
			return;
		}
		if (this.dialog) {
			// Tally lets you change voucher type mid-entry without losing your
			// place; swap the dialog in place instead of closing then reopening.
			// The dialog is made without animation (see make_dialog), so hide()
			// finishes at once and takes its backdrop with it before we remove it.
			this.dialog.hide();
			this.dialog.$wrapper.remove();
		}
		this.kind = kind;
		this.make_dialog();
	}

	make_dialog() {
		// Shows whichever key the voucher is currently mapped to, if any.
		const key = get_key_label(this.kind);
		const title = key
			? __("Quick {0} ({1})", [KIND_LABEL[this.kind], key])
			: __("Quick {0}", [KIND_LABEL[this.kind]]);

		this.dialog = new frappe.ui.Dialog({
			title,
			// Bootstrap finishes hiding a fading modal (removing its backdrop and
			// the page's scroll lock) only when its transition ends, and ignores a
			// hide() while one is still running. Switching voucher type hides one
			// dialog and shows the next straight away, so with the fade the old
			// backdrop was left over the page and the Desk stayed greyed out.
			animate: false,
			fields: this.get_fields(),
			primary_action_label: __("Create {0}", [KIND_LABEL[this.kind]]),
			primary_action: () => this.submit(),
		});

		this.dialog.show();
		this.bind_enter_to_submit();
		this.render_log();
		this.focus_first_field();
	}

	get_fields() {
		const tail_fields = [
			{ fieldtype: "Section Break", collapsible: 1, label: __("More options") },
			{ fieldtype: "Data", fieldname: "reference_no", label: __("Reference No") },
			{ fieldtype: "Column Break" },
			{
				// Not reqd: a `collapsible` Section Break containing a mandatory
				// field crashes frappe.ui.Dialog's construction (has_missing_mandatory()
				// reads this.layout.doc, which is still undefined at that point for a
				// bare Dialog). The default below guarantees a value without reqd.
				fieldtype: "Date",
				fieldname: "posting_date",
				label: __("Posting Date"),
				default: frappe.datetime.get_today(),
			},
			{ fieldtype: "Small Text", fieldname: "remarks", label: __("Remarks") },
			{ fieldtype: "Section Break" },
			{ fieldtype: "HTML", fieldname: "session_log" },
		];

		if (this.kind === "pay" || this.kind === "receive") {
			const default_party_type = this.kind === "receive" ? "Customer" : "Supplier";
			return [
				{
					fieldtype: "Select",
					fieldname: "party_type",
					label: __("Party Type"),
					options: ["Customer", "Supplier"],
					default: default_party_type,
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
				{ fieldtype: "Currency", fieldname: "amount", label: __("Amount"), reqd: 1 },
				...tail_fields,
			];
		}

		if (this.kind === "contra") {
			return [
				{
					fieldtype: "Link",
					fieldname: "mode_of_payment_from",
					label: __("From"),
					options: "Mode of Payment",
					reqd: 1,
					description: __("The cash/bank ledger money moves out of."),
				},
				{
					fieldtype: "Link",
					fieldname: "mode_of_payment_to",
					label: __("To"),
					options: "Mode of Payment",
					reqd: 1,
					description: __("The cash/bank ledger money moves into."),
				},
				{ fieldtype: "Column Break" },
				{ fieldtype: "Currency", fieldname: "amount", label: __("Amount"), reqd: 1 },
				...tail_fields,
			];
		}

		if (this.kind === "journal") {
			return [
				{
					fieldtype: "Link",
					fieldname: "debit_account",
					label: __("Debit Account"),
					options: "Account",
					reqd: 1,
					get_query: NON_PARTY_ACCOUNT_QUERY,
				},
				{
					fieldtype: "Link",
					fieldname: "credit_account",
					label: __("Credit Account"),
					options: "Account",
					reqd: 1,
					get_query: NON_PARTY_ACCOUNT_QUERY,
				},
				{ fieldtype: "Column Break" },
				{ fieldtype: "Currency", fieldname: "amount", label: __("Amount"), reqd: 1 },
				...tail_fields,
			];
		}

		// sales / purchase — single item line; posts as a plain accounting
		// document (update_stock left off), so no warehouse field is needed.
		const party_field =
			this.kind === "sales"
				? {
						fieldtype: "Link",
						fieldname: "customer",
						label: __("Customer"),
						options: "Customer",
						reqd: 1,
				  }
				: {
						fieldtype: "Link",
						fieldname: "supplier",
						label: __("Supplier"),
						options: "Supplier",
						reqd: 1,
				  };
		return [
			party_field,
			{
				fieldtype: "Link",
				fieldname: "item_code",
				label: __("Item"),
				options: "Item",
				reqd: 1,
			},
			{ fieldtype: "Column Break" },
			{ fieldtype: "Float", fieldname: "qty", label: __("Qty"), reqd: 1, default: 1 },
			{ fieldtype: "Currency", fieldname: "rate", label: __("Rate"), reqd: 1 },
			...tail_fields,
		];
	}

	first_field_name() {
		return KIND_FIRST_FIELD[this.kind];
	}

	focus_first_field() {
		this.dialog.get_field(this.first_field_name()).set_focus();
	}

	bind_enter_to_submit() {
		// Lets the accountant hit Enter after the last field instead of
		// reaching for the mouse — mirrors Tally staying fully on the keyboard.
		this.dialog.get_field(KIND_SUBMIT_FIELD[this.kind]).$input.on("keydown", (e) => {
			if (e.key === "Enter") {
				e.preventDefault();
				this.submit();
			}
		});
	}

	submit() {
		// Enter on the last field calls this directly, and disable_primary_action()
		// only stops the button, so a second Enter (or a held key) before the
		// server replies would post the same voucher twice.
		if (this.submitting) return;

		const values = this.dialog.get_values();
		if (!values) return;

		let method, args;
		if (this.kind === "pay" || this.kind === "receive") {
			method = "tally_setu.api.create_voucher";
			args = {
				payment_type: this.kind === "receive" ? "Receive" : "Pay",
				party_type: values.party_type,
				party: values.party,
				amount: values.amount,
				mode_of_payment: values.mode_of_payment,
				reference_no: values.reference_no,
				remarks: values.remarks,
				posting_date: values.posting_date,
			};
		} else if (this.kind === "contra") {
			method = "tally_setu.api.create_voucher";
			args = {
				payment_type: "Internal Transfer",
				amount: values.amount,
				mode_of_payment_from: values.mode_of_payment_from,
				mode_of_payment_to: values.mode_of_payment_to,
				reference_no: values.reference_no,
				remarks: values.remarks,
				posting_date: values.posting_date,
			};
		} else if (this.kind === "journal") {
			method = "tally_setu.api.create_journal_voucher";
			args = {
				debit_account: values.debit_account,
				credit_account: values.credit_account,
				amount: values.amount,
				reference_no: values.reference_no,
				remarks: values.remarks,
				posting_date: values.posting_date,
			};
		} else if (this.kind === "sales") {
			method = "tally_setu.api.create_sales_voucher";
			args = {
				customer: values.customer,
				item_code: values.item_code,
				qty: values.qty,
				rate: values.rate,
				reference_no: values.reference_no,
				remarks: values.remarks,
				posting_date: values.posting_date,
			};
		} else {
			method = "tally_setu.api.create_purchase_voucher";
			args = {
				supplier: values.supplier,
				item_code: values.item_code,
				qty: values.qty,
				rate: values.rate,
				reference_no: values.reference_no,
				remarks: values.remarks,
				posting_date: values.posting_date,
			};
		}

		this.submitting = true;
		this.dialog.disable_primary_action();
		frappe.call({
			method,
			args,
			callback: (r) => {
				this.dialog.enable_primary_action();
				if (!r.exc && r.message) {
					this.on_created(r.message);
				}
			},
			error: () => this.dialog.enable_primary_action(),
			// Runs whether the call worked, failed, or never got an answer.
			always: () => {
				this.submitting = false;
			},
		});
	}

	on_created(result) {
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
		this.reset_for_next_entry();
	}

	reset_for_next_entry() {
		// Tally never leaves you on a "saved" screen — it re-presents a blank
		// voucher immediately so the accountant stays in keyboard flow.
		this.dialog.clear();
		if (this.kind === "pay" || this.kind === "receive") {
			this.dialog.set_value("party_type", this.kind === "receive" ? "Customer" : "Supplier");
		}
		this.dialog.set_value("posting_date", frappe.datetime.get_today());
		this.render_log();
		this.focus_first_field();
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
					`<div class="text-muted small">${frappe.utils.escape_html(
						row.name
					)} — ${frappe.utils.escape_html(row.party)} — ${format_currency(
						row.amount
					)}</div>`
			)
			.join("");
		field.$wrapper.html(
			`<div class="text-muted" style="margin-top: -10px;"><strong>${__(
				"This session"
			)}:</strong>${rows}</div>`
		);
	}
}
