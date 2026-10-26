import frappe

from tally_setu.shortcuts import resolve_shortcuts


def boot_session(bootinfo):
	"""Hand the resolved shortcuts to the Desk as frappe.boot.tally_setu, so the
	browser needs no extra request to know which key opens which voucher."""
	if frappe.session.user == "Guest":
		return

	bootinfo.tally_setu = {"shortcuts": resolve_shortcuts()}
