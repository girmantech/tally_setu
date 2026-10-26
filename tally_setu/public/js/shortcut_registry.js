// Binds the keyboard shortcuts the server resolved (frappe.boot.tally_setu,
// see tally_setu/boot.py) to their actions.
//
// Why not just frappe.ui.keys.add_shortcut(): it first calls
// frappe.ui.keys.off(key) with no page, which drops EVERY handler registered
// on that key — other apps' included. Remapping needs to remove only *our*
// old binding, so we register handlers ourselves and keep a reference to each.

const bound = []; // { key, handler, entry }

function get_config() {
	return (frappe.boot && frappe.boot.tally_setu) || { shortcuts: [] };
}

function format_key(key) {
	return key.split("+").map(frappe.utils.to_title_case).join("+");
}

// "F5" / "Alt+O" for the action's current key, or null if it has none —
// for titles and hints that must follow whatever the key is mapped to.
export function get_key_label(action) {
	const row = get_config().shortcuts.find((s) => s.action === action);
	return row ? format_key(row.key) : null;
}

export function unbind_all() {
	const standard = frappe.ui.keys.standard_shortcuts;
	bound.splice(0).forEach(({ key, handler, entry }) => {
		frappe.ui.keys.handlers[key] = (frappe.ui.keys.handlers[key] || []).filter(
			(h) => h !== handler
		);
		const i = standard.indexOf(entry);
		if (i !== -1) standard.splice(i, 1);
	});
}

// handlers: { [action]: { description, run } }. Actions the server sent with
// no handler here are skipped, as are actions the user may not create.
export function bind_shortcuts(handlers) {
	unbind_all();

	get_config().shortcuts.forEach(({ action, doctype, key }) => {
		const spec = handlers[action];
		if (!spec) return;

		const condition = () =>
			frappe.session.user !== "Guest" && frappe.model.can_create(doctype);

		// Same contract as add_shortcut(..., ignore_inputs: true): fires even
		// while a field is focused, which is what lets a voucher key switch
		// the dialog you are already typing in.
		const handler = (e) => {
			if (!condition()) return;
			spec.run(e);
			e.preventDefault();
		};

		frappe.ui.keys.on(key, handler);

		// Listed in Frappe's own Shift+/ shortcut help.
		const entry = { shortcut: key, action: spec.run, description: spec.description, condition };
		frappe.ui.keys.standard_shortcuts.push(entry);

		bound.push({ key, handler, entry });
	});
}
