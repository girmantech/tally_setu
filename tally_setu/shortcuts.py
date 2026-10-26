"""Single source of truth for Tally Setu's quick-voucher keyboard shortcuts.

Python and the browser can't share code, so the server decides the final key
for every action and ships it to the page via boot_session (see boot.py). The
JS never hardcodes a key — it binds whatever it receives.
"""

# Keys use the exact spelling frappe.ui.keys.get_key() produces at runtime:
# lowercase, modifiers ordered alt+shift+ctrl+<key>. Any other spelling
# (e.g. "ctrl+alt+x") would be saved fine but never match a keypress.
#
# `tally_key` is what Tally itself uses (Windows F-keys); `alt_key` is the
# Mac-friendly alternative, since Mac F-keys need Fn held down by default.
ACTIONS = (
	{"action": "contra", "doctype": "Payment Entry", "tally_key": "f4", "alt_key": "alt+c"},
	{"action": "pay", "doctype": "Payment Entry", "tally_key": "f5", "alt_key": "alt+o"},
	{"action": "receive", "doctype": "Payment Entry", "tally_key": "f6", "alt_key": "alt+i"},
	{"action": "journal", "doctype": "Journal Entry", "tally_key": "f7", "alt_key": "alt+j"},
	{"action": "sales", "doctype": "Sales Invoice", "tally_key": "f8", "alt_key": "alt+s"},
	{"action": "purchase", "doctype": "Purchase Invoice", "tally_key": "f9", "alt_key": "alt+p"},
)

DEFAULT_SCHEME = "tally_key"


def resolve_shortcuts():
	"""The shortcut every action should currently be bound to.

	Returns [{"action", "doctype", "key"}, ...] in ACTIONS order. `doctype` is
	the document the action creates, so the browser can skip binding keys the
	user has no permission to use.
	"""
	return [
		{"action": a["action"], "doctype": a["doctype"], "key": a[DEFAULT_SCHEME]} for a in ACTIONS
	]
