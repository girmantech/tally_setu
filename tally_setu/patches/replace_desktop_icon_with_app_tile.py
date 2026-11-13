"""Give Tally Setu the tile Frappe 16's Desk home now lists apps by.

The home screen shows an app that declares `add_to_apps_screen`, and Frappe makes that
tile only when the app is installed. A site that had Tally Setu before has none, and the
standard icon this app used to ship, also named "Tally Setu", would stop the tile being
made: an icon's name is its label, and no two can share one. So: drop the old icon, make
the tile, keeping the old icon's place in the list.
"""

import frappe

APP = "tally_setu"


def execute():
	details = frappe.get_hooks("add_to_apps_screen", app_name=APP)
	if not details:
		return

	label = frappe.get_hooks("app_title", app_name=APP)[0]

	# Any earlier icon with this name (the standard link icon this app used to ship)
	# has to go first, or the tile can't take the name.
	old = frappe.db.get_value("Desktop Icon", label, ["icon_type", "app", "idx"], as_dict=True)
	position = None
	if old and old.icon_type != "App":
		position = old.idx
		# Straight from the tables, not frappe.delete_doc: that queues a background job,
		# and a patch must not need the queue to be running.
		frappe.db.delete("Has Role", {"parenttype": "Desktop Icon", "parent": label})
		frappe.db.delete("Desktop Icon", {"name": label})
		# Every user's list of icons is cached.
		frappe.cache.delete_key("desktop_icons")
		frappe.cache.delete_key("bootinfo")

	if frappe.db.exists("Desktop Icon", {"icon_type": "App", "app": APP}):
		return

	tile = details[0]
	if position is None:
		# After the other app tiles. Not frappe.db.get_value(..., "max(idx)"): newer Frappe
		# refuses an SQL function written as a string.
		last = frappe.get_all(
			"Desktop Icon", filters={"icon_type": "App"}, pluck="idx", order_by="idx desc", limit=1
		)
		position = (last[0] if last else 0) + 1

	frappe.get_doc(
		{
			"doctype": "Desktop Icon",
			"label": label,
			"icon_type": "App",
			# Not "External": the Desk home opens an external link in a new tab. The
			# sidebar named like the tile takes you to the workspace in place.
			"link_type": "Workspace Sidebar",
			"link_to": label,
			"app": APP,
			"logo_url": tile["logo"],
			"idx": position,
		}
	).insert(ignore_permissions=True)
