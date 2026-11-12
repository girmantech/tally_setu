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


CASH_BANK = ("Cash", "Bank")


def _cash_or_bank_account(account, company):
	"""`account` if it is a Cash or Bank ledger of `company` that can take postings,
	else an error. The dialog only offers these, but the API is open to any caller."""
	row = frappe.db.get_value(
		"Account", account, ["company", "account_type", "is_group", "disabled"], as_dict=True
	)
	if not row or row.company != company or row.is_group or row.disabled or row.account_type not in CASH_BANK:
		frappe.throw(_("{0} is not a Cash or Bank ledger of {1}").format(account, company))
	return account


@frappe.whitelist()
def get_voucher_defaults():
	"""What a new quick voucher starts with: the user's company, its currency and its
	default Cash ledger, as Tally starts a Payment voucher on Cash."""
	company = _default_company()
	if not company:
		return {}
	cash, currency = frappe.get_cached_value("Company", company, ["default_cash_account", "default_currency"])
	return {"company": company, "currency": currency, "cash_account": cash}


@frappe.whitelist()
def get_ledger_balance(
	account: str | None = None,
	party_type: str | None = None,
	party: str | None = None,
	company: str | None = None,
):
	"""A ledger's or party's balance today, as Tally shows "Cur Bal" under it.
	Positive is Dr, negative is Cr. For an account, also its type, so the dialog can
	tell a Bank ledger (which needs a reference) from a Cash one.

	Anything the user may not see is left out rather than raised: the dialog asks on
	every change, and an error there would pop up over the voucher being typed."""
	from erpnext.accounts.utils import get_balance_on

	company = _get_company(company)
	# Balances are ledger figures: only for people who may read the ledger.
	may_see_balance = frappe.has_permission("GL Entry", "read")

	if party:
		if party_type not in ("Customer", "Supplier"):
			frappe.throw(_("Party Type must be Customer or Supplier"))
		if not (may_see_balance and frappe.has_permission(party_type, "read", doc=party)):
			return {}
		return {"balance": get_balance_on(party_type=party_type, party=party, company=company)}

	if not account:
		frappe.throw(_("Give an account or a party"))
	if not frappe.has_permission("Account", "read", doc=account):
		return {}
	out = {"account_type": frappe.get_cached_value("Account", account, "account_type")}
	if may_see_balance:
		out["balance"] = get_balance_on(account=account, company=company)
	return out


@frappe.whitelist()
def get_item_rate(
	item_code: str,
	voucher: str,
	party: str | None = None,
	posting_date: str | None = None,
	company: str | None = None,
):
	"""The rate ERPNext would put on a Sales or Purchase Invoice line for this item:
	the selling or buying price list rate, with the party's own prices if it has any.
	None when there is no price, so the dialog leaves the Rate box for the user."""
	from erpnext.stock.get_item_details import get_item_details

	if voucher not in ("sales", "purchase"):
		frappe.throw(_("Voucher must be sales or purchase"))
	frappe.has_permission("Item", "read", doc=item_code, throw=True)

	company = _get_company(company)
	selling = voucher == "sales"
	currency = frappe.get_cached_value("Company", company, "default_currency")
	ctx = frappe._dict(
		item_code=item_code,
		company=company,
		doctype="Sales Invoice" if selling else "Purchase Invoice",
		currency=currency,
		price_list_currency=currency,
		conversion_rate=1,
		plc_conversion_rate=1,
		conversion_factor=1,
		qty=1,
		is_pos=0,
		update_stock=0,
		transaction_date=posting_date or nowdate(),
		price_list=frappe.db.get_single_value(
			"Selling Settings" if selling else "Buying Settings",
			"selling_price_list" if selling else "buying_price_list",
		),
	)
	ctx["customer" if selling else "supplier"] = party

	try:
		details = get_item_details(ctx)
	except frappe.ValidationError:
		# A disabled or otherwise unusable item: saving the voucher reports why.
		return {"rate": None}
	return {"rate": flt(details.get("rate")) or flt(details.get("price_list_rate")) or None}


@frappe.whitelist(methods=["POST"])
def create_voucher(
	payment_type: str,
	amount: float,
	mode_of_payment: str | None = None,
	party_type: str | None = None,
	party: str | None = None,
	mode_of_payment_from: str | None = None,
	mode_of_payment_to: str | None = None,
	account: str | None = None,
	account_from: str | None = None,
	account_to: str | None = None,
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

	The Cash or Bank ledger can also be named directly, as Tally users do:
	`account` for Pay/Receive, `account_from`/`account_to` for Contra. A named
	ledger wins over a Mode of Payment.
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

	def ledger(account, mode):
		if account:
			return _cash_or_bank_account(account, company)
		return get_bank_cash_account(mode, company).get("account")

	if payment_type == "Internal Transfer":
		pe.paid_from = ledger(account_from, mode_of_payment_from)
		pe.paid_to = ledger(account_to, mode_of_payment_to)
	else:
		party_account = get_party_account(party_type, party, company)
		bank_account = ledger(account, mode_of_payment)
		if mode_of_payment:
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
	# Without custom_remarks ERPNext replaces the narration with its own
	# "Amount INR 10.0 received from ..." when the entry is saved.
	if remarks:
		pe.remarks = remarks
		pe.custom_remarks = 1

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
