"""Single source of truth for Tally Setu's quick-voucher keyboard shortcuts.

Python and the browser can't share code, so the server decides the final key
for every action and ships it to the page via boot_session (see boot.py). The
JS never hardcodes a key — it binds whatever it receives.

The final key for an action comes from up to two sets of settings, the site's
(Tally Setu Settings, set by an admin) and the user's own (Tally Setu User
Shortcuts). In order:

1. Nothing at all if the admin or the user switched the action off. The admin's
   switch wins: a user can't turn back on what the site turned off.
2. The user's override key for that action.
3. The key of the user's own scheme, if they picked one. That replaces the
   site's overrides too: it is their whole base set, not a patch on the admin's.
4. The site's override key for that action.
5. The key of the site's scheme.

An admin can lock the user layer off (`allow_user_shortcuts`), and the user layer
is also dropped for a user whose choices would put two vouchers on one key, so a
change to the site's keys can never leave someone with a broken set.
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
	# Not a voucher: jumps to the Tally Setu workspace from anywhere in the Desk. Alt+G
	# is Tally's own "Go To", so it is the same key in both schemes, and with no
	# document to create it needs no permission to bind.
	{"action": "gateway", "label": "Gateway", "doctype": None, "tally_key": "alt+g", "alt_key": "alt+g"},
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


def get_user_settings(user):
	"""The user's own Tally Setu User Shortcuts doc, or None if they have none (yet)."""
	try:
		return frappe.get_cached_doc("Tally Setu User Shortcuts", user)
	except frappe.DoesNotExistError, ImportError:
		return None


def user_layer_allowed(settings):
	"""Whether users may set their own shortcuts. A site that has never saved the
	setting (it was added after the settings record was first made) allows it."""
	value = getattr(settings, "allow_user_shortcuts", None)
	return True if value is None else bool(cint(value))


def _rows(settings):
	return {row.action: row for row in (getattr(settings, "shortcuts", None) or [])}


def effective_keys(settings=None, user_settings=None):
	"""{action id: key, or None if switched off} for the site's settings and,
	optionally, one user's (None for either = nothing set at that level)."""
	if not user_layer_allowed(settings):
		user_settings = None

	site_scheme = SCHEMES.get(getattr(settings, "scheme", None), SCHEMES[DEFAULT_SCHEME])
	user_scheme = SCHEMES.get(getattr(user_settings, "scheme", None))  # blank = same as the site
	site_rows, user_rows = _rows(settings), _rows(user_settings)

	keys = {}
	for action in ACTIONS:
		site_row = site_rows.get(action["label"])
		user_row = user_rows.get(action["label"])

		if (site_row and not site_row.enabled) or (user_row and not user_row.enabled):
			keys[action["action"]] = None
			continue

		user_key = normalize_key(user_row.shortcut) if user_row else ""
		site_key = normalize_key(site_row.shortcut) if site_row else ""

		if user_key:
			keys[action["action"]] = user_key
		elif user_scheme:
			keys[action["action"]] = action[user_scheme]
		else:
			keys[action["action"]] = site_key or action[site_scheme]
	return keys


def key_errors(keys):
	"""Every reason this set of keys can't be used, as a list of messages."""
	errors = []
	seen = {}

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


def get_errors(settings, user_settings=None):
	"""Every reason these settings can't be saved, as a list of messages."""
	return key_errors(effective_keys(settings, user_settings))


def _form_values(scheme, rows):
	"""The settings form's current, unsaved values as an object effective_keys() can read."""
	return SimpleNamespace(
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


def _preview(settings, user_settings=None):
	keys = effective_keys(settings, user_settings)
	site_rows = _rows(settings)

	return {
		"errors": get_errors(settings, user_settings),
		"keys": [
			{
				"label": a["label"],
				"key": keys[a["action"]],
				"display": display_key(keys[a["action"]]) if keys[a["action"]] else None,
			}
			for a in ACTIONS
		],
		# Only meaningful when previewing a user's settings: the admin has locked the
		# user layer off, or has switched these vouchers off for everyone.
		"locked": user_settings is not None and not user_layer_allowed(settings),
		"admin_off": (
			[a["label"] for a in ACTIONS if a["label"] in site_rows and not site_rows[a["label"]].enabled]
			if user_settings is not None
			else []
		),
	}


def preview_settings(scheme, rows):
	"""What the site settings form would resolve to, from its current unsaved values.

	`rows` are the form's table rows as dicts ({"action", "shortcut", "enabled"}).
	Lets the form show the same errors a save would raise, as the admin types,
	without the JS repeating any of the key rules.
	"""
	return _preview(_form_values(scheme, rows))


def preview_user_settings(scheme, rows):
	"""The same for a user's own form, on top of the site's saved settings."""
	return _preview(get_settings(), _form_values(scheme, rows))


def resolve_shortcuts(settings=None, user_settings=None):
	"""The shortcut every enabled action should currently be bound to.

	Returns [{"action", "doctype", "key"}, ...] in ACTIONS order. `doctype` is
	the document the action creates, so the browser can skip binding keys the
	user has no permission to use. Reads the saved site settings unless given some.
	"""
	if settings is None:
		settings = get_settings()

	keys = effective_keys(settings, user_settings)

	# A clash only the user layer could have made (say the admin later gave another
	# voucher the key the user had picked): drop the user layer rather than bind
	# two vouchers to one key.
	if user_settings is not None and key_errors(keys):
		keys = effective_keys(settings)

	return [
		{"action": a["action"], "doctype": a["doctype"], "key": keys[a["action"]]}
		for a in ACTIONS
		if keys[a["action"]]
	]


def resolve_for_user(user):
	"""resolve_shortcuts() for one user, from what is saved."""
	return resolve_shortcuts(get_settings(), get_user_settings(user))


def user_for_record(requested, session_user, roles):
	"""Whose Tally Setu User Shortcuts record this is: the person making it, unless
	a System Manager is making one for somebody else."""
	return requested if requested and "System Manager" in roles else session_user


def ensure_one_row_per_action(doc):
	"""One row for each voucher, in ACTIONS order — rows can't be added or removed
	from the form, only edited."""
	first = {}
	for row in doc.shortcuts:
		if row.action in ACTION_BY_LABEL:
			first.setdefault(row.action, row)

	doc.set("shortcuts", [first[a["label"]] for a in ACTIONS if a["label"] in first])
	for action in ACTIONS:
		if action["label"] not in first:
			doc.append("shortcuts", {"action": action["label"], "enabled": 1})


def set_keys_in_use(doc, keys):
	"""Fill the read-only 'Key In Use' column with what the browser will bind."""
	for row in doc.shortcuts:
		action = ACTION_BY_LABEL.get(row.action)
		key = action and keys[action["action"]]
		row.effective_shortcut = display_key(key) if key else ""
