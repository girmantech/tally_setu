import frappe

from tally_setu.shortcuts import ACTIONS

APP = "tally_setu"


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


def open_tile_in_same_tab(app_name=None):
	"""Make the app's tile on the Desk home open its workspace in the same tab.

	Frappe makes the tile with an external link, which the home screen always opens in a
	new tab. Pointed at the app's sidebar instead, it goes to the Gateway of Tally in
	place, like the Desk's own icons. Runs after the app is installed and after every
	migrate, so it also puts the tile right if Frappe makes it again. `app_name` is the
	app being installed, which the install hook passes; any other app's install is not
	our business.
	"""
	if app_name not in (None, APP):
		return

	tile = frappe.db.get_value(
		"Desktop Icon", {"icon_type": "App", "app": APP}, ["name", "link_type"], as_dict=True
	)
	if not tile or tile.link_type == "Workspace Sidebar":
		return

	# The sidebar is named after the app, and the Desk finds it by the tile's label.
	frappe.db.set_value(
		"Desktop Icon",
		tile.name,
		{"link_type": "Workspace Sidebar", "link_to": tile.name, "link": ""},
		update_modified=False,
	)
	# Every user's list of icons is cached.
	frappe.cache.delete_key("desktop_icons")
	frappe.cache.delete_key("bootinfo")
