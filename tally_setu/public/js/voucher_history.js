// Paging back through saved vouchers of the same type from inside the voucher screen,
// as Tally's PageUp and PageDown do: PageUp shows the one before, PageDown the one
// after, and PageDown past the newest closes the panel and returns to the blank
// voucher. Each shown voucher can be opened or printed, each in a new tab so the
// voucher being typed stays where it is.

export const KIND_DOCTYPE = {
	pay: "Payment Entry",
	receive: "Payment Entry",
	contra: "Payment Entry",
	journal: "Journal Entry",
	sales: "Sales Invoice",
	purchase: "Purchase Invoice",
};

const PAGE = 20;

export function voucher_links(doctype, name) {
	const open = `/desk/${frappe.router.slug(doctype)}/${encodeURIComponent(name)}`;
	const print = `/printview?doctype=${encodeURIComponent(doctype)}&name=${encodeURIComponent(
		name
	)}&trigger_print=1`;
	return `<a href="${open}" target="_blank" rel="noopener">${__("Open")}</a>
		· <a href="${print}" target="_blank" rel="noopener">${__("Print")}</a>`;
}

export class VoucherHistory {
	constructor({ parent, kind, label }) {
		this.kind = kind;
		this.label = label;
		this.vouchers = [];
		this.done = false; // nothing older left on the server
		this.index = -1; // -1: closed
		this.$wrapper = $(`<div class="ts-history"></div>`).appendTo(parent).hide();
	}

	is_open() {
		return this.index >= 0;
	}

	async older() {
		if (this.index + 1 >= this.vouchers.length && !this.done) await this.fetch_more();
		if (this.index + 1 >= this.vouchers.length) {
			frappe.show_alert(
				{ message: __("No earlier {0}", [this.label]), indicator: "blue" },
				2
			);
			return;
		}
		this.index += 1;
		this.render();
	}

	newer() {
		if (this.index < 0) return;
		this.index -= 1;
		this.render();
	}

	close() {
		this.index = -1;
		this.render();
	}

	// After a save the newest voucher is a new one: start again from the top.
	forget() {
		this.vouchers = [];
		this.done = false;
		this.close();
	}

	async fetch_more() {
		const more = await frappe
			.xcall("tally_setu.api.get_recent_vouchers", {
				kind: this.kind,
				start: this.vouchers.length,
				page_length: PAGE,
			})
			.catch(() => []);
		this.vouchers = this.vouchers.concat(more || []);
		if (!more || more.length < PAGE) this.done = true;
	}

	render() {
		if (this.index < 0) {
			this.$wrapper.empty().hide();
			return;
		}
		const v = this.vouchers[this.index];
		const position = `${this.index + 1} / ${this.vouchers.length}${this.done ? "" : "+"}`;
		this.$wrapper
			.html(
				`<div class="ts-history-title">${__("Earlier {0}", [this.label])} ${position}
					<span class="text-muted small">${__("PageUp: older · PageDown: newer")}</span></div>
				<table class="ts-history-table">
					<tr><td>${__("Voucher")}</td><td><b>${frappe.utils.escape_html(v.name)}</b>
						&nbsp; ${voucher_links(v.doctype, v.name)}</td></tr>
					<tr><td>${__("Date")}</td><td>${frappe.datetime.str_to_user(v.posting_date)}</td></tr>
					<tr><td>${__("Particulars")}</td><td>${frappe.utils.escape_html(v.party || "")}</td></tr>
					<tr><td>${__("Amount")}</td><td>${format_currency(v.amount)}</td></tr>
					${
						v.remarks
							? `<tr><td>${__("Narration")}</td><td>${frappe.utils.escape_html(
									v.remarks
							  )}</td></tr>`
							: ""
					}
				</table>`
			)
			.show();
		// It sits at the foot of the voucher, often below the fold, and the dialog's
		// footer (with the save button) stays over the bottom edge: bring it to the middle.
		this.$wrapper[0].scrollIntoView({ block: "center" });
	}
}
