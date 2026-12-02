"""Tally Day Book: every posted voucher in a date range, one line each, laid out like
Tally's Day Book. On ERPNext 16.60 and later, ERPNext's own Day Book is opened instead
(see boot.py); this report is for earlier versions, which have none.

    Date | Particulars | Vch Type | Vch No. | Debit | Credit

ERPNext keeps a voucher as several GL Entry lines (one per account). Tally shows it as
a single line naming the party (or, with no party, the ledger debited), with the
amount on the side that ledger is on. This does the same from the GL Entry table, so
only vouchers that have actually posted (submitted, not cancelled) appear.
"""

import frappe
from frappe import _
from frappe.utils import flt

VOUCHER_TYPES = ("Sales Invoice", "Purchase Invoice", "Payment Entry", "Journal Entry")


def execute(filters=None):
	filters = frappe._dict(filters or {})
	validate_filters(filters)

	entries = get_entries(filters)
	return get_columns(), build_rows(entries, get_party_names(entries))


def validate_filters(filters):
	if not filters.company:
		frappe.throw(_("Please select a Company"))
	if not (filters.from_date and filters.to_date):
		frappe.throw(_("Please select From Date and To Date"))
	if filters.from_date > filters.to_date:
		frappe.throw(_("From Date cannot be after To Date"))


def get_columns():
	return [
		{"label": _("Date"), "fieldname": "posting_date", "fieldtype": "Date", "width": 110},
		{"label": _("Particulars"), "fieldname": "particulars", "fieldtype": "Data", "width": 320},
		{"label": _("Vch Type"), "fieldname": "voucher_type", "fieldtype": "Data", "width": 140},
		{
			"label": _("Vch No."),
			"fieldname": "voucher_no",
			"fieldtype": "Dynamic Link",
			"options": "voucher_type",
			"width": 190,
		},
		{
			"label": _("Debit"),
			"fieldname": "debit",
			"fieldtype": "Currency",
			"options": "Company:company:default_currency",
			"width": 130,
		},
		{
			"label": _("Credit"),
			"fieldname": "credit",
			"fieldtype": "Currency",
			"options": "Company:company:default_currency",
			"width": 130,
		},
	]


def get_entries(filters):
	conditions = {
		"company": filters.company,
		"is_cancelled": 0,
		"posting_date": ["between", [filters.from_date, filters.to_date]],
	}
	if filters.get("voucher_type"):
		conditions["voucher_type"] = filters.voucher_type

	return frappe.get_list(
		"GL Entry",
		fields=[
			"posting_date",
			"voucher_type",
			"voucher_no",
			"account",
			"party_type",
			"party",
			"debit",
			"credit",
		],
		filters=conditions,
		order_by="posting_date asc, creation asc",
		limit_page_length=0,
	)


def get_party_names(entries):
	"""{(party type, party id): the name people know them by}, e.g. the Supplier Name."""
	ids_by_type = {}
	for entry in entries:
		if entry.party_type and entry.party:
			ids_by_type.setdefault(entry.party_type, set()).add(entry.party)

	names = {}
	for party_type, ids in ids_by_type.items():
		title_field = frappe.get_meta(party_type).title_field
		if not title_field or title_field == "name":
			continue
		for row in frappe.get_all(
			party_type, filters={"name": ["in", list(ids)]}, fields=["name", title_field]
		):
			names[(party_type, row.name)] = row.get(title_field)
	return names


def build_rows(entries, party_names=None):
	"""One row per voucher, in the order its first line was posted."""
	party_names = party_names or {}

	vouchers = {}
	for entry in entries:
		vouchers.setdefault((entry.voucher_type, entry.voucher_no), []).append(entry)

	return [voucher_row(key, lines, party_names) for key, lines in vouchers.items()]


def voucher_row(key, lines, party_names):
	voucher_type, voucher_no = key
	shown = particulars_lines(lines)

	names = []
	for line in shown:
		name = party_names.get((line.party_type, line.party)) or line.party or line.account
		if name not in names:
			names.append(name)
	particulars = names[0] if len(names) == 1 else f"{names[0]} ({_('as per details')})"

	net = sum(flt(line.debit) - flt(line.credit) for line in shown)
	return {
		"posting_date": lines[0].posting_date,
		"particulars": particulars,
		"voucher_type": voucher_type,
		"voucher_no": voucher_no,
		"debit": net if net > 0 else 0,
		"credit": -net if net < 0 else 0,
	}


def particulars_lines(lines):
	"""The lines Tally would show for this voucher: the party's if it has one, else all
	of them; and of those the debit side if there is one (Tally lists the debited
	ledger first), else the credit side."""
	candidates = [line for line in lines if line.party] or lines
	debits = [line for line in candidates if flt(line.debit) > flt(line.credit)]
	credits = [line for line in candidates if flt(line.credit) > flt(line.debit)]
	return debits or credits or candidates
