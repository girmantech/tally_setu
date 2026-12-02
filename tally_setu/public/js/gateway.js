// Gateway-of-Tally-style single-key navigation on the Tally Setu workspace.
//
// The letters are Tally's own, so a Tally user's fingers already know them
// (Create C, Alter A, Chart of Accounts H, Vouchers V, Day Book K, Balance
// Sheet B, Profit & Loss P). Tally has more entries than this app covers —
// Banking N, Stock Summary S, Ratio Analysis R, Display More Reports D,
// Dashboard O, Quit Q — and those letters are left unused rather than reused
// for something else, so a letter never means one thing here and another in Tally.
//
// Each row's bold letter in the workspace's center menu has to match this table
// (tests/test_shortcuts.py checks they do — Python and JS can't share code).
//
// Real Tally only honours these bare letters on the Gateway screen itself, and
// deliberately no `ignore_inputs` here (left at its default false) so typing
// in any field — including the navbar search — is never hijacked; the
// `on_gateway_page` condition scopes it further, to just this one workspace
// route, and not while a dialog is open.

import { get_key_label } from "./shortcut_registry";

// Tally's Create and Alter both start by asking which master; these are the
// ones this app covers. "Ledger" in Tally is an Account here.
const MASTERS = [
	{ doctype: "Customer", label: () => __("Customer"), list: ["customer"] },
	{ doctype: "Supplier", label: () => __("Supplier"), list: ["supplier"] },
	{ doctype: "Item", label: () => __("Item"), list: ["item"] },
	{ doctype: "Account", label: () => __("Account (Ledger)"), list: ["account", "view", "tree"] },
];

function choose_master(mode) {
	const creating = mode === "create";
	const masters = MASTERS.filter((m) =>
		creating ? frappe.model.can_create(m.doctype) : frappe.model.can_read(m.doctype)
	);
	if (!masters.length) {
		frappe.show_alert({
			message: __("You do not have access to any master."),
			indicator: "orange",
		});
		return;
	}

	const dialog = new frappe.ui.Dialog({
		title: creating ? __("Create") : __("Alter"),
		fields: [
			{
				fieldtype: "Select",
				fieldname: "master",
				label: __("Master"),
				options: masters.map((m) => ({ value: m.doctype, label: m.label() })),
				default: masters[0].doctype,
				reqd: 1,
			},
		],
		primary_action_label: creating ? __("Create") : __("Open"),
		primary_action({ master }) {
			dialog.hide();
			const chosen = masters.find((m) => m.doctype === master);
			if (creating) frappe.new_doc(chosen.doctype);
			else frappe.set_route(...chosen.list);
		},
	});

	// A plain dialog does not submit on Enter; Tally's menus do.
	dialog.get_field("master").$input.on("keydown", (e) => {
		if (e.key === "Enter") {
			e.preventDefault();
			dialog.get_primary_btn().trigger("click");
		}
	});

	dialog.show();
}

const go_to = (target) => (typeof target === "function" ? target() : frappe.set_route(...target));

export const on_gateway_route = () =>
	frappe.get_route()[0] === "Workspaces" && frappe.get_route()[1] === "Tally Setu";

// Frappe's search (Ctrl+G), which stands in for Tally's Go To. Its opener lives in the
// Desk's sidebar; that is hidden on the Gateway, but still answers a click.
const open_search = () => $("#navbar-modal-search").click();

const leave_gateway = () => frappe.set_route("/desk");

// The keys that act on the menu itself (letters here, arrows and Enter in
// gateway_menu.js) are live only on this page, with nothing else in front of it.
export const on_gateway_page = () =>
	frappe.session.user !== "Guest" && on_gateway_route() && !window.cur_dialog;

// open_voucher(kind) opens the quick-voucher dialog; Tally's Vouchers screen
// opens on Payment and F4-F9 then switch the type, which is what that does.
export function setup_gateway(open_voucher) {
	const GATEWAY = [
		{ letter: "c", id: "create", label: "Create", go: () => choose_master("create") },
		{ letter: "a", id: "alter", label: "Alter", go: () => choose_master("alter") },
		{
			letter: "h",
			id: "accounts",
			label: "Chart of Accounts",
			go: ["account", "view", "tree"],
		},
		{
			letter: "v",
			id: "vouchers",
			label: "Vouchers",
			go: () =>
				frappe.model.can_create("Payment Entry")
					? open_voucher("pay")
					: frappe.show_alert({
							message: __("You do not have permission to create vouchers."),
							indicator: "orange",
					  }),
		},
		{
			letter: "k",
			id: "day-book",
			label: "Day Book",
			// ERPNext's own where it has one (16.60 and later), else Tally Setu's.
			go: () =>
				frappe.set_route(
					"query-report",
					frappe.boot.tally_setu?.day_book || "Tally Day Book"
				),
		},
		{
			letter: "b",
			id: "balance-sheet",
			label: "Balance Sheet",
			go: ["query-report", "Balance Sheet"],
		},
		{
			letter: "p",
			id: "profit-and-loss",
			label: "Profit & Loss A/c",
			go: ["query-report", "Profit and Loss Statement"],
		},
		// Tally's F12 "Configure" — F12 itself is the browser's developer tools.
		// Opens the user's own shortcut settings (made the first time), not the
		// site's, which an admin reaches from there.
		{
			letter: "t",
			id: "configure",
			label: "Configure Shortcuts",
			go: () =>
				frappe
					.xcall("tally_setu.api.ensure_my_shortcuts")
					.then((name) => frappe.set_route("Form", "Tally Setu User Shortcuts", name)),
		},
	];

	GATEWAY.forEach(({ letter, label, go }) => {
		frappe.ui.keys.add_shortcut({
			shortcut: letter,
			condition: on_gateway_page,
			description: __("Gateway of Tally: {0}", [__(label)]),
			action: () => go_to(go),
		});
	});

	// A voucher button on the Button Bar does what its key does: nothing if the
	// voucher is switched off, and a message if this user may not create it.
	const open_from_button = (link) => {
		const kind = [...link.classList].find((c) => c.startsWith("ts-open-")).slice(8);
		if (!get_key_label(kind)) return;

		const doctype = frappe.boot.tally_setu.shortcuts.find((s) => s.action === kind).doctype;
		if (frappe.model.can_create(doctype)) open_voucher(kind);
		else
			frappe.show_alert({
				message: __("You do not have permission to create vouchers."),
				indicator: "orange",
			});
	};

	// Everything on the screen that does something rather than link somewhere is an
	// <a> with no href: selector -> what it does.
	const ACTIONS = {
		"a[class*='ts-open-']": open_from_button,
		"a.ts-gw-find": open_search,
		"a.ts-gw-goto": open_search,
		"a.ts-gw-exit": leave_gateway,
		"a.ts-gw-keys": () => frappe.ui.keys.show_keyboard_shortcut_dialog(),
		"a.ts-gw-open-start": () =>
			document.querySelector(".ts-gw-start")?.scrollIntoView({ behavior: "smooth" }),
	};

	document.addEventListener("click", (e) => {
		if (!e.target.closest || !on_gateway_page()) return;

		// Rows of the table above are <a class="ts-gateway ts-go-<id>">.
		const link = e.target.closest("a.ts-gateway");
		const row = link && GATEWAY.find((g) => link.classList.contains(`ts-go-${g.id}`));
		if (row) {
			e.preventDefault();
			go_to(row.go);
			return;
		}

		for (const [selector, run] of Object.entries(ACTIONS)) {
			const target = e.target.closest(selector);
			if (target) {
				e.preventDefault();
				run(target);
				return;
			}
		}
	});

	// Esc leaves the Gateway for the Desk, as the title strip's × does. With the Desk's
	// sidebar hidden here, this is the way out to the rest of it. Listened for on the way
	// down (capture), not through frappe.ui.keys: by the time that hears the key, Frappe's
	// search has already closed itself, and this would leave the page as well.
	document.addEventListener(
		"keydown",
		(e) => {
			if (e.key !== "Escape" || !on_gateway_page()) return;
			if (document.querySelector(".modal.show")) return;
			if (document.activeElement?.matches("input, select, textarea")) return;
			e.preventDefault();
			leave_gateway();
		},
		true
	);

	// Frappe's own Workspace view registers EVERY letter a-z as a page-scoped
	// "start typing to open the search bar" shortcut, page-matched the same way
	// ours is (views/workspace/workspace.js: register_awesomebar_shortcut()) —
	// both handlers fire on the same keypress, so without this, pressing any of
	// our reserved letters both navigates *and* pops open search. Strip only
	// those letters' worth of that built-in binding, every time we land on this
	// workspace — leaves every other letter's "type to search" behavior working
	// as normal, everywhere else it's still Frappe's default. Deferred one tick
	// so this runs after the Workspace view's own (synchronous) registration.
	frappe.router.on("change", () => {
		const route = frappe.get_route();
		if (route[0] !== "Workspaces" || route[1] !== "Tally Setu") return;
		setTimeout(() => {
			const page = frappe.container.page && frappe.container.page.page;
			if (!page) return;
			GATEWAY.forEach(({ letter }) => frappe.ui.keys.off(letter, page));
		}, 0);
	});
}
