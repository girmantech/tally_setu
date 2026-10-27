// The Tally Setu workspace is static HTML stored in the database, so anything
// in it that depends on the site or on today can't stay correct by itself. Those
// bits are marked up instead, and this fills them in while the workspace is open.
//
// The keys, from the shortcut settings:
//   <b class="ts-key ts-for-pay">F5</b>                  -> "F5"  (or "—" if switched off)
//   <span class="ts-hint ts-for-pay">— F5</span>         -> "— F5" (or nothing if switched off)
//
// The company details on the left, from the server and the clock:
//   <div class="ts-info ts-field-company">—</div>        -> company, period, date or currency
//
// `ts-for-<action>` / `ts-field-<name>` say which one. The HTML's own text is
// only what shows until this runs, and what stays if the data can't be had.

import { get_key_label } from "./shortcut_registry";

const FOR_PREFIX = "ts-for-";
const FIELD_PREFIX = "ts-field-";

function class_value(el, prefix) {
	const css = [...el.classList].find((c) => c.startsWith(prefix));
	return css && css.slice(prefix.length);
}

// Only touch the DOM when the text differs, or the observer below would see
// our own edit and run again forever.
function set_text(el, text) {
	if (el.textContent !== text) el.textContent = text;
}

export function show_current_keys(root = document) {
	if (!(frappe.boot && frappe.boot.tally_setu)) return;

	root.querySelectorAll(".ts-key, .ts-hint").forEach((el) => {
		const key = get_key_label(class_value(el, FOR_PREFIX));
		set_text(el, el.classList.contains("ts-hint") ? (key ? `— ${key}` : "") : key || "—");
	});
}

const show_date = (date) => moment(date).format("D MMM YYYY");

// What to show for each ts-field-<name>, or undefined to leave the text alone.
// `info` is the server's answer (see api.get_gateway_info), or null before it
// has arrived.
function field_text(name, info) {
	switch (name) {
		case "date":
			return show_date(frappe.datetime.get_today());
		case "company":
			return info && info.company;
		case "currency":
			return info && info.currency;
		case "period":
			return info && info.year_start && info.year_end
				? `${show_date(info.year_start)} to ${show_date(info.year_end)}`
				: undefined;
	}
}

export function show_company_info(info, root = document) {
	root.querySelectorAll(".ts-info").forEach((el) => {
		const text = field_text(class_value(el, FIELD_PREFIX), info);
		if (text) set_text(el, text);
	});
}

const on_tally_setu_workspace = () => {
	const route = frappe.get_route();
	return route[0] === "Workspaces" && route[1] === "Tally Setu";
};

// The workspace's blocks render a moment after the route changes (the editor
// builds them asynchronously), so keep watching the page while it's open.
export function watch_workspace() {
	let observer = null;
	let queued = false;
	let info = null;

	const refresh_soon = () => {
		if (queued) return;
		queued = true;
		requestAnimationFrame(() => {
			queued = false;
			show_current_keys();
			show_company_info(info);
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

		// Asked afresh on every visit, so a changed default company or a new
		// financial year shows without anyone clearing a cache. If it fails the
		// page keeps its dashes, and today's date still shows.
		info = null;
		frappe
			.xcall("tally_setu.api.get_gateway_info")
			.then((result) => {
				info = result;
				refresh_soon();
			})
			.catch(() => {});

		refresh_soon();
	});
}
