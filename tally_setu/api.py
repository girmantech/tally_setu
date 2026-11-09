import frappe
from frappe import _
from frappe.utils import flt, nowdate

from tally_setu.shortcuts import preview_settings, preview_user_settings, resolve_for_user


def _default_company():
	return frappe.defaults.get_user_default("Company") or frappe.defaults.get_global_default("company")


def _get_company(company=None):
	company = company or _default_company()
	if not company:
		frappe.throw(_("No default Company set for this user"))
	return company


@frappe.whitelist()
def get_shortcuts():
	"""The keys the Desk should currently bind for this user — lets an open page
	rebind right after the settings change, instead of waiting for a reload."""
	return resolve_for_user(frappe.session.user)


@frappe.whitelist(methods=["POST"])
def ensure_my_shortcuts():
	"""The name of the current user's own shortcut settings, making the record the
	first time. Every user has at most one, named after them."""
	user = frappe.session.user
	if not frappe.db.exists("Tally Setu User Shortcuts", user):
		frappe.get_doc({"doctype": "Tally Setu User Shortcuts", "user": user}).insert()
	return user


@frappe.whitelist()
def get_gateway_info():
	"""What the Tally Setu workspace shows about the current company: its name, the
	financial year today falls in, and the date of its latest posted entry. Whatever
	can't be worked out is left out, and the page keeps its dash for it."""
	from erpnext.accounts.utils import get_fiscal_year

	company = _default_company()
	if not company:
		return {}

	info = {"company": company}

	year = get_fiscal_year(nowdate(), company=company, as_dict=True, raise_on_missing=False, verbose=0)
	if year:
		info["year_start"] = str(year.year_start_date)
		info["year_end"] = str(year.year_end_date)

	# The date alone, of the company the user is already working in, so no
	# permission on the ledger is needed to see it.
	last_entry = frappe.get_all(
		"GL Entry",
		filters={"company": company, "is_cancelled": 0},
		order_by="posting_date desc",
		limit=1,
		pluck="posting_date",
	)
	if last_entry:
		info["last_entry"] = str(last_entry[0])

	return info


@frappe.whitelist()
def check_shortcuts(scheme: str | None = None, shortcuts: str | list | None = None):
	"""Errors and resulting keys for the settings form's current, unsaved values,
	so it can warn while the admin edits instead of only when they save."""
	frappe.has_permission("Tally Setu Settings", "write", throw=True)
	return preview_settings(scheme, frappe.parse_json(shortcuts))


@frappe.whitelist()
def check_my_shortcuts(scheme: str | None = None, shortcuts: str | list | None = None):
	"""The same for a user's own form: what their unsaved choices would resolve to
	on top of the site's saved settings."""
	return preview_user_settings(scheme, frappe.parse_json(shortcuts))


@frappe.whitelist(methods=["POST"])
def create_voucher(
	payment_type: str,
	amount: float,
	mode_of_payment: str | None = None,
	party_type: str | None = None,
	party: str | None = None,
	mode_of_payment_from: str | None = None,
	mode_of_payment_to: str | None = None,
	reference_no: str | None = None,
	remarks: str | None = None,
	posting_date: str | None = None,
	company: str | None = None,
):
	"""Create and submit a standalone Payment Entry (no invoice references) —
	the ERPNext equivalent of a Tally Payment/Receipt/Contra voucher.

	Reuses ERPNext's own account-resolution helpers instead of re-deriving
	paid_from/paid_to; Payment Entry.validate() fills in exchange rates,
	account currencies, and base amounts on save.

	Contra (payment_type="Internal Transfer") has no party — both sides are
	cash/bank accounts, resolved from mode_of_payment_from/mode_of_payment_to
	instead of the single mode_of_payment used for Pay/Receive.
	"""
	if payment_type not in ("Pay", "Receive", "Internal Transfer"):
		frappe.throw(_("Payment Type must be Pay, Receive, or Internal Transfer"))

	from erpnext.accounts.doctype.sales_invoice.sales_invoice import get_bank_cash_account
	from erpnext.accounts.party import get_party_account

	company = _get_company(company)

	if not frappe.has_permission("Payment Entry", "create"):
		frappe.throw(_("Not permitted to create Payment Entry"), frappe.PermissionError)

	pe = frappe.new_doc("Payment Entry")
	pe.payment_type = payment_type
	pe.company = company
	pe.posting_date = posting_date or nowdate()

	if payment_type == "Internal Transfer":
		pe.paid_from = get_bank_cash_account(mode_of_payment_from, company).get("account")
		pe.paid_to = get_bank_cash_account(mode_of_payment_to, company).get("account")
	else:
		party_account = get_party_account(party_type, party, company)
		bank_account = get_bank_cash_account(mode_of_payment, company).get("account")
		pe.mode_of_payment = mode_of_payment
		pe.party_type = party_type
		pe.party = party
		pe.paid_from = party_account if payment_type == "Receive" else bank_account
		pe.paid_to = party_account if payment_type == "Pay" else bank_account

	pe.paid_amount = flt(amount)
	pe.received_amount = flt(amount)
	# Left blank unless given: ERPNext itself asks for a reference on a bank
	# entry ("Reference No and Reference Date is mandatory for Bank
	# transaction"), and a made-up one would end up in bank reconciliation.
	if reference_no:
		pe.reference_no = reference_no
		pe.reference_date = posting_date or nowdate()
	pe.remarks = remarks

	pe.insert()
	pe.submit()

	return {"name": pe.name, "party": pe.party or pe.paid_from, "amount": pe.paid_amount}


@frappe.whitelist(methods=["POST"])
def create_journal_voucher(
	debit_account: str,
	credit_account: str,
	amount: float,
	reference_no: str | None = None,
	remarks: str | None = None,
	posting_date: str | None = None,
	company: str | None = None,
):
	"""Create and submit a minimal two-line Journal Entry — the ERPNext
	equivalent of a Tally Journal voucher: one Dr account, one Cr account,
	one amount.

	Deliberately doesn't accept Receivable/Payable accounts (the dialog's
	Account fields already filter these out) — a party-specific adjustment
	belongs on a Payment Entry, not a generic journal line.
	"""
	company = _get_company(company)

	if not frappe.has_permission("Journal Entry", "create"):
		frappe.throw(_("Not permitted to create Journal Entry"), frappe.PermissionError)

	je = frappe.new_doc("Journal Entry")
	je.voucher_type = "Journal Entry"
	je.company = company
	je.posting_date = posting_date or nowdate()
	# Only a "Bank Entry" needs a reference; this is a plain Journal Entry. A
	# date without a number is refused, so the two are set together.
	if reference_no:
		je.cheque_no = reference_no
		je.cheque_date = posting_date or nowdate()
	je.user_remark = remarks
	je.append("accounts", {"account": debit_account, "debit_in_account_currency": flt(amount)})
	je.append("accounts", {"account": credit_account, "credit_in_account_currency": flt(amount)})

	je.insert()
	je.submit()

	return {"name": je.name, "party": f"{debit_account} → {credit_account}", "amount": flt(amount)}


def _create_item_voucher(
	doctype,
	party_field,
	party,
	item_code,
	qty,
	rate,
	reference_field,
	reference_no,
	remarks,
	posting_date,
	company,
):
	"""Shared builder for a single-line Sales/Purchase Invoice — the ERPNext
	equivalent of a Tally Sales/Purchase voucher.

	Deliberately leaves `update_stock` at its default (0/off): this app is
	scoped to Accounting/Selling/Item, not Inventory, so a quick voucher posts
	purely as an accounting document with no stock movement and no warehouse
	needed — confirmed both doctypes' warehouse validation is gated entirely
	behind update_stock. item_code + qty + rate is enough; income/expense
	account, cost center, and UOM are filled in by the controller's own
	set_missing_values() during insert()/submit(), same as core ERPNext does
	for any invoice.
	"""
	company = _get_company(company)

	if not frappe.has_permission(doctype, "create"):
		frappe.throw(_("Not permitted to create {0}").format(doctype), frappe.PermissionError)

	doc = frappe.new_doc(doctype)
	doc.set(party_field, party)
	doc.company = company
	doc.posting_date = posting_date or nowdate()
	# Without this ERPNext throws the date away and posts on today's date
	# (TransactionBase.validate_posting_time), so a back-dated voucher would
	# land in the wrong period.
	doc.set_posting_time = 1
	doc.due_date = posting_date or nowdate()
	# Left blank unless given. A made-up number would break the supplier-invoice
	# uniqueness check on the second purchase from the same supplier, and would
	# feed a fake number into GST reconciliation.
	if reference_no:
		doc.set(reference_field, reference_no)
	doc.remarks = remarks
	doc.append("items", {"item_code": item_code, "qty": flt(qty), "rate": flt(rate)})

	doc.insert()
	doc.submit()

	return {"name": doc.name, "party": doc.get(party_field), "amount": doc.grand_total}


@frappe.whitelist(methods=["POST"])
def create_sales_voucher(
	customer: str,
	item_code: str,
	qty: float,
	rate: float,
	reference_no: str | None = None,
	remarks: str | None = None,
	posting_date: str | None = None,
	company: str | None = None,
):
	"""Create and submit a single-line Sales Invoice — the ERPNext
	equivalent of a Tally Sales voucher (F8)."""
	return _create_item_voucher(
		"Sales Invoice",
		"customer",
		customer,
		item_code,
		qty,
		rate,
		"po_no",
		reference_no,
		remarks,
		posting_date,
		company,
	)


@frappe.whitelist(methods=["POST"])
def create_purchase_voucher(
	supplier: str,
	item_code: str,
	qty: float,
	rate: float,
	reference_no: str | None = None,
	remarks: str | None = None,
	posting_date: str | None = None,
	company: str | None = None,
):
	"""Create and submit a single-line Purchase Invoice — the ERPNext
	equivalent of a Tally Purchase voucher (F9)."""
	return _create_item_voucher(
		"Purchase Invoice",
		"supplier",
		supplier,
		item_code,
		qty,
		rate,
		"bill_no",
		reference_no,
		remarks,
		posting_date,
		company,
	)
