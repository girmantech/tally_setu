import { QuickVoucherDialog } from "./quick_voucher_dialog";

// TEMPORARY bindings for easy testing on a Mac without touching F-key/Fn
// settings — Alt+<letter> instead of Tally-authentic F-keys. Swap the
// `shortcut` strings below back to F4/F5/F6/F7 once F-key handling is
// confirmed (that path also needs the key_map patch further down).
const PAYMENT_SHORTCUT = "alt+o";
const RECEIPT_SHORTCUT = "alt+i";
const DAY_BOOK_SHORTCUT = "alt+d";
const CONTRA_SHORTCUT = "alt+c";
const JOURNAL_SHORTCUT = "alt+j";
const SALES_SHORTCUT = "alt+s";
const PURCHASE_SHORTCUT = "alt+p";

// Only needed if/when switching back to F-keys: frappe.ui.keys.key_map only
// maps keyCodes up to F5 (112-116) out of the box, so F6-F9 need adding.
// get_key() reads this map live on every keypress, so it's safe to set here.
frappe.ui.keys.key_map[117] = "f6";
frappe.ui.keys.key_map[118] = "f7";
frappe.ui.keys.key_map[119] = "f8";
frappe.ui.keys.key_map[120] = "f9";

function can_create(doctype) {
	return () => frappe.session.user !== "Guest" && frappe.model.can_create(doctype);
}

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

frappe.ui.keys.add_shortcut({
	shortcut: PAYMENT_SHORTCUT,
	ignore_inputs: true,
	condition: can_create("Payment Entry"),
	description: __("Quick Payment (Tally-style)"),
	action: () => open_or_switch_voucher("pay"),
});

frappe.ui.keys.add_shortcut({
	shortcut: RECEIPT_SHORTCUT,
	ignore_inputs: true,
	condition: can_create("Payment Entry"),
	description: __("Quick Receipt (Tally-style)"),
	action: () => open_or_switch_voucher("receive"),
});

frappe.ui.keys.add_shortcut({
	shortcut: CONTRA_SHORTCUT,
	ignore_inputs: true,
	condition: can_create("Payment Entry"),
	description: __("Quick Contra (Tally-style) — cash/bank transfer"),
	action: () => open_or_switch_voucher("contra"),
});

frappe.ui.keys.add_shortcut({
	shortcut: JOURNAL_SHORTCUT,
	ignore_inputs: true,
	condition: can_create("Journal Entry"),
	description: __("Quick Journal (Tally-style)"),
	action: () => open_or_switch_voucher("journal"),
});

frappe.ui.keys.add_shortcut({
	shortcut: SALES_SHORTCUT,
	ignore_inputs: true,
	condition: can_create("Sales Invoice"),
	description: __("Quick Sales voucher (Tally-style)"),
	action: () => open_or_switch_voucher("sales"),
});

frappe.ui.keys.add_shortcut({
	shortcut: PURCHASE_SHORTCUT,
	ignore_inputs: true,
	condition: can_create("Purchase Invoice"),
	description: __("Quick Purchase voucher (Tally-style)"),
	action: () => open_or_switch_voucher("purchase"),
});

frappe.ui.keys.add_shortcut({
	shortcut: DAY_BOOK_SHORTCUT,
	ignore_inputs: true,
	condition: () => frappe.session.user !== "Guest",
	description: __("Day Book (Tally-style) — today's General Ledger"),
	action: () => {
		const today = frappe.datetime.get_today();
		frappe.set_route("query-report", "General Ledger", {
			company: frappe.defaults.get_default("company"),
			from_date: today,
			to_date: today,
		});
	},
});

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
