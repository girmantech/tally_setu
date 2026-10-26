import frappe

from tally_setu.shortcuts import ACTIONS


def ensure_settings_rows():
	"""Give Tally Setu Settings one row per voucher, so there is something to
	edit — rows can't be added from the form. Runs after install and every migrate;
	does nothing once the rows are there."""
	settings = frappe.get_doc("Tally Setu Settings")
	if len(settings.shortcuts) == len(ACTIONS):
		return

	settings.save(ignore_permissions=True)
