// The two shortcut forms share everything but what they are about:
//
//   Tally Setu Settings        the site's choices, set by an admin
//   Tally Setu User Shortcuts  one person's own choices on top of them
//
// Both have the same table, so both get the same key recorder, live hints, reset
// button and instant rebind. This lives here, loaded with the Desk, rather than in
// either doctype's own script, because the table's row events are registered per
// doctype (not per form) and so must exist whichever of the two is opened first.

const ROW_DOCTYPE = "Tally Setu Shortcut";
const SITE = "Tally Setu Settings";
const MINE = "Tally Setu User Shortcuts";

// keyCodes that are not a key to record: a lone modifier (you are still
// building the combo), and the keys you use to move around the grid.
const MODIFIER_KEYS = new Set([16, 17, 18, 91, 93, 224]); // Shift, Ctrl, Alt, Meta
const NAVIGATION_KEYS = new Set([9, 13, 27, 37, 38, 39, 40]); // Tab, Enter, Esc, arrows
const CLEAR_KEYS = new Set([8, 46]); // Backspace, Delete

const CHECK_METHOD = {
	[SITE]: "tally_setu.api.check_shortcuts",
	[MINE]: "tally_setu.api.check_my_shortcuts",
};

function open_my_shortcuts() {
	return frappe
		.xcall("tally_setu.api.ensure_my_shortcuts")
		.then((name) => frappe.set_route("Form", MINE, name));
}

function add_reset_button(frm) {
	const mine = frm.doctype === MINE;

	frm.add_custom_button(mine ? __("Use Site Defaults") : __("Reset to Defaults"), () => {
		const question = mine
			? __("Drop your own choices and use the site's shortcuts?")
			: __("Reset every shortcut to Tally's own keys?");

		frappe.confirm(question, () => {
			// The site form resets to Tally's scheme; a person's scheme resets to
			// blank, meaning "whatever the site uses".
			frm.set_value("scheme", frm.fields_dict.scheme.df.default || "");
			(frm.doc.shortcuts || []).forEach((row) =>
				frappe.model.set_value(row.doctype, row.name, { shortcut: "", enabled: 1 })
			);
			frm.save();
		});
	});
}

// Each form links to the other: a person to the site's defaults (if they may see
// them), an admin to their own shortcuts.
function add_cross_link(frm) {
	if (frm.doctype === MINE) {
		if (frappe.model.can_read(SITE)) {
			frm.add_custom_button(__("Site Defaults"), () => frappe.set_route("Form", SITE));
		}
	} else {
		frm.add_custom_button(__("My Shortcuts"), open_my_shortcuts);
	}
}

function setup_form(doctype) {
	frappe.ui.form.on(doctype, {
		refresh(frm) {
			// One row per voucher is kept in sync by the server; only edit them here.
			frm.set_df_property("shortcuts", "cannot_add_rows", true);
			frm.set_df_property("shortcuts", "cannot_delete_rows", true);

			bind_key_recorder(frm);
			show_hints(frm);
			add_reset_button(frm);
			add_cross_link(frm);
		},

		scheme(frm) {
			show_hints(frm);
		},

		after_save() {
			// Apply the new keys to this browser straight away. Everyone else's
			// Desk picks them up the next time they load a page.
			frappe.xcall("tally_setu.api.get_shortcuts").then((shortcuts) => {
				if (frappe.tally_setu) frappe.tally_setu.rebind(shortcuts);
			});
		},
	});
}

export function setup_shortcut_forms() {
	setup_form(SITE);
	setup_form(MINE);

	frappe.ui.form.on(ROW_DOCTYPE, {
		shortcut(frm) {
			show_hints(frm);
		},

		enabled(frm) {
			show_hints(frm);
		},
	});
}

// Click an Override Key box and press the key you want, instead of typing its
// name. The key is stored in get_key()'s own spelling, so what is saved is
// exactly what will match at runtime.
function bind_key_recorder(frm) {
	const wrapper = frm.fields_dict.shortcuts.grid.wrapper[0];
	if (wrapper.dataset.keyRecorder) return;
	wrapper.dataset.keyRecorder = "1";

	// Capture phase: runs before the grid's own handlers and before Frappe's
	// window-level shortcut dispatcher, so a recorded F5 neither reloads the
	// page nor opens the Payment dialog.
	wrapper.addEventListener("keydown", (e) => record_key(frm, e), true);
}

function record_key(frm, e) {
	const input = e.target;
	// Identify the box by its control's wrapper, not by data-fieldname on the
	// <input> itself: Frappe skips setting that attribute on Data inputs in a
	// Single doctype's form (controls/data.js, set_input_attributes).
	if (
		!input.closest ||
		input.tagName !== "INPUT" ||
		!input.closest('.frappe-control[data-fieldname="shortcut"]')
	) {
		return;
	}
	if (MODIFIER_KEYS.has(e.keyCode) || NAVIGATION_KEYS.has(e.keyCode)) return;

	e.preventDefault();
	e.stopPropagation();

	const grid = frm.fields_dict.shortcuts.grid;
	const name =
		$(input).closest(".grid-row").attr("data-name") ||
		(grid.open_grid_row && grid.open_grid_row.row.doc.name);
	if (!name) return;

	const key = CLEAR_KEYS.has(e.keyCode) ? "" : frappe.ui.keys.get_key(e);
	input.value = key;
	frappe.model.set_value(ROW_DOCTYPE, name, "shortcut", key);
}

// Under the table: what a save would refuse (asked of the server, so the key
// rules live in one place), what the site has taken out of the person's hands,
// and which keys the Desk already uses for something else (only the browser
// knows that).
let hints_request = 0;

const show_hints = frappe.utils.debounce(async (frm) => {
	const request = ++hints_request;
	const rows = (frm.doc.shortcuts || []).map(({ action, shortcut, enabled }) => ({
		action,
		shortcut,
		enabled,
	}));

	const preview = await frappe.xcall(CHECK_METHOD[frm.doctype], {
		scheme: frm.doc.scheme,
		shortcuts: rows,
	});
	if (request !== hints_request) return; // a newer edit has already asked again

	const clashes = preview.keys
		.filter(({ key }) => key)
		.map(({ label, key, display }) => ({
			label,
			display,
			with: frappe.tally_setu && frappe.tally_setu.find_conflict(key),
		}))
		.filter((c) => c.with)
		.map((c) => __("{0} ({1}) is also used by: {2}", [c.display, __(c.label), c.with]));

	const notices = [];
	if (preview.locked) {
		notices.push(
			__(
				"Your administrator has switched off personal shortcuts, so nothing set here applies."
			)
		);
	}
	(preview.admin_off || []).forEach((label) =>
		notices.push(
			__(
				"{0} is switched off for everyone by your administrator, so it stays off for you.",
				[__(label)]
			)
		)
	);

	const item = (css, text) => `<li class="${css}">${frappe.utils.escape_html(text)}</li>`;
	const items = [
		...preview.errors.map((text) => item("text-danger", text)),
		...notices.map((text) => item("text-warning", text)),
		...clashes.map((text) => item("text-warning", text)),
	];

	frm.get_field("key_hints").html(
		items.length
			? `<ul class="small" style="padding-left: 18px;">${items.join("")}</ul>`
			: `<div class="small text-success">${__("No conflicts.")}</div>`
	);
}, 250);
