import { QuickVoucherDialog } from "./quick_voucher_dialog";
import { bind_shortcuts, find_conflict } from "./shortcut_registry";
import { setup_gateway } from "./gateway";
import { setup_gateway_menu } from "./gateway_menu";
import { setup_shortcut_forms } from "./shortcut_form";
import { watch_workspace } from "./workspace_live";

// frappe.ui.keys.key_map only maps keyCodes up to F5 (112-116) out of the box.
// Tally's voucher keys run to F9, and the settings page offers up to F12, so
// F6-F12 need adding. get_key() reads this map live on every keypress, so it's
// safe to set here.
Object.assign(frappe.ui.keys.key_map, {
	117: "f6",
	118: "f7",
	119: "f8",
	120: "f9",
	121: "f10",
	122: "f11",
	123: "f12",
});

// While a quick-voucher dialog is open, pressing a different voucher-type
// shortcut switches it in place instead of stacking a new one on top —
// mirrors Tally letting you change voucher type mid-entry.
let active_voucher_dialog = null;

function open_or_switch_voucher(kind) {
	if (
		active_voucher_dialog &&
		active_voucher_dialog.dialog &&
		active_voucher_dialog.dialog.display
	) {
		active_voucher_dialog.switch_kind(kind);
	} else {
		active_voucher_dialog = new QuickVoucherDialog(kind);
	}
}

// Which key opens each voucher is not decided here: the server resolves it
// (tally_setu/shortcuts.py) and shortcut_registry binds it. This only says
// what each action does.
const VOUCHER_SHORTCUTS = {
	contra: __("Quick Contra (Tally-style)"),
	pay: __("Quick Payment (Tally-style)"),
	receive: __("Quick Receipt (Tally-style)"),
	journal: __("Quick Journal (Tally-style)"),
	sales: __("Quick Sales voucher (Tally-style)"),
	purchase: __("Quick Purchase voucher (Tally-style)"),
};

const VOUCHER_HANDLERS = Object.fromEntries(
	Object.entries(VOUCHER_SHORTCUTS).map(([kind, description]) => [
		kind,
		{ description, run: () => open_or_switch_voucher(kind) },
	])
);

// Go back to the Tally Setu workspace from wherever you are, closing a voucher
// dialog that is open (it would otherwise stay over the page you leave).
VOUCHER_HANDLERS.gateway = {
	description: __("Go to the Gateway of Tally"),
	run: () => {
		const go = () => frappe.set_route("tally-setu");
		// A voucher with something typed in asks before it is thrown away.
		if (active_voucher_dialog?.dialog?.display) active_voucher_dialog.close(go);
		else go();
	},
};

bind_shortcuts(VOUCHER_HANDLERS);

// Keep what is written on the Tally Setu workspace (keys, company, date) current.
watch_workspace();

// Used by the Tally Setu Settings form: rebind() applies a saved change in this
// tab at once instead of after a reload, find_conflict() warns about a key the
// Desk already uses.
frappe.tally_setu = {
	rebind(shortcuts) {
		frappe.boot.tally_setu = { shortcuts };
		bind_shortcuts(VOUCHER_HANDLERS);
	},
	find_conflict,
};

// Single-key navigation on the Tally Setu workspace, with Tally's own letters.
// Vouchers (V) opens the same dialog as the F-keys.
setup_gateway(open_or_switch_voucher);

// The highlighted row on that menu: arrow keys to move, Enter to open.
setup_gateway_menu();

// The recorder, live hints and reset button on the two shortcut settings forms.
setup_shortcut_forms();
