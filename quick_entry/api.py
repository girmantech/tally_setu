import frappe
from frappe import _
from frappe.utils import flt, nowdate


@frappe.whitelist()
def create_voucher(
	payment_type,
	party_type,
	party,
	amount,
	mode_of_payment,
	reference_no=None,
	remarks=None,
	posting_date=None,
	company=None,
):
	"""Create and submit a standalone Payment Entry (no invoice references) —
	the ERPNext equivalent of a Tally Payment/Receipt voucher.

	Reuses ERPNext's own account-resolution helpers instead of re-deriving
	paid_from/paid_to; Payment Entry.validate() fills in exchange rates,
	account currencies, and base amounts on save.
	"""
	if payment_type not in ("Pay", "Receive"):
		frappe.throw(_("Payment Type must be Pay or Receive"))

	from erpnext.accounts.doctype.sales_invoice.sales_invoice import get_bank_cash_account
	from erpnext.accounts.party import get_party_account

	company = company or frappe.defaults.get_user_default("Company") or frappe.defaults.get_global_default(
		"company"
	)
	if not company:
		frappe.throw(_("No default Company set for this user"))

	if not frappe.has_permission("Payment Entry", "create"):
		frappe.throw(_("Not permitted to create Payment Entry"), frappe.PermissionError)

	party_account = get_party_account(party_type, party, company)
	bank_account = get_bank_cash_account(mode_of_payment, company).get("account")

	pe = frappe.new_doc("Payment Entry")
	pe.payment_type = payment_type
	pe.company = company
	pe.posting_date = posting_date or nowdate()
	pe.mode_of_payment = mode_of_payment
	pe.party_type = party_type
	pe.party = party
	pe.paid_from = party_account if payment_type == "Receive" else bank_account
	pe.paid_to = party_account if payment_type == "Pay" else bank_account
	pe.paid_amount = flt(amount)
	pe.received_amount = flt(amount)
	pe.reference_no = reference_no or "Quick Entry"
	pe.reference_date = posting_date or nowdate()
	pe.remarks = remarks

	pe.insert()
	pe.submit()

	return {"name": pe.name, "party": pe.party, "amount": pe.paid_amount}
