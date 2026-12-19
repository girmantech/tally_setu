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
	# Asked for while the item is still being typed (a party chosen a moment earlier
	# looks its lines' rates up again), so a name that isn't an item yet is no error.
	frappe.has_permission("Item", "read", throw=True)
	if not frappe.db.exists("Item", item_code):
		return {"rate": None}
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
	references: str | list | None = None,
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

	`references` settles the party's bills, as Tally's bill-wise "Agst Ref" does:
	[{"reference_doctype", "reference_name", "allocated_amount"}, ...]. Whatever the
	bills don't take stays on the party's account as an advance.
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
	if payment_type != "Internal Transfer":
		for ref in _bill_references(references, amount):
			pe.append("references", ref)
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


BILL_DOCTYPES = ("Sales Invoice", "Purchase Invoice", "Journal Entry")


def _bill_references(references, amount):
	"""The bills a Payment or Receipt settles, checked: known document types, amounts
	above zero, and no more in all than the voucher's amount."""
	rows = frappe.parse_json(references) if references else []
	refs = []
	for row in rows or []:
		allocated = flt(row.get("allocated_amount"))
		if allocated <= 0:
			continue
		if row.get("reference_doctype") not in BILL_DOCTYPES or not row.get("reference_name"):
			frappe.throw(_("A bill must be a Sales Invoice, Purchase Invoice or Journal Entry"))
		refs.append(
			{
				"reference_doctype": row["reference_doctype"],
				"reference_name": row["reference_name"],
				"allocated_amount": allocated,
			}
		)

	total = sum(ref["allocated_amount"] for ref in refs)
	if total - flt(amount) > 0.005:
		frappe.throw(
			_("The bills take {0}, more than the voucher's amount of {1}").format(
				frappe.format_value(total, "Currency"), frappe.format_value(flt(amount), "Currency")
			)
		)
	return refs


@frappe.whitelist()
def get_pending_bills(party_type: str, party: str, company: str | None = None):
	"""The party's unpaid bills, oldest first, as Tally lists them for "Agst Ref":
	[{"voucher_type", "voucher_no", "bill_no", "posting_date", "due_date",
	"invoice_amount", "outstanding_amount"}, ...]. Empty when there are none, or the
	user may not make a Payment Entry or see the party."""
	from erpnext.accounts.doctype.payment_entry.payment_entry import (
		get_outstanding_reference_documents,
	)
	from erpnext.accounts.party import get_party_account

	if party_type not in ("Customer", "Supplier"):
		frappe.throw(_("Party Type must be Customer or Supplier"))
	company = _get_company(company)
	if not (
		frappe.has_permission("Payment Entry", "create")
		and frappe.has_permission(party_type, "read", doc=party)
	):
		return []

	args = {
		"posting_date": nowdate(),
		"company": company,
		"party_type": party_type,
		"party": party,
		"party_account": get_party_account(party_type, party, company),
		"get_outstanding_invoices": True,
	}
	# ERPNext says "No outstanding invoices found" in a message box when there are
	# none, which would pop up over the voucher being typed.
	muted = frappe.flags.mute_messages
	frappe.flags.mute_messages = True
	try:
		rows = get_outstanding_reference_documents(args)
	finally:
		frappe.flags.mute_messages = muted

	bills = [
		{
			"voucher_type": row.get("voucher_type"),
			"voucher_no": row.get("voucher_no"),
			"bill_no": row.get("bill_no"),
			"posting_date": str(row.get("posting_date") or ""),
			"due_date": str(row.get("due_date") or ""),
			"invoice_amount": flt(row.get("invoice_amount")),
			"outstanding_amount": flt(row.get("outstanding_amount")),
		}
		for row in rows or []
		if flt(row.get("outstanding_amount")) > 0 and row.get("voucher_type") in BILL_DOCTYPES
	]
	return sorted(bills, key=lambda bill: (bill["posting_date"], bill["voucher_no"]))


def _journal_lines(lines, debit_account=None, credit_account=None, amount=None):
	"""The Dr and Cr lines of a Journal, checked as Tally does before it accepts one:
	each line on one side only, at least two lines, and debits equal to credits.
	Party ledgers (Receivable, Payable) are refused: they need a party, which a
	Payment or Receipt carries."""
	rows = frappe.parse_json(lines) if lines else []
	if not rows and debit_account:
		rows = [
			{"account": debit_account, "debit": amount},
			{"account": credit_account, "credit": amount},
		]

	clean = []
	for row in rows or []:
		account = row.get("account")
		debit, credit = flt(row.get("debit"), 2), flt(row.get("credit"), 2)
		if not account and not debit and not credit:
			continue
		if not account:
			frappe.throw(_("Every line with an amount needs an account"))
		if (debit > 0) == (credit > 0) or debit < 0 or credit < 0:
			frappe.throw(_("{0}: enter either a debit or a credit").format(account))
		clean.append({"account": account, "debit": debit, "credit": credit})

	if len(clean) < 2:
		frappe.throw(_("A journal needs at least one debit and one credit line"))

	total_debit = flt(sum(row["debit"] for row in clean), 2)
	total_credit = flt(sum(row["credit"] for row in clean), 2)
	if total_debit != total_credit:
		frappe.throw(
			_("Debit {0} and Credit {1} don't match").format(
				frappe.format_value(total_debit, "Currency"),
				frappe.format_value(total_credit, "Currency"),
			)
		)

	party_ledgers = frappe.get_all(
		"Account",
		filters={
			"name": ["in", [row["account"] for row in clean]],
			"account_type": ["in", ["Receivable", "Payable"]],
		},
		pluck="name",
	)
	if party_ledgers:
		frappe.throw(_("{0} is a party ledger: use a Payment or Receipt for it").format(party_ledgers[0]))
	return clean


@frappe.whitelist(methods=["POST"])
def create_journal_voucher(
	debit_account: str | None = None,
	credit_account: str | None = None,
	amount: float | None = None,
	reference_no: str | None = None,
	remarks: str | None = None,
	posting_date: str | None = None,
	company: str | None = None,
	lines: str | list | None = None,
):
	"""Create and submit a Journal Entry — the ERPNext equivalent of a Tally Journal
	voucher. `lines` is [{"account", "debit", "credit"}, ...], as many as needed; the
	older one-debit, one-credit form (debit_account, credit_account, amount) still works.
	"""
	company = _get_company(company)

	if not frappe.has_permission("Journal Entry", "create"):
		frappe.throw(_("Not permitted to create Journal Entry"), frappe.PermissionError)

	rows = _journal_lines(lines, debit_account, credit_account, amount)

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
	for row in rows:
		je.append(
			"accounts",
			{
				"account": row["account"],
				"debit_in_account_currency": row["debit"],
				"credit_in_account_currency": row["credit"],
			},
		)

	je.insert()
	je.submit()

	debits = [row["account"] for row in rows if row["debit"]]
	credits = [row["account"] for row in rows if row["credit"]]
	more = len(rows) - 2
	party = f"{debits[0]} → {credits[0]}" + (f" (+{more})" if more > 0 else "")
	return {"name": je.name, "party": party, "amount": sum(row["debit"] for row in rows)}


# voucher -> (doctype, party field, field the reference number goes in)
ITEM_VOUCHERS = {
	"sales": ("Sales Invoice", "customer", "po_no"),
	"purchase": ("Purchase Invoice", "supplier", "bill_no"),
}


def _item_lines(items, item_code=None, qty=None, rate=None, partial=False):
	"""The item lines of a Sales or Purchase voucher: [{"item_code", "qty", "rate"}].
	A line with no item is a blank one and is skipped. The older single-item form
	(item_code, qty, rate) still works. A line with no qty or no rate is refused
	when saving (it would post at zero without a word); for the preview
	(partial=True) a line still being typed is simply left out of the totals."""
	rows = frappe.parse_json(items) if items else []
	if not rows and item_code:
		rows = [{"item_code": item_code, "qty": qty, "rate": rate}]

	clean = []
	for row in rows or []:
		if not row.get("item_code"):
			continue
		qty_ = flt(row.get("qty"))
		if qty_ <= 0:
			if partial:
				continue
			frappe.throw(_("{0}: Qty must be more than zero").format(row["item_code"]))
		if not partial and flt(row.get("rate")) <= 0:
			frappe.throw(_("{0}: Enter a rate").format(row["item_code"]))
		clean.append({"item_code": row["item_code"], "qty": qty_, "rate": flt(row.get("rate"))})
	return clean


def _build_item_voucher(
	voucher,
	party,
	lines,
	reference_no=None,
	remarks=None,
	posting_date=None,
	company=None,
	bill_date=None,
):
	"""An unsaved Sales/Purchase Invoice — the ERPNext equivalent of a Tally
	Sales/Purchase voucher — built the same way for the preview and for saving, so
	the totals and taxes shown are the ones that post.

	Deliberately leaves `update_stock` at its default (0/off): this app is
	scoped to Accounting/Selling/Item, not Inventory, so a quick voucher posts
	purely as an accounting document with no stock movement and no warehouse
	needed — confirmed both doctypes' warehouse validation is gated entirely
	behind update_stock. item_code + qty + rate is enough; income/expense
	account, cost center, UOM and the default tax template are filled in by the
	controller's own set_missing_values(), same as core ERPNext does for any invoice.
	"""
	doctype, party_field, reference_field = ITEM_VOUCHERS[voucher]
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
	if bill_date:
		doc.bill_date = bill_date
		# ERPNext counts the supplier's credit days from this date, and refuses a due
		# date past them, which the voucher's own date can be. Left blank, ERPNext
		# works out the due date itself in set_missing_values().
		doc.due_date = None
	doc.remarks = remarks
	for line in lines:
		doc.append("items", line)

	doc.set_missing_values()
	# ERPNext's own form puts the party's tax template (from a Tax Rule) or the
	# company's default one on a new invoice in the browser. An invoice made on the
	# server gets them only this way, and without it GST would be left off.
	doc.set_taxes()
	return doc


def _create_item_voucher(voucher, party, lines, reference_no, remarks, posting_date, company, bill_date=None):
	if not lines:
		frappe.throw(_("Add at least one item"))
	doc = _build_item_voucher(voucher, party, lines, reference_no, remarks, posting_date, company, bill_date)
	doc.insert()
	doc.submit()

	party_field = ITEM_VOUCHERS[voucher][1]
	return {"name": doc.name, "party": doc.get(party_field), "amount": doc.grand_total}


@frappe.whitelist()
def preview_item_voucher(
	voucher: str,
	party: str | None = None,
	items: str | list | None = None,
	posting_date: str | None = None,
	company: str | None = None,
	bill_date: str | None = None,
):
	"""What saving would post, without saving anything: the net total, each tax line
	(from the template ERPNext would apply, such as GST) and the grand total. Empty
	until there is a party and an item, or when ERPNext can't work it out yet (the
	save then says why). `bill_date` is the supplier's invoice date on a purchase,
	which ERPNext goes by when an item's tax changes from a certain date."""
	if voucher not in ITEM_VOUCHERS:
		frappe.throw(_("Voucher must be sales or purchase"))
	lines = _item_lines(items, partial=True)
	if not party or not lines:
		return {}

	# While typing, a half-filled line is normal: no message boxes from ERPNext.
	muted = frappe.flags.mute_messages
	frappe.flags.mute_messages = True
	try:
		doc = _build_item_voucher(
			voucher, party, lines, posting_date=posting_date, company=company, bill_date=bill_date
		)
		doc.calculate_taxes_and_totals()
	except frappe.ValidationError:
		return {}
	finally:
		frappe.flags.mute_messages = muted

	return {
		"net_total": flt(doc.net_total),
		"taxes": [
			{"description": tax.description, "rate": flt(tax.rate), "amount": flt(tax.tax_amount)}
			for tax in doc.get("taxes") or []
		],
		"total_taxes": flt(doc.total_taxes_and_charges),
		"grand_total": flt(doc.grand_total),
		"rounded_total": flt(doc.rounded_total) or flt(doc.grand_total),
	}


@frappe.whitelist(methods=["POST"])
def create_sales_voucher(
	customer: str,
	item_code: str | None = None,
	qty: float | None = None,
	rate: float | None = None,
	reference_no: str | None = None,
	remarks: str | None = None,
	posting_date: str | None = None,
	company: str | None = None,
	items: str | list | None = None,
):
	"""Create and submit a Sales Invoice — the ERPNext equivalent of a Tally Sales
	voucher (F8). `items` is [{"item_code", "qty", "rate"}, ...]."""
	lines = _item_lines(items, item_code, qty, rate)
	return _create_item_voucher("sales", customer, lines, reference_no, remarks, posting_date, company)


@frappe.whitelist(methods=["POST"])
def create_purchase_voucher(
	supplier: str,
	item_code: str | None = None,
	qty: float | None = None,
	rate: float | None = None,
	reference_no: str | None = None,
	remarks: str | None = None,
	posting_date: str | None = None,
	company: str | None = None,
	items: str | list | None = None,
	bill_date: str | None = None,
):
	"""Create and submit a Purchase Invoice — the ERPNext equivalent of a Tally
	Purchase voucher (F9). `items` is [{"item_code", "qty", "rate"}, ...].
	`reference_no` and `bill_date` are the number and date on the supplier's invoice."""
	lines = _item_lines(items, item_code, qty, rate)
	return _create_item_voucher(
		"purchase", supplier, lines, reference_no, remarks, posting_date, company, bill_date
	)


# kind -> (doctype, filters that pick that voucher type, field holding the party or
# particulars, field holding the amount, field holding the narration)
RECENT_VOUCHERS = {
	"pay": ("Payment Entry", {"payment_type": "Pay"}, "party", "paid_amount", "remarks"),
	"receive": ("Payment Entry", {"payment_type": "Receive"}, "party", "paid_amount", "remarks"),
	"contra": (
		"Payment Entry",
		{"payment_type": "Internal Transfer"},
		"paid_to",
		"paid_amount",
		"remarks",
	),
	"journal": (
		"Journal Entry",
		{"voucher_type": "Journal Entry"},
		"title",
		"total_debit",
		"user_remark",
	),
	"sales": ("Sales Invoice", {}, "customer_name", "grand_total", "remarks"),
	"purchase": ("Purchase Invoice", {}, "supplier_name", "grand_total", "remarks"),
}


@frappe.whitelist()
def get_recent_vouchers(kind: str, start: int = 0, page_length: int = 20):
	"""The latest saved vouchers of one type, newest first, for paging back through
	them with PageUp and PageDown as in Tally. Only what this user may see."""
	if kind not in RECENT_VOUCHERS:
		frappe.throw(_("Unknown voucher type"))
	doctype, filters, party_field, amount_field, remarks_field = RECENT_VOUCHERS[kind]
	company = _default_company()

	rows = frappe.get_list(
		doctype,
		filters={**filters, "docstatus": 1, **({"company": company} if company else {})},
		fields=["name", "posting_date", party_field, amount_field, remarks_field],
		order_by="posting_date desc, creation desc",
		start=max(int(start), 0),
		page_length=min(max(int(page_length), 1), 50),
	)
	return [
		{
			"doctype": doctype,
			"name": row.name,
			"posting_date": str(row.posting_date),
			"party": row.get(party_field),
			"amount": flt(row.get(amount_field)),
			"remarks": row.get(remarks_field),
		}
		for row in rows
	]
