"""Single source of truth for Tally Setu's quick-voucher keyboard shortcuts.

Python and the browser can't share code, so the server decides the final key
for every action and ships it to the page via boot_session (see boot.py). The
JS never hardcodes a key — it binds whatever it receives.

The final key for an action is, in order: the admin's override from Tally Setu
Settings, else the key of the chosen scheme, and nothing at all if the admin
disabled the action.
"""

import re
from types import SimpleNamespace

import frappe
from frappe import _
from frappe.utils import cint

# Keys use the exact spelling frappe.ui.keys.get_key() produces at runtime:
# lowercase, modifiers ordered alt+shift+ctrl+<key>. Any other spelling
# (e.g. "ctrl+alt+x") would be saved fine but never match a keypress.
#
# `label` is the name shown in the settings table (and stored in its `action`
# Select, so it must match that field's options). `tally_key` is what Tally
# itself uses (Windows F-keys); `alt_key` is the Mac-friendly alternative,
# since Mac F-keys need Fn held down by default.
ACTIONS = (
	{
		"action": "contra",
		"label": "Contra",
		"doctype": "Payment Entry",
		"tally_key": "f4",
		"alt_key": "alt+c",
	},
	{"action": "pay", "label": "Payment", "doctype": "Payment Entry", "tally_key": "f5", "alt_key": "alt+o"},
	{
		"action": "receive",
		"label": "Receipt",
		"doctype": "Payment Entry",
		"tally_key": "f6",
		"alt_key": "alt+i",
	},
	{
		"action": "journal",
		"label": "Journal",
		"doctype": "Journal Entry",
		"tally_key": "f7",
		"alt_key": "alt+j",
	},
	{"action": "sales", "label": "Sales", "doctype": "Sales Invoice", "tally_key": "f8", "alt_key": "alt+s"},
	{
		"action": "purchase",
		"label": "Purchase",
		"doctype": "Purchase Invoice",
		"tally_key": "f9",
		"alt_key": "alt+p",
	},
)

# Scheme label (the `scheme` Select's options) -> the ACTIONS column it reads.
SCHEMES = {"Tally (F-keys)": "tally_key", "Alt + Letter": "alt_key"}
DEFAULT_SCHEME = "Tally (F-keys)"

ACTION_BY_LABEL = {a["label"]: a for a in ACTIONS}

# Only these shapes may be bound. Plain letters/digits and ctrl+letter are out:
# the first would hijack typing, the second is what browsers and Frappe itself
# use for save/find/close-tab/etc. So a letter or digit needs Alt; F-keys may
# carry any modifiers.
KEY_FORMAT = re.compile(
	r"^(?P<alt>alt\+)?(?P<shift>shift\+)?(?P<ctrl>ctrl\+)?(?:(?P<char>[a-z0-9])|(?P<fkey>f(?:[1-9]|1[0-2])))$"
)

# Keys the browser or OS keeps for itself, or that Tally uses for something
# else, with the reason shown to the admin.
RESERVED_KEYS = {
	"f1": "the browser's Help",
	"f3": "find in page (and Tally's Company switcher)",
	"f11": "the browser's fullscreen",
	"f12": "the browser's developer tools",
	"alt+f4": "closing the window",
	"ctrl+f4": "closing the tab",
}


def normalize_key(raw):
	"""Tidy a typed key into get_key()'s spelling: "Ctrl + ALT + X" -> "alt+ctrl+x".

	Anything it can't make sense of is returned lowercased but otherwise as
	typed, so key_error() can reject it with the admin's own input in the message.
	"""
	parts = [p.strip().lower() for p in (raw or "").split("+")]
	aliases = {"control": "ctrl", "option": "alt"}
	parts = [aliases.get(p, p) for p in parts]

	*modifiers, key = parts
	if not key or not all(m in ("alt", "shift", "ctrl") for m in modifiers):
		return "+".join(parts)

	ordered = [m for m in ("alt", "shift", "ctrl") if m in modifiers]
	return "+".join([*ordered, key])


def display_key(key):
	"""How a key reads to a person: "alt+o" -> "Alt+O", "f5" -> "F5"."""
	return "+".join(part.capitalize() for part in key.split("+"))


def key_error(key):
	"""Why `key` can't be used, or None if it's fine. Expects a normalised key."""
	match = KEY_FORMAT.match(key)
	if not match:
		return _(
			"{0} is not a valid key. Use F1-F12, or Alt plus a letter or digit, e.g. F5 or Alt+O"
		).format(key)

	if match["char"] and not match["alt"]:
		return _(
			"{0} needs Alt, otherwise it would clash with typing and the browser's own shortcuts"
		).format(key)

	if key in RESERVED_KEYS:
		return _("{0} is reserved for {1}").format(key, RESERVED_KEYS[key])

	return None


def get_settings():
	"""The Tally Setu Settings doc, or None before the site has migrated to it."""
	try:
		return frappe.get_cached_doc("Tally Setu Settings")
	except frappe.DoesNotExistError, ImportError:
		return None


def effective_keys(settings=None):
	"""{action id: key, or None if disabled} for the given settings (None = all defaults)."""
	scheme = SCHEMES.get(getattr(settings, "scheme", None), SCHEMES[DEFAULT_SCHEME])
	rows = {row.action: row for row in (getattr(settings, "shortcuts", None) or [])}

	keys = {}
	for action in ACTIONS:
		row = rows.get(action["label"])
		if row and not row.enabled:
			keys[action["action"]] = None
		else:
			keys[action["action"]] = (row and normalize_key(row.shortcut)) or action[scheme]
	return keys


def get_errors(settings):
	"""Every reason these settings can't be saved, as a list of messages."""
	errors = []
	seen = {}
	keys = effective_keys(settings)

	for action in ACTIONS:
		key = keys[action["action"]]
		if key is None:
			continue

		error = key_error(key)
		if error:
			errors.append(f"{_(action['label'])}: {error}")
		elif key in seen:
			errors.append(_("{0} is used by both {1} and {2}").format(key, _(seen[key]), _(action["label"])))
		else:
			seen[key] = action["label"]

	return errors


def preview_settings(scheme, rows):
	"""What the settings form would resolve to, from its current unsaved values.

	`rows` are the form's table rows as dicts ({"action", "shortcut", "enabled"}).
	Lets the form show the same errors a save would raise, as the admin types,
	without the JS repeating any of the key rules.
	"""
	settings = SimpleNamespace(
		scheme=scheme,
		shortcuts=[
			SimpleNamespace(
				action=row.get("action"),
				shortcut=row.get("shortcut"),
				enabled=cint(row.get("enabled")),
			)
			for row in rows
		],
	)

	keys = effective_keys(settings)
	return {
		"errors": get_errors(settings),
		"keys": [
			{
				"label": a["label"],
				"key": keys[a["action"]],
				"display": display_key(keys[a["action"]]) if keys[a["action"]] else None,
			}
			for a in ACTIONS
		],
	}


def resolve_shortcuts(settings=None):
	"""The shortcut every enabled action should currently be bound to.

	Returns [{"action", "doctype", "key"}, ...] in ACTIONS order. `doctype` is
	the document the action creates, so the browser can skip binding keys the
	user has no permission to use. Reads the saved settings unless given some.
	"""
	if settings is None:
		settings = get_settings()

	keys = effective_keys(settings)
	return [
		{"action": a["action"], "doctype": a["doctype"], "key": keys[a["action"]]}
		for a in ACTIONS
		if keys[a["action"]]
	]
