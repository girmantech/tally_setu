// Bill-wise settlement on a Payment or Receipt, as Tally's "Agst Ref": the party's
// unpaid bills, oldest first, with how much of this voucher goes against each.
//
// The amount is spread over the oldest bills first, which is what an accountant does
// most of the time, and the split can be changed bill by bill. Once someone edits a
// bill's amount, the spreading stops and their figures stand. Whatever the bills
// don't take stays on the party's account as an advance ("On Account").

export class BillAllocation {
	constructor({ parent, on_change }) {
		this.on_change = on_change || (() => {});
		this.$wrapper = $(`<div class="ts-bills"></div>`).appendTo(parent);
		this.reset();
	}

	reset() {
		this.bills = [];
		this.allocated = [];
		this.manual = false;
		this.amount = 0;
		this.request = (this.request || 0) + 1;
		this.$wrapper.empty().hide();
	}

	// The party's pending bills, from the server. Anything older still on its way back
	// is ignored, so changing the party quickly can't show the wrong party's bills.
	load(party_type, party, company, currency) {
		this.reset();
		this.currency = currency;
		if (!party_type || !party) return;

		const request = this.request;
		frappe
			.xcall("tally_setu.api.get_pending_bills", { party_type, party, company })
			.then((bills) => {
				if (request !== this.request) return;
				this.bills = bills || [];
				this.allocated = this.bills.map(() => 0);
				this.spread();
				this.render();
			})
			.catch(() => {});
	}

	set_amount(amount) {
		this.amount = flt(amount);
		if (!this.manual) this.spread();
		this.render();
	}

	// The amount over the oldest bills first.
	spread() {
		let left = this.amount;
		this.allocated = this.bills.map((bill) => {
			const take = Math.max(Math.min(left, bill.outstanding_amount), 0);
			left -= take;
			return flt(take, 2);
		});
	}

	total() {
		return flt(
			this.allocated.reduce((sum, value) => sum + flt(value), 0),
			2
		);
	}

	over_allocated() {
		return this.total() - this.amount > 0.005;
	}

	get_references() {
		return this.bills
			.map((bill, i) => ({
				reference_doctype: bill.voucher_type,
				reference_name: bill.voucher_no,
				allocated_amount: flt(this.allocated[i], 2),
			}))
			.filter((ref) => ref.allocated_amount > 0);
	}

	contains(element) {
		return this.$wrapper[0].contains(element);
	}

	inputs() {
		return this.$wrapper.find("input.ts-bill-amount").toArray();
	}

	// Enter on a bill's amount goes to the next bill; returns false after the last.
	focus_next(input) {
		const inputs = this.inputs();
		const next = inputs[inputs.indexOf(input) + 1];
		if (!next) return false;
		next.focus();
		next.select();
		return true;
	}

	money(value) {
		return format_currency(value, this.currency);
	}

	render() {
		if (!this.bills.length) {
			this.$wrapper.empty().hide();
			return;
		}

		const rows = this.bills
			.map(
				(bill, i) => `<tr>
					<td>${frappe.utils.escape_html(bill.voucher_no)}${
					bill.bill_no
						? ` <span class="text-muted">(${frappe.utils.escape_html(
								bill.bill_no
						  )})</span>`
						: ""
				}</td>
					<td>${frappe.datetime.str_to_user(bill.posting_date)}</td>
					<td>${bill.due_date ? frappe.datetime.str_to_user(bill.due_date) : ""}</td>
					<td class="text-right">${this.money(bill.outstanding_amount)}</td>
					<td class="text-right"><input type="text" inputmode="decimal"
						class="form-control input-xs text-right ts-bill-amount" data-index="${i}"
						value="${this.allocated[i] ? format_number(this.allocated[i], null, 2) : ""}"></td>
				</tr>`
			)
			.join("");

		this.$wrapper
			.html(
				`<div class="ts-bills-title">${__("Bill-wise: against pending bills")}</div>
				<table class="ts-lines-table">
					<thead><tr>
						<th>${__("Bill")}</th><th>${__("Date")}</th><th>${__("Due")}</th>
						<th class="text-right">${__("Pending")}</th>
						<th class="text-right" style="width: 140px">${__("Against This Voucher")}</th>
					</tr></thead>
					<tbody>${rows}</tbody>
				</table>
				<div class="ts-bills-summary"></div>`
			)
			.show();

		// Typing over a bill's amount replaces it, as in Tally.
		this.$wrapper.find("input.ts-bill-amount").on("focus", (e) => e.target.select());
		this.$wrapper.find("input.ts-bill-amount").on("input", (e) => {
			this.manual = true;
			this.allocated[cint(e.target.dataset.index)] = flt(e.target.value);
			this.render_summary();
			this.on_change();
		});
		this.render_summary();
	}

	render_summary() {
		const total = this.total();
		const on_account = flt(this.amount - total, 2);
		const parts = [`${__("Against bills")}: <b>${this.money(total)}</b>`];
		if (on_account > 0)
			parts.push(`${__("On account (advance)")}: <b>${this.money(on_account)}</b>`);
		if (this.over_allocated()) {
			parts.push(
				`<span class="text-danger">${__("The bills take more than the amount")}</span>`
			);
		}
		this.$wrapper.find(".ts-bills-summary").html(parts.join(" · "));
	}
}
