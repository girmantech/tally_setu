import frappe

from tally_setu.shortcuts import resolve_for_user


def boot_session(bootinfo):
	"""Hand the resolved shortcuts to the Desk as frappe.boot.tally_setu, so the
	browser needs no extra request to know which key opens which voucher. They are
	this user's: the site's settings with the user's own choices on top."""
	if frappe.session.user == "Guest":
		return

	bootinfo.tally_setu = {"shortcuts": resolve_for_user(frappe.session.user)}
