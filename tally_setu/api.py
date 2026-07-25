import frappe
from frappe import _
from frappe.utils import flt, nowdate


def _get_company(company=None):
	company = company or frappe.defaults.get_user_default("Company") or frappe.defaults.get_global_default(
		"company"
	)
	if not company:
		frappe.throw(_("No default Company set for this user"))
	return company


@frappe.whitelist()
def create_voucher(
	payment_type,
	amount,
	mode_of_payment=None,
	party_type=None,
	party=None,
	mode_of_payment_from=None,
	mode_of_payment_to=None,
	reference_no=None,
	remarks=None,
	posting_date=None,
	company=None,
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
	pe.reference_no = reference_no or "Tally Setu"
	pe.reference_date = posting_date or nowdate()
	pe.remarks = remarks

	pe.insert()
	pe.submit()

	return {"name": pe.name, "party": pe.party or pe.paid_from, "amount": pe.paid_amount}


@frappe.whitelist()
def create_journal_voucher(
	debit_account,
	credit_account,
	amount,
	reference_no=None,
	remarks=None,
	posting_date=None,
	company=None,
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
	je.cheque_no = reference_no or "Tally Setu"
	je.cheque_date = posting_date or nowdate()
	je.user_remark = remarks
	je.append("accounts", {"account": debit_account, "debit_in_account_currency": flt(amount)})
	je.append("accounts", {"account": credit_account, "credit_in_account_currency": flt(amount)})

	je.insert()
	je.submit()

	return {"name": je.name, "party": f"{debit_account} → {credit_account}", "amount": flt(amount)}
