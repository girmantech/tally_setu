import frappe

from tally_setu.shortcuts import ACTIONS


def ensure_settings_rows():
	"""Give Tally Setu Settings one row per voucher, so there is something to
	edit — rows can't be added from the form — and a value for "let users set
	their own shortcuts" (a setting added after the record may have been made, which
	a record already in the database doesn't pick up a default for). Runs after
	install and every migrate; does nothing once both are there."""
	settings = frappe.get_doc("Tally Setu Settings")
	if len(settings.shortcuts) == len(ACTIONS) and settings.allow_user_shortcuts is not None:
		return

	if settings.allow_user_shortcuts is None:
		settings.allow_user_shortcuts = 1

	settings.save(ignore_permissions=True)


def remove_sidebar():
	"""Take the app's Workspace Sidebar away on uninstall. Frappe 16 means to do
	this itself, but does it after the uninstall is saved and never saves it, so
	the sidebar was left behind. Here, before the uninstall, it is saved with the
	rest. Newer Frappe has no Workspace Sidebar at all, hence the check."""
	if not frappe.db.table_exists("Workspace Sidebar"):
		return
	for name in frappe.get_all("Workspace Sidebar", filters={"app": "tally_setu"}, pluck="name"):
		frappe.delete_doc("Workspace Sidebar", name, ignore_permissions=True, force=True)
