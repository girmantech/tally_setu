// A small grid of voucher lines — the items on a Sales or Purchase voucher, the Dr and
// Cr lines on a Journal — that is filled in from the keyboard the way Tally's voucher
// screens are:
//
//   Enter                     next cell; after a line's last cell, the next line (a new
//                             one appears as soon as the last line has something in it)
//   Enter on an empty line    leave the grid, once at least one line is filled in —
//                             Tally ends the item or ledger list the same way
//
// A line whose first cell (the item or account) is empty is a blank line and is left
// out; clearing that cell is how a line is dropped, and the × at the end of a line does
// the same with the mouse.
//
// Each cell is an ordinary Frappe control (Link, Float, Currency), so a Link cell has
// the usual search dropdown and checks what is typed into it.

// Fields where the arrow keys were used to move through the list since the last typing,
// and fields typed into since an entry was last picked from their list.
const browsed = new WeakSet();
const unpicked = new WeakSet();
document.addEventListener(
	"keydown",
	(e) => {
		if (e.key === "ArrowDown" || e.key === "ArrowUp") browsed.add(e.target);
	},
	true
);
document.addEventListener(
	"input",
	(e) => {
		browsed.delete(e.target);
		unpicked.add(e.target);
	},
	true
);
document.addEventListener("awesomplete-selectcomplete", (e) => unpicked.delete(e.target), true);

// Text typed into this Link that hasn't been picked from its list (yet).
export function is_unpicked(control) {
	const input = control?.$input?.[0];
	return Boolean(input && input.value && unpicked.has(input));
}

// Enter on a Link field whose list of suggestions is open: pick the highlighted entry
// now, rather than leaving it to the list's own Enter handling. Frappe takes a moment to
// do that, and a fast typist's next keys would land in this field instead of the next.
//
// "Create a new …" and "Advanced Search" are picked only when reached with the arrow
// keys. Before the search results arrive they are all the list holds, and an Enter
// pressed a moment too early would otherwise open a new Item or Customer form.
//
// Text typed into a Link and not yet picked from its list, with no list to pick from
// (the search hasn't answered), also keeps the cursor here: leaving would check the half-typed
// text and say it doesn't exist. The next Enter, once the list is up, picks from it.
//
// Returns "moved" if the cursor may go on, "stay" if it should stay in this field, or
// null if nothing was picked.
export function pick_suggestion(control, e) {
	const list = control?.awesomplete;
	if (!list || !list.opened || list.index < 0) {
		const input = control?.df?.fieldtype === "Link" && control.$input?.[0];
		if (input && input.value && unpicked.has(input)) {
			e.preventDefault();
			e.stopPropagation();
			return "stay";
		}
		return null;
	}
	const entry = list.suggestions?.[list.index];
	const action = String(entry?.value ?? "").includes("__link_option");
	e.preventDefault();
	e.stopPropagation();
	if (action && !browsed.has(e.target)) return "stay";
	list.select(undefined, undefined, e);
	// Frappe refuses an entry that doesn't match what is typed: the list still shows the
	// results for the earlier text while the search for the new one is on its way. The
	// list then stays open, and so does the cursor, until the right results are up.
	if (list.opened) return "stay";
	return action ? "stay" : "moved";
}

export class LineTable {
	// columns: [{ fieldname, label, fieldtype, options, get_query, width, align,
	//             compute(values) -> text for a read-only cell,
	//             skip(values) -> true to step over this cell on Enter }]
	// on_change(row, fieldname): a cell's value changed
	// on_leave(): Enter on an empty line, with at least one line filled in
	constructor({ parent, columns, on_change, on_leave }) {
		this.columns = columns;
		this.on_change = on_change || (() => {});
		this.on_leave = on_leave || (() => {});
		this.rows = [];

		this.$wrapper = $(`<div class="ts-lines"></div>`).appendTo(parent);
		this.$table = $(
			`<table class="ts-lines-table"><thead><tr></tr></thead><tbody></tbody></table>`
		).appendTo(this.$wrapper);
		const $head = this.$table.find("thead tr");
		this.columns.forEach((col) =>
			$(`<th></th>`)
				.text(col.label)
				.css({ width: col.width || "auto", textAlign: col.align || "left" })
				.appendTo($head)
		);
		$(`<th class="ts-lines-remove-col"></th>`).appendTo($head);
		this.$body = this.$table.find("tbody");
		// A Link cell opens its list of suggestions as soon as it gets the cursor, with
		// the first one highlighted. Only an entry picked with the arrow keys counts as
		// chosen; see handle_enter.
		this.$wrapper.on("keydown", (e) => {
			if (e.key === "ArrowDown" || e.key === "ArrowUp") this.browsing = e.target;
		});
		// Typing, or moving to another cell, starts over.
		this.$wrapper.on("input focusin", () => (this.browsing = null));
		this.add_row();
	}

	get editable() {
		return this.columns.filter((col) => !col.compute);
	}

	add_row(values = {}) {
		const row = { controls: {}, $cells: {}, auto: {} };
		row.$tr = $(`<tr></tr>`).appendTo(this.$body);

		this.columns.forEach((col) => {
			const $td = $(`<td></td>`)
				.css({ textAlign: col.align || "left" })
				.appendTo(row.$tr);
			row.$cells[col.fieldname] = $td;
			if (col.compute) return;

			const control = frappe.ui.form.make_control({
				df: {
					fieldname: col.fieldname,
					fieldtype: col.fieldtype,
					options: col.options,
					get_query: col.get_query,
					placeholder: col.placeholder || "",
					change: () => this.changed(row, col.fieldname),
				},
				parent: $td,
				render_input: true,
				only_input: true,
			});
			control.refresh();
			if (values[col.fieldname] !== undefined) control.set_value(values[col.fieldname]);
			row.controls[col.fieldname] = control;
		});

		$(`<td class="ts-lines-remove-col"><button type="button" class="btn btn-xs btn-link text-muted"
			tabindex="-1" title="${__("Remove line")}">×</button></td>`)
			.appendTo(row.$tr)
			.find("button")
			.on("click", () => this.remove_row(row));

		this.rows.push(row);
		this.refresh_computed(row);
		return row;
	}

	remove_row(row) {
		row.$tr.remove();
		this.rows = this.rows.filter((r) => r !== row);
		if (!this.rows.length) this.add_row();
		this.on_change(null, null);
	}

	changed(row, fieldname) {
		this.refresh_computed(row);
		// A line with something in it gets a blank line after it, ready for the next.
		if (row === this.rows[this.rows.length - 1] && this.first_value(row)) this.add_row();
		this.on_change(row, fieldname);
	}

	refresh_computed(row) {
		const values = this.row_values(row);
		this.columns
			.filter((col) => col.compute)
			.forEach((col) => row.$cells[col.fieldname].html(col.compute(values) || ""));
	}

	// A number is read from what is in its box right now: a control's own value only
	// catches up on Enter or on leaving the cell, and a server reply (a rate, say)
	// arriving in between must not be mistaken for an empty cell.
	row_values(row) {
		const values = {};
		Object.entries(row.controls).forEach(([fieldname, control]) => {
			const numeric = ["Float", "Currency", "Int"].includes(control.df.fieldtype);
			values[fieldname] =
				numeric && control.$input
					? control.parse(control.$input.val())
					: control.get_value();
		});
		return values;
	}

	// What is typed in the line's first cell, whether or not it has been checked yet.
	first_value(row) {
		const control = row.controls[this.editable[0].fieldname];
		return (control.get_value() || control.$input.val() || "").trim?.() ?? "";
	}

	// The filled-in lines, in order: [{ fieldname: value, ... }].
	get_values() {
		return this.rows.filter((row) => this.first_value(row)).map((row) => this.row_values(row));
	}

	has_values() {
		return this.rows.some((row) => this.first_value(row));
	}

	// Fill in a cell. The cursor may be there already: Enter moves on before the item is
	// checked with the server, so its qty of 1 (or its rate) arrives in the cell being
	// typed into. It is then selected, so that typing replaces it, as focus() does for a
	// cell filled in earlier; left alone, "10" typed after the 1 became 1.00010.
	set_value(row, fieldname, value) {
		const control = row.controls[fieldname];
		return control.set_value(value).then(() => {
			const input = control.$input?.[0];
			if (input && input === document.activeElement) input.select();
		});
	}

	clear() {
		this.rows.forEach((row) => row.$tr.remove());
		this.rows = [];
		this.add_row();
	}

	contains(element) {
		return this.$wrapper[0].contains(element);
	}

	// Where the cursor is: the line and the column, or null outside the grid.
	locate(element) {
		for (const row of this.rows) {
			for (const [fieldname, control] of Object.entries(row.controls)) {
				if (control.$wrapper[0].contains(element)) return { row, fieldname };
			}
		}
		return null;
	}

	focus(row = null, fieldname = null) {
		// By default the first blank line, as Tally puts the cursor on the next new line.
		row =
			row || this.rows.find((r) => !this.first_value(r)) || this.rows[this.rows.length - 1];
		const control = row.controls[fieldname || this.editable[0].fieldname];
		control.set_focus();
		control.$input?.[0]?.select?.();
	}

	// Enter inside the grid. Returns true if the grid dealt with it.
	handle_enter(e) {
		const at = this.locate(e.target);
		if (!at) return false;

		const { row, fieldname } = at;
		const dropdown_open = e.target.getAttribute("aria-expanded") === "true";
		const first = this.editable[0].fieldname;

		// Enter on a blank line ends the list, once something has been entered — even
		// with the suggestions open, unless one was picked with the arrow keys.
		const picked = dropdown_open && this.browsing === e.target;
		if (fieldname === first && !this.first_value(row) && !picked && this.has_values()) {
			e.preventDefault();
			e.stopPropagation();
			row.controls[first].awesomplete?.close();
			this.on_leave();
			return true;
		}
		if (fieldname === first && !this.first_value(row) && !dropdown_open) return true;

		if (pick_suggestion(row.controls[fieldname], e) === "stay") return true;
		e.preventDefault();
		e.stopPropagation();
		this.move_after(row, fieldname);
		return true;
	}

	move_after(row, fieldname) {
		const editable = this.editable.map((col) => col.fieldname);
		const values = this.row_values(row);
		for (let i = editable.indexOf(fieldname) + 1; i < editable.length; i++) {
			const col = this.editable[i];
			if (!col.skip || !col.skip(values)) {
				this.focus(row, col.fieldname);
				return;
			}
		}
		// End of the line: on to the next one, made if this was the last.
		let next = this.rows[this.rows.indexOf(row) + 1];
		if (!next) next = this.add_row();
		this.focus(next, editable[0]);
	}
}
