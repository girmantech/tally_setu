import { QuickVoucherDialog } from "./quick_voucher_dialog";
import { bind_shortcuts } from "./shortcut_registry";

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
	if (active_voucher_dialog && active_voucher_dialog.dialog && active_voucher_dialog.dialog.display) {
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

bind_shortcuts(
	Object.fromEntries(
		Object.entries(VOUCHER_SHORTCUTS).map(([kind, description]) => [
			kind,
			{ description, run: () => open_or_switch_voucher(kind) },
		])
	)
);

// Gateway-of-Tally-style single-key navigation, matching the bold letter shown
// against each row in the workspace's center menu (setup_workspace.py's
// GATEWAY_SHORTCUTS — keep both tables in sync by hand, they can't literally
// share code across Python/JS). Real Tally only honours these bare letters
// while you're looking at the Gateway screen itself, not the whole app, and
// deliberately no `ignore_inputs` here (left at its default false) so typing
// in any field — including the navbar search — is never hijacked; the
// `condition` below scopes it further, to just this one workspace route.
const on_gateway_page = () =>
	frappe.session.user !== "Guest" &&
	frappe.get_route()[0] === "Workspaces" &&
	frappe.get_route()[1] === "Tally Setu";

const GATEWAY_SHORTCUTS = [
	["c", "Customer", ["customer"]],
	["u", "Supplier", ["supplier"]],
	["i", "Item", ["item"]],
	["h", "Chart of Accounts", ["account", "view", "tree"]],
	["q", "Quotation", ["quotation"]],
	["o", "Sales Order", ["sales-order"]],
	["s", "Sales Invoice", ["sales-invoice"]],
	["r", "Purchase Order", ["purchase-order"]],
	["p", "Purchase Invoice", ["purchase-invoice"]],
	["d", "Day Book (General Ledger)", ["query-report", "General Ledger"]],
	["b", "Balance Sheet", ["query-report", "Balance Sheet"]],
	["l", "Profit and Loss Statement", ["query-report", "Profit and Loss Statement"]],
];

GATEWAY_SHORTCUTS.forEach(([letter, label, route]) => {
	frappe.ui.keys.add_shortcut({
		shortcut: letter,
		condition: on_gateway_page,
		description: __("Gateway of Tally: {0}", [label]),
		action: () => frappe.set_route(...route),
	});
});

// Frappe's own Workspace view registers EVERY letter a-z as a page-scoped
// "start typing to open the search bar" shortcut, page-matched the same way
// ours is (views/workspace/workspace.js: register_awesomebar_shortcut()) —
// both handlers fire on the same keypress, so without this, pressing any of
// our 12 reserved letters both navigates *and* pops open search. Strip only
// our 12 letters' worth of that built-in binding, every time we land on this
// workspace — leaves the other 14 letters' "type to search" behavior working
// as normal, everywhere else it's still Frappe's default. Deferred one tick
// so this runs after the Workspace view's own (synchronous) registration.
frappe.router.on("change", () => {
	const route = frappe.get_route();
	if (route[0] !== "Workspaces" || route[1] !== "Tally Setu") return;
	setTimeout(() => {
		const page = frappe.container.page && frappe.container.page.page;
		if (!page) return;
		GATEWAY_SHORTCUTS.forEach(([letter]) => frappe.ui.keys.off(letter, page));
	}, 0);
});
