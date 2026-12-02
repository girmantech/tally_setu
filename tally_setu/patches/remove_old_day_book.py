import frappe


def execute():
	"""Tally Setu's report was called "Day Book" until ERPNext 16.60 brought a "Day Book"
	of its own; it is now "Tally Day Book". Drop the old record, but only Tally Setu's:
	where the name already belongs to ERPNext's report (module Accounts), it stays.

	Removed straight from the database rather than with delete_doc, whose on_trash
	would, on a developer-mode site, also delete a report folder from disk."""
	if frappe.db.get_value("Report", "Day Book", "module") != "Tally Setu":
		return

	for child in ("Has Role", "Report Column", "Report Filter"):
		frappe.db.delete(child, {"parenttype": "Report", "parent": "Day Book"})
	frappe.db.delete("Custom Role", {"report": "Day Book"})
	frappe.db.delete("Report", {"name": "Day Book"})
