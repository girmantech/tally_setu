import { get_key_label } from "./shortcut_registry";
import { LineTable, is_unpicked, pick_suggestion } from "./voucher_lines";
import { BillAllocation } from "./voucher_bills";
import { KIND_DOCTYPE, VoucherHistory, voucher_links } from "./voucher_history";

const KIND_LABEL = {
	pay: __("Payment"),
	receive: __("Receipt"),
	contra: __("Contra"),
	journal: __("Journal"),
	sales: __("Sales"),
	purchase: __("Purchase"),
};

// The order Enter walks through, as in Tally's voucher screen. Fields not listed
// (Party Type, Date) are still reachable with Tab, the mouse, or F2 for the date.
// A hidden field (Reference No on a Cash entry) is skipped. "items" and "lines" are
// grids of their own (see voucher_lines.js); Enter on an empty line leaves them. Enter
// on the last field, the Narration, saves the voucher.
const FLOW = {
	pay: ["account", "party", "amount", "reference_no", "remarks"],
	receive: ["account", "party", "amount", "reference_no", "remarks"],
	contra: ["account_from", "account_to", "amount", "reference_no", "remarks"],
	journal: ["lines", "remarks"],
	sales: ["customer", "items", "remarks"],
	purchase: ["reference_no", "bill_date", "supplier", "items", "remarks"],
};

// Filled in before anyone types, so they don't count as an entry worth asking about
// on Esc, and they carry over to the next voucher after a save, as in Tally.
const PREFILLED = ["account", "account_from"];
const KEPT_AFTER_SAVE = ["account", "account_from", "party_type", "posting_date"];

// Fields with a "Cur Bal" line under them, and how to ask for that balance.
const BALANCE_OF = {
	account: (v) => ({ account: v.account }),
	account_from: (v) => ({ account: v.account_from }),
	account_to: (v) => ({ account: v.account_to }),
	party: (v) => v.party_type && { party_type: v.party_type, party: v.party },
	customer: (v) => ({ party_type: "Customer", party: v.customer }),
	supplier: (v) => ({ party_type: "Supplier", party: v.supplier }),
};

// The ledger whose type decides whether ERPNext wants a reference: the Cash/Bank
// side of a Payment or Receipt, and the side money leaves on a Contra (ERPNext's
// own rule in Payment Entry.validate_transaction_reference).
const REFERENCE_SIDE = { pay: "account", receive: "account", contra: "account_from" };

// A journal line can't be a party ledger (that needs a party: use a Payment or
// Receipt) or a stock ledger (ERPNext moves those only through stock transactions).
const JOURNAL_EXCLUDED_TYPES = ["Receivable", "Payable", "Stock"];

const KEY_HELP = __(
	"Enter: next field · Enter on an empty line: done · Ctrl+A: save · F2: date · PageUp/PageDown: earlier vouchers · Esc: quit"
);

// Company, currency and default Cash ledger, asked for once per page load.
let defaults_request = null;
const get_defaults = () =>
	(defaults_request ||= frappe.xcall("tally_setu.api.get_voucher_defaults").catch(() => ({})));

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
			this.leave();
			this.dialog.$wrapper.remove();
		}
		this.kind = kind;
		this.make_dialog();
	}

	// Close the dialog, asking first if something has been typed into it, then run
	// `then`. Used by Alt+G, so leaving for the Gateway can't lose a voucher silently.
	close(then) {
		if (this.dialog?.display && this.has_entries()) this.ask_to_quit(then);
		else this.leave(then);
	}

	make_dialog() {
		// Shows whichever key the voucher is currently mapped to, if any.
		const key = get_key_label(this.kind);
		const title = key
			? __("Quick {0} ({1})", [KIND_LABEL[this.kind], key])
			: __("Quick {0}", [KIND_LABEL[this.kind]]);

		this.balance_requests = {};
		this.account_types = {};
		this.tables = {};

		this.dialog = new frappe.ui.Dialog({
			title,
			// Room for the item and ledger grids and the list of bills.
			size: this.kind === "contra" ? null : "large",
			// Bootstrap finishes hiding a fading modal (removing its backdrop and
			// the page's scroll lock) only when its transition ends, and ignores a
			// hide() while one is still running. Switching voucher type hides one
			// dialog and shows the next straight away, so with the fade the old
			// backdrop was left over the page and the Desk stayed greyed out.
			animate: false,
			// Enter moves to the next field, as in Tally; see bind_keys().
			no_submit_on_enter: true,
			fields: this.get_fields(),
			primary_action_label: __("Create {0}", [KIND_LABEL[this.kind]]),
			primary_action: () => this.submit(),
		});

		this.dialog.show();
		this.dialog.$wrapper.addClass("ts-voucher");
		// A line or two, like Tally's Narration, not the default tall text box.
		this.dialog.get_field("remarks").$input.css("height", "64px");
		this.make_grids();
		this.history = new VoucherHistory({
			parent: this.dialog.get_field("history").$wrapper,
			kind: this.kind,
			label: KIND_LABEL[this.kind],
		});
		this.bind_keys();
		this.ask_before_closing();
		this.render_log();
		this.focus_first_field();

		get_defaults().then((defaults) => {
			this.company = defaults.company;
			this.currency = defaults.currency;
			// Tally starts a Payment, Receipt or Contra on Cash.
			const cash_field = { pay: "account", receive: "account", contra: "account_from" }[
				this.kind
			];
			if (cash_field && defaults.cash_account && !this.dialog.get_value(cash_field)) {
				this.dialog.set_value(cash_field, defaults.cash_account);
			}
		});
	}

	get_fields() {
		const on_change = (fieldname) => () => this.on_change(fieldname);
		const balance = (fieldname) => ({ fieldtype: "HTML", fieldname: `${fieldname}_balance` });
		const cash_or_bank = (fieldname, label) => [
			{
				fieldtype: "Link",
				fieldname,
				label,
				options: "Account",
				reqd: 1,
				get_query: () => ({
					filters: {
						account_type: ["in", ["Cash", "Bank"]],
						is_group: 0,
						...(this.company ? { company: this.company } : {}),
					},
				}),
				change: on_change(fieldname),
			},
			balance(fieldname),
		];
		const date = {
			// Not reqd, and kept outside any collapsible section: a mandatory field in
			// one crashes frappe.ui.Dialog's construction. The default guarantees a value.
			fieldtype: "Date",
			fieldname: "posting_date",
			label: __("Date"),
			default: frappe.datetime.get_today(),
			description: __("Press F2 to change"),
			change: on_change("posting_date"),
		};
		const amount = {
			fieldtype: "Currency",
			fieldname: "amount",
			label: __("Amount"),
			reqd: 1,
			change: on_change("amount"),
		};
		const reference = {
			// Shown, and required, only when a Bank ledger is chosen: ERPNext refuses a
			// bank entry without one, and a made-up number would end up in bank
			// reconciliation.
			fieldtype: "Data",
			fieldname: "reference_no",
			label: __("Reference No"),
			hidden: 1,
			description: __("Cheque or transaction number"),
		};
		const narration = [
			{ fieldtype: "Section Break" },
			{ fieldtype: "Small Text", fieldname: "remarks", label: __("Narration") },
			{ fieldtype: "HTML", fieldname: "key_help" },
			{ fieldtype: "Section Break" },
			{ fieldtype: "HTML", fieldname: "history" },
			{ fieldtype: "HTML", fieldname: "session_log" },
		];

		if (this.kind === "pay" || this.kind === "receive") {
			return [
				...cash_or_bank("account", __("Account")),
				{
					fieldtype: "Select",
					fieldname: "party_type",
					label: __("Party Type"),
					options: ["Customer", "Supplier"],
					default: this.kind === "receive" ? "Customer" : "Supplier",
					reqd: 1,
					change: on_change("party_type"),
				},
				{
					fieldtype: "Dynamic Link",
					fieldname: "party",
					label: __("Party"),
					options: "party_type",
					reqd: 1,
					change: on_change("party"),
				},
				balance("party"),
				{ fieldtype: "Column Break" },
				date,
				amount,
				reference,
				{ fieldtype: "Section Break" },
				{ fieldtype: "HTML", fieldname: "bills" },
				...narration,
			];
		}

		if (this.kind === "contra") {
			return [
				...cash_or_bank("account_from", __("From")),
				...cash_or_bank("account_to", __("To")),
				{ fieldtype: "Column Break" },
				date,
				amount,
				reference,
				...narration,
			];
		}

		if (this.kind === "journal") {
			return [
				date,
				{ fieldtype: "Section Break", label: __("Particulars") },
				{ fieldtype: "HTML", fieldname: "lines" },
				{ fieldtype: "HTML", fieldname: "totals" },
				...narration,
			];
		}

		// sales / purchase — posts as a plain accounting document (update_stock left
		// off), so no warehouse is needed.
		const party = this.kind === "sales" ? "customer" : "supplier";
		// The number and date on the supplier's own bill come first, as in Tally. Neither
		// is required, as in ERPNext.
		const supplier_invoice = [
			{ fieldtype: "Data", fieldname: "reference_no", label: __("Supplier Invoice No") },
			{ fieldtype: "Column Break" },
			{
				fieldtype: "Date",
				fieldname: "bill_date",
				label: __("Supplier Invoice Date"),
				change: on_change("bill_date"),
			},
			{ fieldtype: "Section Break", hide_border: 1 },
		];
		return [
			...(this.kind === "purchase" ? supplier_invoice : []),
			{
				fieldtype: "Link",
				fieldname: party,
				label: party === "customer" ? __("Customer") : __("Supplier"),
				options: party === "customer" ? "Customer" : "Supplier",
				reqd: 1,
				change: on_change(party),
			},
			balance(party),
			{ fieldtype: "Column Break" },
			date,
			{ fieldtype: "Section Break", label: __("Items") },
			{ fieldtype: "HTML", fieldname: "items" },
			{ fieldtype: "HTML", fieldname: "totals" },
			...narration,
		];
	}

	// The item grid (Sales, Purchase), the Dr/Cr grid (Journal) and the list of
	// bills (Payment, Receipt).
	make_grids() {
		const money = (value) => (value ? format_currency(value, this.currency) : "");
		const after = (fieldname) => () => this.focus_field(this.next_in_flow(fieldname));

		if (this.kind === "sales" || this.kind === "purchase") {
			this.tables.items = new LineTable({
				parent: this.dialog.get_field("items").$wrapper,
				columns: [
					{
						fieldname: "item_code",
						label: __("Item"),
						fieldtype: "Link",
						options: "Item",
					},
					{ fieldname: "qty", label: __("Qty"), fieldtype: "Float", width: "90px" },
					{
						fieldname: "rate",
						label: __("Rate"),
						fieldtype: "Currency",
						width: "130px",
					},
					{
						fieldname: "amount",
						label: __("Amount"),
						width: "130px",
						align: "right",
						compute: (v) => money(flt(v.qty) * flt(v.rate)),
					},
				],
				on_change: (row, fieldname) => this.item_changed(row, fieldname),
				on_leave: after("items"),
			});
		}

		if (this.kind === "purchase") {
			// As the number is typed, so the date is there by the time Enter reaches it.
			this.dialog.get_field("reference_no").$input.on("input", () => this.fill_bill_date());
		}

		if (this.kind === "journal") {
			this.tables.lines = new LineTable({
				parent: this.dialog.get_field("lines").$wrapper,
				columns: [
					{
						fieldname: "account",
						label: __("Account"),
						fieldtype: "Link",
						options: "Account",
						get_query: () => ({
							filters: {
								is_group: 0,
								account_type: ["not in", JOURNAL_EXCLUDED_TYPES],
								...(this.company ? { company: this.company } : {}),
							},
						}),
					},
					{
						fieldname: "debit",
						label: __("Debit"),
						fieldtype: "Currency",
						width: "150px",
					},
					{
						fieldname: "credit",
						label: __("Credit"),
						fieldtype: "Currency",
						width: "150px",
						// A line is on one side only: with a debit, Enter goes on to the
						// next line.
						skip: (v) => flt(v.debit) > 0,
					},
				],
				on_change: (row, fieldname) => this.journal_changed(row, fieldname),
				on_leave: after("lines"),
			});
		}

		if (this.kind === "pay" || this.kind === "receive") {
			this.bills = new BillAllocation({ parent: this.dialog.get_field("bills").$wrapper });
			// The split follows the amount as it is typed, not only once Enter is pressed.
			const amount = this.dialog.get_field("amount");
			amount.$input.on("input", () =>
				this.bills.set_amount(amount.parse(amount.$input.val()))
			);
		}
	}

	on_change(fieldname) {
		if (fieldname === "party_type") {
			this.dialog.set_value("party", "");
			this.show_balance("party");
			this.bills?.reset();
			return;
		}
		if (BALANCE_OF[fieldname]) this.show_balance(fieldname);
		if (fieldname === "party") this.load_bills();
		if (fieldname === "amount") this.bills?.set_amount(this.dialog.get_value("amount"));
		if (fieldname === "posting_date" && this.kind === "purchase") this.fill_bill_date();
		// An item's tax can depend on the date of the supplier's invoice.
		if (fieldname === "bill_date") this.schedule_preview();
		if (fieldname === "customer" || fieldname === "supplier") {
			// A party can have its own prices: rates we filled in are looked up again.
			this.tables.items?.rows.forEach((row) => this.fill_rate(row));
			this.schedule_preview();
		}
	}

	// The dialog's values, read without Frappe's get_values(), which redraws every
	// field from its saved value and so wipes what is being typed into one right now
	// (a fast typist is already in Amount when the party's balance is looked up).
	current_values() {
		const values = {};
		Object.keys(this.dialog.fields_dict).forEach((fieldname) => {
			const value = this.dialog.get_value(fieldname);
			if (value !== undefined && value !== null && value !== "") values[fieldname] = value;
		});
		return values;
	}

	load_bills() {
		const { party_type, party } = this.current_values();
		this.bills?.load(party_type, party, this.company, this.currency);
		// The amount already typed is spread over the bills once they arrive.
		const amount = this.dialog.get_field("amount");
		setTimeout(() => this.bills?.set_amount(amount.parse(amount.$input.val())), 0);
	}

	// "Cur Bal: ₹ 19,800.00 Dr" under a ledger or party, as Tally shows it.
	show_balance(fieldname) {
		const html = this.dialog.get_field(`${fieldname}_balance`);
		if (!html) return;

		const args =
			this.dialog.get_value(fieldname) && BALANCE_OF[fieldname](this.current_values());
		const request = (this.balance_requests[fieldname] =
			(this.balance_requests[fieldname] || 0) + 1);
		const latest = () => request === this.balance_requests[fieldname];

		if (!args) {
			html.$wrapper.html("");
			delete this.account_types[fieldname];
			this.update_reference();
			return;
		}

		frappe
			.xcall("tally_setu.api.get_ledger_balance", { ...args, company: this.company })
			.then((result) => {
				if (!latest()) return;
				if ("account_type" in result) {
					this.account_types[fieldname] = result.account_type;
					this.update_reference();
				}
				html.$wrapper.html(
					"balance" in result
						? `<div class="small text-muted" style="margin: -6px 0 12px">${__(
								"Cur Bal"
						  )}: ${this.format_balance(result.balance)}</div>`
						: ""
				);
			})
			.catch(() => latest() && html.$wrapper.html(""));
	}

	format_balance(balance) {
		const amount = format_currency(Math.abs(balance), this.currency);
		if (balance > 0) return `${amount} ${__("Dr")}`;
		if (balance < 0) return `${amount} ${__("Cr")}`;
		return amount;
	}

	// Reference No appears, and is required, while the ledger ERPNext checks is a
	// Bank one, and disappears for Cash.
	update_reference() {
		const side = REFERENCE_SIDE[this.kind];
		if (!side) return;

		const needed = this.account_types[side] === "Bank";
		const field = this.dialog.get_field("reference_no");
		if (!!field.df.reqd === needed) return;

		field.df.hidden = needed ? 0 : 1;
		field.df.reqd = needed ? 1 : 0;
		field.refresh();
	}

	// The supplier's invoice date starts as the voucher's date once there is an invoice
	// number, as Tally fills it in, and follows both until another date is typed.
	fill_bill_date() {
		const current = this.dialog.get_value("bill_date") || "";
		if (current && current !== this.filled_bill_date) return;

		const number = this.dialog.get_field("reference_no").$input.val().trim();
		this.filled_bill_date = number ? this.dialog.get_value("posting_date") : "";
		if (current !== this.filled_bill_date) {
			this.dialog.set_value("bill_date", this.filled_bill_date);
		}
	}

	// ---- Items (Sales, Purchase) -------------------------------------------------

	item_changed(row, fieldname) {
		if (row && fieldname === "item_code") {
			const values = this.tables.items.row_values(row);
			// Qty 1 for a new line, unless one is typed already: the item is checked
			// with the server first, so a fast typist may be in the qty cell by now.
			if (values.item_code && !flt(values.qty)) this.tables.items.set_value(row, "qty", 1);
			this.fill_rate(row);
		}
		this.schedule_preview();
	}

	// The rate ERPNext would use for this item and party. A rate the user typed is
	// left alone; only an empty one, or one we filled in before, is replaced.
	fill_rate(row) {
		const table = this.tables.items;
		const values = table.row_values(row);
		// Half-typed text isn't an item yet; the rate comes once one is picked.
		if (!values.item_code || is_unpicked(row.controls.item_code)) return;
		if (flt(values.rate) && flt(values.rate) !== row.auto.rate) return;

		const item = values.item_code;
		const party = this.dialog.get_value(this.kind === "sales" ? "customer" : "supplier");
		frappe
			.xcall("tally_setu.api.get_item_rate", {
				item_code: item,
				voucher: this.kind,
				party,
				posting_date: this.dialog.get_value("posting_date"),
				company: this.company,
			})
			.then(({ rate }) => {
				const now = table.row_values(row);
				if (now.item_code !== item || (flt(now.rate) && flt(now.rate) !== row.auto.rate)) {
					return;
				}
				if (!rate) return;
				row.auto.rate = rate;
				table.set_value(row, "rate", rate);
			})
			.catch(() => {});
	}

	item_lines() {
		return (this.tables.items?.get_values() || []).map((line) => ({
			item_code: line.item_code,
			qty: flt(line.qty),
			rate: flt(line.rate),
		}));
	}

	// The totals ERPNext would post, taxes (such as GST) included, asked of the
	// server a moment after the last change, so typing isn't slowed down.
	schedule_preview() {
		clearTimeout(this.preview_timer);
		this.render_item_totals(null);
		this.preview_timer = setTimeout(() => this.preview(), 350);
	}

	preview() {
		const lines = this.item_lines();
		const party = this.dialog.get_value(this.kind === "sales" ? "customer" : "supplier");
		const request = (this.preview_request = (this.preview_request || 0) + 1);
		if (!lines.length || !party) return;

		frappe
			.xcall("tally_setu.api.preview_item_voucher", {
				voucher: this.kind,
				party,
				items: lines,
				posting_date: this.dialog.get_value("posting_date"),
				company: this.company,
				bill_date: this.kind === "purchase" ? this.dialog.get_value("bill_date") : null,
			})
			.then((result) => {
				if (request === this.preview_request) this.render_item_totals(result);
			})
			.catch(() => {});
	}

	// With `result` from the server: net total, each tax line and the grand total.
	// Before it arrives: the sum of the lines, so the figure is there at once.
	render_item_totals(result) {
		const html = this.dialog.get_field("totals");
		const money = (value) => format_currency(value, this.currency);
		const net = this.item_lines().reduce((sum, line) => sum + line.qty * line.rate, 0);
		if (!net && !result?.grand_total) {
			html.$wrapper.html("");
			return;
		}

		const rows = [[__("Net Total"), money(result?.net_total ?? net)]];
		(result?.taxes || []).forEach((tax) =>
			rows.push([
				`${frappe.utils.escape_html(tax.description)}${tax.rate ? ` (${tax.rate}%)` : ""}`,
				money(tax.amount),
			])
		);
		if (result) {
			rows.push([`<b>${__("Grand Total")}</b>`, `<b>${money(result.rounded_total)}</b>`]);
		}
		html.$wrapper.html(
			`<table class="ts-totals">${rows
				.map(([label, value]) => `<tr><td>${label}</td><td>${value}</td></tr>`)
				.join("")}</table>`
		);
	}

	// ---- Dr/Cr lines (Journal) ---------------------------------------------------

	journal_totals() {
		const lines = this.tables.lines?.get_values() || [];
		const debit = flt(
			lines.reduce((sum, l) => sum + flt(l.debit), 0),
			2
		);
		const credit = flt(
			lines.reduce((sum, l) => sum + flt(l.credit), 0),
			2
		);
		return { lines, debit, credit, difference: flt(debit - credit, 2) };
	}

	journal_changed(row, fieldname) {
		// A new line's ledger, with nothing typed against it yet, gets the amount that
		// balances the voucher on the side that needs it, as Tally fills it in.
		if (row && fieldname === "account") {
			const table = this.tables.lines;
			const values = table.row_values(row);
			const others = table.rows.filter((r) => r !== row);
			const debit = others.reduce((sum, r) => sum + flt(table.row_values(r).debit), 0);
			const credit = others.reduce((sum, r) => sum + flt(table.row_values(r).credit), 0);
			const difference = flt(debit - credit, 2);
			if (values.account && !flt(values.debit) && !flt(values.credit) && difference) {
				if (difference > 0) table.set_value(row, "credit", difference);
				else table.set_value(row, "debit", -difference);
			}
		}
		this.render_journal_totals();
	}

	render_journal_totals() {
		const { debit, credit, difference } = this.journal_totals();
		const html = this.dialog.get_field("totals");
		if (!debit && !credit) {
			html.$wrapper.html("");
			return;
		}
		const money = (value) => format_currency(value, this.currency);
		html.$wrapper.html(
			`<table class="ts-totals">
				<tr><td>${__("Total Debit")}</td><td>${money(debit)}</td></tr>
				<tr><td>${__("Total Credit")}</td><td>${money(credit)}</td></tr>
				<tr class="${difference ? "text-danger" : "text-success"}"><td>${__("Difference")}</td><td>${
				difference ? money(Math.abs(difference)) : __("Balanced")
			}</td></tr>
			</table>`
		);
	}

	// ---- Moving around -------------------------------------------------------------

	first_field_name() {
		return FLOW[this.kind][0];
	}

	focus_first_field() {
		this.focus_field(this.first_field_name());
	}

	field_of(element) {
		return Object.values(this.dialog.fields_dict).find(
			(field) => field.$wrapper && field.$wrapper[0].contains(element)
		);
	}

	// The next field Enter should go to after `fieldname`, skipping hidden ones.
	// Fields not in the flow (Party Type) go on to the one after them in the form.
	next_in_flow(fieldname) {
		const flow = FLOW[this.kind].filter((name) => !this.dialog.get_field(name).df.hidden);
		if (fieldname === "party_type") return "party";
		const index = flow.indexOf(fieldname);
		return index === -1 ? flow[0] : flow[index + 1];
	}

	focus_field(fieldname) {
		if (this.tables[fieldname]) {
			this.tables[fieldname].focus();
			return;
		}
		const field = this.dialog.get_field(fieldname);
		field.set_focus();
		// Typing over a prefilled value replaces it, as in Tally.
		field.$input?.[0]?.select?.();
	}

	// Tally's keys inside the voucher:
	//   Enter            next field; in a grid, next cell; on the Narration, save
	//   Ctrl+A           save from anywhere (Tally's "Accept")
	//   F2               change the date
	//   PageUp/PageDown  earlier and later saved vouchers of this type
	//   Esc              quit, asking first if something was typed (see ask_before_closing)
	bind_keys() {
		const wrapper = this.dialog.$wrapper[0];
		this.dialog
			.get_field("key_help")
			.$wrapper.html(`<div class="small text-muted">${KEY_HELP}</div>`);

		// Esc on a message shown over the voucher closes just the message. Left alone,
		// Bootstrap would also start closing the voucher underneath (and so ask
		// "Quit?"). On the whole page, as the cursor may be anywhere by then.
		const close_cover = (e) => {
			if (e.key !== "Escape" || !this.dialog.$wrapper.hasClass("show")) return;
			const top = this.covered_by();
			if (!top) return;
			e.preventDefault();
			e.stopPropagation();
			top.hide();
			// The message took the cursor; put it back where it was.
			setTimeout(() => {
				if (
					this.covered_by() ||
					this.dialog.$wrapper[0].contains(document.activeElement)
				) {
					return;
				}
				const last = this.last_input;
				if (last && document.contains(last)) {
					last.focus();
					last.select?.();
				} else this.focus_field(this.first_field_name());
			}, 0);
		};
		document.addEventListener("keydown", close_cover, true);
		wrapper.addEventListener("focusin", (e) => {
			if (e.target.matches("input, textarea")) this.last_input = e.target;
		});
		this.dialog.$wrapper.one("hidden.bs.modal", () =>
			document.removeEventListener("keydown", close_cover, true)
		);

		// Capture phase: runs before the field's own handlers, while a Link's
		// dropdown is still open, so its Enter can pick the item first.
		wrapper.addEventListener(
			"keydown",
			(e) => {
				if (!this.dialog.display) return;

				if (
					e.ctrlKey &&
					!e.altKey &&
					!e.shiftKey &&
					!e.metaKey &&
					e.key.toLowerCase() === "a"
				) {
					e.preventDefault();
					e.stopPropagation();
					this.save();
					return;
				}

				if (
					e.key === "F2" &&
					!e.ctrlKey &&
					!e.altKey &&
					!e.shiftKey &&
					!this.f2_is_a_voucher_key()
				) {
					e.preventDefault();
					e.stopPropagation();
					const current = this.field_of(document.activeElement);
					if (current && current.df.fieldname !== "posting_date") {
						this.before_date = current.df.fieldname;
					}
					this.focus_field("posting_date");
					return;
				}

				if (
					(e.key === "PageUp" || e.key === "PageDown") &&
					!e.ctrlKey &&
					!e.altKey &&
					!e.metaKey &&
					e.target.tagName !== "TEXTAREA"
				) {
					e.preventDefault();
					e.stopPropagation();
					if (e.key === "PageUp") this.history.older();
					else this.history.newer();
					return;
				}

				if (e.key !== "Enter" || e.ctrlKey || e.altKey || e.metaKey) return;
				const field = this.field_of(e.target);
				if (!field) return;
				const fieldname = field.df.fieldname;

				if (this.tables[fieldname]) {
					this.tables[fieldname].handle_enter(e);
					return;
				}

				if (fieldname === "bills") {
					e.preventDefault();
					e.stopPropagation();
					if (!this.bills.focus_next(e.target)) {
						this.focus_field(this.next_in_flow("amount"));
					}
					return;
				}

				if (fieldname === "remarks") {
					if (e.shiftKey) return; // a new line in the narration
					e.preventDefault();
					this.save();
					return;
				}
				if (e.shiftKey) return;

				const next =
					fieldname === "posting_date"
						? this.before_date || this.first_field_name()
						: this.next_in_flow(fieldname);
				if (!next) return;

				// Picking from a list moves on at once, as choosing from a Tally list does.
				if (pick_suggestion(field, e) === "stay") return;
				e.preventDefault();
				e.stopPropagation();
				this.focus_field(next);
			},
			true
		);
	}

	// Leave F2 alone if someone has made it a voucher key.
	f2_is_a_voucher_key() {
		return (frappe.boot.tally_setu?.shortcuts || []).some((s) => s.key === "f2");
	}

	// Save from the keyboard: let the field being typed in finish (a Link checks
	// its value as it loses focus), then submit.
	save() {
		document.activeElement?.blur();
		setTimeout(() => this.submit(), 100);
	}

	// Anything typed that a fresh voucher would not already have.
	has_entries() {
		const values = this.current_values();
		const typed = FLOW[this.kind].some((name) => !PREFILLED.includes(name) && values[name]);
		return typed || Object.values(this.tables).some((table) => table.has_values());
	}

	// Another dialog open over this one (a message, the Quit? question), if any.
	// Frappe's own stack of open dialogs, not the page order: the message box is made
	// once and reused, so it can sit before this dialog in the page.
	covered_by() {
		const top = frappe.ui.open_dialogs[frappe.ui.open_dialogs.length - 1];
		return top && top !== this.dialog && top.display ? top : null;
	}

	// Esc, the × and anything else that closes the dialog ask before throwing away
	// what was typed, as Tally asks "Quit?". Y and Enter quit; N and Esc go back.
	ask_before_closing() {
		// Closed for good: off Frappe's list of open dialogs. Frappe only takes a dialog
		// off when it is the top one, and when "Quit?" is answered Yes, the question is
		// still on top as the voucher closes.
		this.dialog.$wrapper.on("hidden.bs.modal", (e) => {
			if (e.target !== this.dialog.$wrapper[0]) return;
			const open = frappe.ui.open_dialogs;
			const at = open.indexOf(this.dialog);
			if (at >= 0) open.splice(at, 1);
			if (window.cur_dialog === this.dialog)
				window.cur_dialog = open[open.length - 1] || null;
		});
		this.dialog.$wrapper.on("hide.bs.modal", (e) => {
			if (e.target !== this.dialog.$wrapper[0]) return;
			if (this.leaving || !this.has_entries()) return;
			e.preventDefault();
			// Frappe has already taken the dialog off its list of open ones by now; it
			// is staying, so put it back, or Esc and Enter stop reaching it.
			if (!frappe.ui.open_dialogs.includes(this.dialog)) {
				frappe.ui.open_dialogs.push(this.dialog);
			}
			window.cur_dialog = this.dialog;
			this.dialog.display = true;
			this.ask_to_quit();
		});
	}

	ask_to_quit(then) {
		if (this.asking) return;
		this.asking = true;

		// "No" puts the cursor back where it was.
		const was_in = this.field_of(document.activeElement)?.df.fieldname;
		const confirm = frappe.confirm(
			__("Quit this voucher? What you entered will be lost."),
			() => {
				this.asking = false;
				this.leave(then);
			},
			() => {
				this.asking = false;
				setTimeout(() => this.focus_field(was_in || this.first_field_name()), 0);
			}
		);
		// Listened for on the whole page, on the way down: Esc leaves the focus on the
		// page itself, not in this dialog. And the letter must stop here: past it, the
		// page's own shortcuts would see it (on the Gateway, a letter opens search).
		const answer = (e) => {
			const key = e.key?.toLowerCase();
			if ((key !== "y" && key !== "n") || e.ctrlKey || e.altKey || e.metaKey) return;
			e.preventDefault();
			e.stopPropagation();
			const act = () =>
				key === "y" ? confirm.get_primary_btn().trigger("click") : confirm.hide();
			// A fast typist answers while the question is still fading in, and
			// Bootstrap ignores a hide() until that finishes: answer once it has.
			if (confirm.display) act();
			else confirm.$wrapper.one("shown.bs.modal", act);
		};
		document.addEventListener("keydown", answer, true);
		confirm.$wrapper.one("hide.bs.modal", () =>
			document.removeEventListener("keydown", answer, true)
		);
	}

	leave(then) {
		this.leaving = true;
		this.dialog.hide();
		this.leaving = false;
		then && then();
	}

	// ---- Saving ------------------------------------------------------------------

	// What the grids and bills hold, checked before anything goes to the server.
	// Returns the arguments for this voucher type, or null after saying what's wrong.
	collect(values) {
		const common = {
			reference_no: values.reference_no,
			remarks: values.remarks,
			posting_date: values.posting_date,
		};

		if (this.kind === "pay" || this.kind === "receive") {
			if (this.bills.over_allocated()) {
				frappe.msgprint(__("The bills take more than the amount. Lower a bill's amount."));
				return null;
			}
			return {
				method: "tally_setu.api.create_voucher",
				args: {
					payment_type: this.kind === "receive" ? "Receive" : "Pay",
					account: values.account,
					party_type: values.party_type,
					party: values.party,
					amount: values.amount,
					references: this.bills.get_references(),
					...common,
				},
			};
		}

		if (this.kind === "contra") {
			return {
				method: "tally_setu.api.create_voucher",
				args: {
					payment_type: "Internal Transfer",
					account_from: values.account_from,
					account_to: values.account_to,
					amount: values.amount,
					...common,
				},
			};
		}

		if (this.kind === "journal") {
			const { lines, debit, credit, difference } = this.journal_totals();
			if (lines.length < 2 || !debit || !credit) {
				frappe.msgprint(__("A journal needs at least one debit and one credit line."));
				return null;
			}
			if (difference) {
				frappe.msgprint(
					__("Debit {0} and Credit {1} don't match.", [
						format_currency(debit, this.currency),
						format_currency(credit, this.currency),
					])
				);
				return null;
			}
			return {
				method: "tally_setu.api.create_journal_voucher",
				args: {
					lines: lines.map((l) => ({
						account: l.account,
						debit: flt(l.debit),
						credit: flt(l.credit),
					})),
					...common,
				},
			};
		}

		const items = this.item_lines();
		if (!items.length) {
			frappe.msgprint(__("Add at least one item."));
			return null;
		}
		// A line with no rate would post at zero; take the cursor to it instead.
		const table = this.tables.items;
		const unpriced = table.rows.find(
			(row) => table.first_value(row) && !flt(table.row_values(row).rate)
		);
		if (unpriced) {
			frappe.show_alert(
				{
					message: __("{0}: Enter a rate", [table.first_value(unpriced)]),
					indicator: "orange",
				},
				4
			);
			table.focus(unpriced, "rate");
			return null;
		}
		if (this.kind === "sales") {
			return {
				method: "tally_setu.api.create_sales_voucher",
				args: { customer: values.customer, items, ...common },
			};
		}
		return {
			method: "tally_setu.api.create_purchase_voucher",
			args: { supplier: values.supplier, items, bill_date: values.bill_date, ...common },
		};
	}

	submit() {
		// Enter on the last field calls this directly, and disable_primary_action()
		// only stops the button, so a second Enter (or a held key) before the
		// server replies would post the same voucher twice.
		if (this.submitting) return;

		const values = this.dialog.get_values();
		if (!values) return;
		const call = this.collect(values);
		if (!call) return;

		this.submitting = true;
		this.dialog.disable_primary_action();
		frappe.call({
			method: call.method,
			args: call.args,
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
		this.log.unshift({ ...result, doctype: KIND_DOCTYPE[this.kind] });
		frappe.show_alert(
			{
				message: __("{0} created for {1}: {2}", [
					result.name,
					result.party,
					format_currency(result.amount, this.currency),
				]),
				indicator: "green",
			},
			4
		);
		this.reset_for_next_entry();
	}

	reset_for_next_entry() {
		// Tally never leaves you on a "saved" screen — it re-presents a blank
		// voucher immediately so the accountant stays in keyboard flow. The
		// Cash/Bank ledger and the date stay as they were, as Tally keeps them.
		const kept = {};
		KEPT_AFTER_SAVE.forEach((name) => {
			if (this.dialog.fields_dict[name]) kept[name] = this.dialog.get_value(name);
		});

		this.dialog.clear();
		Object.keys(BALANCE_OF).forEach((name) => {
			this.dialog.get_field(`${name}_balance`)?.$wrapper.html("");
		});
		Object.values(this.tables).forEach((table) => table.clear());
		this.dialog.get_field("totals")?.$wrapper.html("");
		this.bills?.reset();
		this.history.forget();

		Object.entries(kept).forEach(([name, value]) => {
			if (value) this.dialog.set_value(name, value);
		});
		// The ledger's balance has just changed.
		["account", "account_from"].forEach((name) => {
			if (kept[name]) this.show_balance(name);
		});

		this.render_log();
		this.focus_first_field();
	}

	// The vouchers saved while this screen has been open, newest first, each with a
	// link to open it and to print it (in a new tab, so this voucher stays put).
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
						row.amount,
						this.currency
					)} &nbsp; ${row.doctype ? voucher_links(row.doctype, row.name) : ""}</div>`
			)
			.join("");
		field.$wrapper.html(
			`<div class="text-muted" style="margin-top: -10px;"><strong>${__(
				"This session"
			)}:</strong>${rows}</div>`
		);
	}
}
