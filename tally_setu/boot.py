import frappe

from tally_setu.shortcuts import resolve_for_user


def boot_session(bootinfo):
	"""Hand the resolved shortcuts to the Desk as frappe.boot.tally_setu, so the
	browser needs no extra request to know which key opens which voucher. They are
	this user's: the site's settings with the user's own choices on top."""
	if frappe.session.user == "Guest":
		return

	bootinfo.tally_setu = {
		"shortcuts": resolve_for_user(frappe.session.user),
		"day_book": day_book_report(),
	}


def day_book_report():
	"""Which Day Book the Gateway and every Day Book link open. ERPNext 16.60 added a
	"Day Book" of its own: a standard Accounts report, with a detailed view and the
	narration, which Tally Setu's needn't compete with. Earlier ERPNext has none, and
	gets Tally Setu's "Tally Day Book"."""
	erpnext_has_one = frappe.db.get_value(
		"Report",
		{"name": "Day Book", "module": "Accounts", "is_standard": "Yes", "disabled": 0},
		"name",
	)
	return "Day Book" if erpnext_has_one else "Tally Day Book"
