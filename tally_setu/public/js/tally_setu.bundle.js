import { QuickVoucherDialog } from "./quick_voucher_dialog";

// TEMPORARY bindings for easy testing on a Mac without touching F-key/Fn
// settings — Alt+O / Alt+I instead of the Tally-authentic F5/F6. Swap the
// two `shortcut` strings below back to "f5" / "f6" once F-key handling is
// confirmed (that path also needs the key_map patch further down).
const PAYMENT_SHORTCUT = "alt+o";
const RECEIPT_SHORTCUT = "alt+i";
const DAY_BOOK_SHORTCUT = "alt+d";

// Only needed if/when switching back to "f5"/"f6": frappe.ui.keys.key_map
// only maps keyCodes up to F5 (112-116) out of the box, so F6 needs adding.
// get_key() reads this map live on every keypress, so it's safe to set here.
frappe.ui.keys.key_map[117] = "f6";

function can_use_quick_entry() {
	return frappe.session.user !== "Guest" && frappe.model.can_create("Payment Entry");
}

frappe.ui.keys.add_shortcut({
	shortcut: PAYMENT_SHORTCUT,
	ignore_inputs: true,
	condition: can_use_quick_entry,
	description: __("Quick Payment (Tally-style)"),
	action: () => {
		new QuickVoucherDialog("Pay");
	},
});

frappe.ui.keys.add_shortcut({
	shortcut: RECEIPT_SHORTCUT,
	ignore_inputs: true,
	condition: can_use_quick_entry,
	description: __("Quick Receipt (Tally-style)"),
	action: () => {
		new QuickVoucherDialog("Receive");
	},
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
