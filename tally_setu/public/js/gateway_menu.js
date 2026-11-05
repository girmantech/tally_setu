// The Gateway menu's highlighted row, moved with the arrow keys and opened with
// Enter, like Tally's Gateway of Tally. (The bare letters live in gateway.js.)
//
// The highlight is a class on the row (see css/gateway.css), not browser focus,
// so it is there from the start and never steals focus from anything else on the
// page. It follows the mouse and Tab as well, so there is only ever one.

import { on_gateway_page, on_gateway_route } from "./gateway";

const ITEM = ".ts-gw-item";
const SELECTED = "ts-gw-selected";
// The menu's first row, as in Tally's Gateway.
const DEFAULT_ROW = ".ts-go-create";

// Which row is highlighted, by position. Kept when the page is rebuilt, so
// coming back to the Gateway finds the row you left; null until first shown.
let selected = null;

const items = () => [...document.querySelectorAll(ITEM)];

function show_selection() {
	const rows = items();
	if (!rows.length) return;

	if (selected === null) {
		const index = rows.findIndex((row) => row.matches(DEFAULT_ROW));
		selected = index === -1 ? 0 : index;
	}
	if (selected >= rows.length) selected = 0;
	rows.forEach((row, i) => row.classList.toggle(SELECTED, i === selected));
}

function select(index, { scroll = false } = {}) {
	selected = index;
	show_selection();
	if (scroll) items()[selected].scrollIntoView({ block: "nearest" });
}

const typing = () => {
	const el = document.activeElement;
	return !!el && el.matches("input, select, textarea, [contenteditable=true]");
};

const usable = () => on_gateway_page() && !typing() && items().length > 0;

function move(step) {
	return (e) => {
		if (!usable()) return;
		const count = items().length;
		select(((selected ?? 0) + step + count) % count, { scroll: true });
		e.preventDefault();
	};
}

function open(e) {
	if (!usable()) return;

	// A row that has the browser's focus (reached with Tab) is the one meant;
	// otherwise the highlighted one.
	const rows = items();
	const focused = document.activeElement;
	// Any other link reached with Tab (the top bar's, say) opens itself as usual.
	if (focused && focused.matches("a[href]") && !rows.includes(focused)) return;

	const row = rows.find((r) => r === focused) || rows[selected ?? 0];
	if (!row) return;

	e.preventDefault(); // so a focused link is not also activated by the browser
	row.click();
}

export function setup_gateway_menu() {
	// The workspace's blocks render a moment after the route changes, and again
	// whenever the page is rebuilt, so look for the menu while the page is open.
	let observer = null;
	let queued = false;
	let shown = null;

	const refresh_soon = () => {
		if (queued) return;
		queued = true;
		requestAnimationFrame(() => {
			queued = false;
			const menu = document.querySelector(".ts-gw");
			if (menu === shown) return; // already dealt with this copy of the menu
			shown = menu;
			if (menu) show_selection();
		});
	};

	frappe.router.on("change", () => {
		if (!on_gateway_route()) {
			if (observer) observer.disconnect();
			observer = null;
			shown = null;
			return;
		}
		if (observer) return;

		observer = new MutationObserver(refresh_soon);
		observer.observe(document.body, { childList: true, subtree: true });
		refresh_soon();
	});

	frappe.ui.keys.on("down", move(1));
	frappe.ui.keys.on("up", move(-1));
	frappe.ui.keys.on("enter", open);

	// The mouse and Tab move the highlight too, so it never disagrees with them.
	const follow = (e) => {
		const row = e.target.closest && e.target.closest(ITEM);
		if (!row || !on_gateway_route()) return;
		const index = items().indexOf(row);
		if (index !== -1 && index !== selected) select(index);
	};
	document.addEventListener("mouseover", follow);
	document.addEventListener("focusin", follow);
}
