// The Tally Setu workspace is static HTML stored in the database, so the keys
// written into it can't follow Tally Setu Settings by themselves. Its key text
// is marked up instead, and this fills it in with whatever each voucher is
// currently bound to:
//
//   <b class="ts-key ts-for-pay">F5</b>                  -> "F5"  (or "—" if switched off)
//   <span class="ts-hint ts-for-pay">— F5</span>         -> "— F5" (or nothing if switched off)
//
// `ts-for-<action>` names the voucher; the HTML's own text is just what shows
// until this runs, and what you get if the boot data is somehow missing.

import { get_key_label } from "./shortcut_registry";

const FOR_PREFIX = "ts-for-";

function action_of(el) {
	const css = [...el.classList].find((c) => c.startsWith(FOR_PREFIX));
	return css && css.slice(FOR_PREFIX.length);
}

export function show_current_keys(root = document) {
	if (!(frappe.boot && frappe.boot.tally_setu)) return;

	root.querySelectorAll(".ts-key, .ts-hint").forEach((el) => {
		const key = get_key_label(action_of(el));
		const text = el.classList.contains("ts-hint") ? (key ? `— ${key}` : "") : key || "—";

		// Only touch the DOM when the text differs, or the observer below would
		// see our own edit and run again forever.
		if (el.textContent !== text) el.textContent = text;
	});
}

const on_tally_setu_workspace = () => {
	const route = frappe.get_route();
	return route[0] === "Workspaces" && route[1] === "Tally Setu";
};

// The workspace's blocks render a moment after the route changes (the editor
// builds them asynchronously), so keep watching the page while it's open.
export function watch_workspace_keys() {
	let observer = null;
	let queued = false;

	const refresh_soon = () => {
		if (queued) return;
		queued = true;
		requestAnimationFrame(() => {
			queued = false;
			show_current_keys();
		});
	};

	frappe.router.on("change", () => {
		if (!on_tally_setu_workspace()) {
			if (observer) observer.disconnect();
			observer = null;
			return;
		}
		if (observer) return;

		observer = new MutationObserver(refresh_soon);
		observer.observe(document.body, { childList: true, subtree: true });
		refresh_soon();
	});
}
