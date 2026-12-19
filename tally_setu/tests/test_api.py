import json
from datetime import date
from types import SimpleNamespace
from unittest.mock import patch

import frappe
from frappe.tests import UnitTestCase

from tally_setu import api


class FakeDoc(SimpleNamespace):
	"""Stands in for a Payment Entry / Journal Entry / invoice: records what the
	API sets on it, and "saves" without touching the database."""

	def __init__(self):
		super().__init__(name="X-0001", grand_total=0, items=[], accounts=[], references=[], party=None)

	def set(self, key, value):
		setattr(self, key, value)

	def get(self, key):
		return getattr(self, key, None)

	def append(self, table, row):
		getattr(self, table).append(row)

	def insert(self):
		self.inserted = True

	def submit(self):
		self.submitted = True

	def set_missing_values(self):
		self.missing_values_set = True

	def set_taxes(self):
		self.taxes_set = True


class ApiTestCase(UnitTestCase):
	def setUp(self):
		self.doc = FakeDoc()
		patches = [
			patch("frappe.new_doc", return_value=self.doc),
			patch("frappe.has_permission", return_value=True),
			patch.object(api, "_get_company", return_value="Test Co"),
			patch("erpnext.accounts.party.get_party_account", return_value="Debtors - TC"),
			patch(
				"erpnext.accounts.doctype.sales_invoice.sales_invoice.get_bank_cash_account",
				return_value={"account": "Cash - TC"},
			),
		]
		for p in patches:
			p.start()
			self.addCleanup(p.stop)


class TestWhitelistedMethods(ApiTestCase):
	def test_methods_that_change_data_refuse_get(self):
		for method in (
			api.ensure_my_shortcuts,
			api.create_voucher,
			api.create_journal_voucher,
			api.create_sales_voucher,
			api.create_purchase_voucher,
		):
			# Frappe used to keep these as a list and now keeps a tuple.
			self.assertEqual(list(frappe.allowed_http_methods_for_whitelisted_func[method]), ["POST"])

	def test_numbers_may_arrive_as_text(self):
		# A form post sends every value as a string; the type hints must still let it in.
		api.create_sales_voucher("Cust", "ITEM-1", "2", "50.5", posting_date="2026-10-20")

		self.assertEqual(self.doc.items[0]["qty"], 2)
		self.assertEqual(self.doc.items[0]["rate"], 50.5)

	def test_text_that_is_not_a_number_is_refused(self):
		with self.assertRaises(frappe.FrappeTypeError):
			api.create_sales_voucher("Cust", "ITEM-1", "two", 50)


class TestBackDatedVouchers(ApiTestCase):
	def test_sales_voucher_keeps_its_posting_date(self):
		# Without set_posting_time ERPNext replaces the date with today's.
		api.create_sales_voucher("Cust", "ITEM-1", 2, 50, posting_date="2026-10-20")

		self.assertEqual(self.doc.set_posting_time, 1)
		self.assertEqual(self.doc.posting_date, "2026-10-20")
		self.assertEqual(self.doc.due_date, "2026-10-20")

	def test_purchase_voucher_keeps_its_posting_date(self):
		api.create_purchase_voucher("Supp", "ITEM-1", 2, 50, posting_date="2026-10-20")

		self.assertEqual(self.doc.set_posting_time, 1)
		self.assertEqual(self.doc.posting_date, "2026-10-20")

	def test_voucher_without_a_date_still_posts_today(self):
		api.create_sales_voucher("Cust", "ITEM-1", 1, 10)

		self.assertEqual(self.doc.set_posting_time, 1)
		self.assertTrue(self.doc.posting_date)

	def test_voucher_is_inserted_and_submitted(self):
		api.create_purchase_voucher("Supp", "ITEM-1", 1, 10)

		self.assertTrue(self.doc.inserted)
		self.assertTrue(self.doc.submitted)


class TestNoMadeUpReferences(ApiTestCase):
	def test_payment_without_a_reference_has_none(self):
		api.create_voucher("Pay", 100, mode_of_payment="Cash", party_type="Supplier", party="Supp")

		self.assertFalse(getattr(self.doc, "reference_no", None))
		self.assertFalse(getattr(self.doc, "reference_date", None))

	def test_payment_with_a_reference_keeps_it_with_a_date(self):
		api.create_voucher(
			"Pay",
			100,
			mode_of_payment="Bank",
			party_type="Supplier",
			party="Supp",
			reference_no="CHQ-123",
			posting_date="2026-10-20",
		)

		self.assertEqual(self.doc.reference_no, "CHQ-123")
		self.assertEqual(self.doc.reference_date, "2026-10-20")

	def test_contra_without_a_reference_has_none(self):
		api.create_voucher("Internal Transfer", 100, mode_of_payment_from="Cash", mode_of_payment_to="Bank")

		self.assertFalse(getattr(self.doc, "reference_no", None))

	def test_journal_without_a_reference_has_neither_number_nor_date(self):
		# A cheque date without a number is refused by ERPNext, so both stay unset.
		api.create_journal_voucher("Rent - TC", "Cash - TC", 100)

		self.assertFalse(getattr(self.doc, "cheque_no", None))
		self.assertFalse(getattr(self.doc, "cheque_date", None))

	def test_journal_with_a_reference_sets_number_and_date(self):
		api.create_journal_voucher(
			"Rent - TC", "Cash - TC", 100, reference_no="J-9", posting_date="2026-10-20"
		)

		self.assertEqual(self.doc.cheque_no, "J-9")
		self.assertEqual(self.doc.cheque_date, "2026-10-20")

	def test_sales_without_a_reference_leaves_po_no_unset(self):
		api.create_sales_voucher("Cust", "ITEM-1", 1, 10)

		self.assertFalse(getattr(self.doc, "po_no", None))

	def test_purchase_without_a_reference_leaves_bill_no_unset(self):
		# A made-up bill_no would trip the supplier-invoice uniqueness check on the
		# second purchase from the same supplier, and would feed GST reconciliation.
		api.create_purchase_voucher("Supp", "ITEM-1", 1, 10)

		self.assertFalse(getattr(self.doc, "bill_no", None))

	def test_purchase_with_a_reference_stores_it_as_the_supplier_invoice_no(self):
		api.create_purchase_voucher("Supp", "ITEM-1", 1, 10, reference_no="INV/22")

		self.assertEqual(self.doc.bill_no, "INV/22")

	def test_purchase_without_a_supplier_invoice_date_has_none(self):
		# GST reconciliation matches on this date too, so the voucher's own is not used.
		api.create_purchase_voucher(
			"Supp", "ITEM-1", 1, 10, reference_no="INV/22", posting_date="2026-10-20", bill_date=""
		)

		self.assertFalse(getattr(self.doc, "bill_date", None))
		self.assertEqual(self.doc.due_date, "2026-10-20")

	def test_blank_string_from_the_form_counts_as_no_reference(self):
		api.create_purchase_voucher("Supp", "ITEM-1", 1, 10, reference_no="")
		api.create_journal_voucher("Rent - TC", "Cash - TC", 100, reference_no="")

		self.assertFalse(getattr(self.doc, "bill_no", None))
		self.assertFalse(getattr(self.doc, "cheque_no", None))


class TestSupplierInvoiceDate(ApiTestCase):
	"""The date on the supplier's own invoice, which can be earlier than the voucher's."""

	def test_it_is_kept_apart_from_the_posting_date(self):
		api.create_purchase_voucher(
			"Supp",
			items=[{"item_code": "ITEM-1", "qty": 1, "rate": 10}],
			reference_no="INV/22",
			posting_date="2026-10-20",
			bill_date="2026-10-05",
		)

		self.assertEqual(self.doc.bill_no, "INV/22")
		self.assertEqual(self.doc.bill_date, "2026-10-05")
		self.assertEqual(self.doc.posting_date, "2026-10-20")

	def test_erpnext_works_out_the_due_date_from_it(self):
		# With 10 days' credit, a 5 October invoice is due on the 15th: ERPNext would
		# refuse the voucher's own 20 October as a due date past the credit period.
		api.create_purchase_voucher(
			"Supp", "ITEM-1", 1, 10, posting_date="2026-10-20", bill_date="2026-10-05"
		)

		self.assertIsNone(self.doc.due_date)
		self.assertTrue(self.doc.missing_values_set)

	def test_the_preview_uses_it_too(self):
		# An item's tax template can start or end on a date, and ERPNext goes by this one.
		with patch.object(api, "_build_item_voucher", side_effect=frappe.ValidationError) as build:
			api.preview_item_voucher(
				"purchase",
				"Supp",
				[{"item_code": "ITEM-1", "qty": 1, "rate": 10}],
				posting_date="2026-10-20",
				bill_date="2026-10-05",
			)

		self.assertEqual(build.call_args.kwargs["bill_date"], "2026-10-05")
		self.assertEqual(build.call_args.kwargs["posting_date"], "2026-10-20")


class TestCompanyChoice(UnitTestCase):
	def test_explicit_company_wins(self):
		with patch("frappe.defaults.get_user_default", return_value="User Co"):
			self.assertEqual(api._get_company("Given Co"), "Given Co")

	def test_falls_back_to_the_users_default_then_the_global_one(self):
		with (
			patch("frappe.defaults.get_user_default", return_value=None),
			patch("frappe.defaults.get_global_default", return_value="Global Co"),
		):
			self.assertEqual(api._get_company(), "Global Co")

		with patch("frappe.defaults.get_user_default", return_value="User Co"):
			self.assertEqual(api._get_company(), "User Co")

	def test_no_company_at_all_is_an_error(self):
		with (
			patch("frappe.defaults.get_user_default", return_value=None),
			patch("frappe.defaults.get_global_default", return_value=None),
			self.assertRaises(frappe.ValidationError),
		):
			api._get_company()


class TestGatewayInfo(UnitTestCase):
	"""What the workspace shows about the company on its left."""

	def info(self, company="Test Co", year=None, last_entries=()):
		with (
			patch.object(api, "_default_company", return_value=company),
			patch("frappe.get_all", return_value=list(last_entries)) as get_all,
			patch("erpnext.accounts.utils.get_fiscal_year", return_value=year) as get_year,
		):
			result = api.get_gateway_info()
		self.get_all = get_all
		self.get_year = get_year
		return result

	def test_company_financial_year_and_last_entry(self):
		year = frappe._dict(year_start_date=date(2026, 4, 1), year_end_date=date(2027, 3, 31))

		self.assertEqual(
			self.info(year=year, last_entries=[date(2026, 11, 3)]),
			{
				"company": "Test Co",
				"year_start": "2026-04-01",
				"year_end": "2027-03-31",
				"last_entry": "2026-11-03",
			},
		)

	def test_last_entry_is_the_latest_uncancelled_one_of_this_company(self):
		self.info(year=False)

		_, kwargs = self.get_all.call_args
		self.assertEqual(kwargs["filters"], {"company": "Test Co", "is_cancelled": 0})
		self.assertEqual(kwargs["order_by"], "posting_date desc")

	def test_a_company_with_no_entries_leaves_the_date_out(self):
		self.assertNotIn("last_entry", self.info(year=False))

	def test_the_year_is_looked_up_for_that_company_without_raising_or_messaging(self):
		self.info(year=False)

		_, kwargs = self.get_year.call_args
		self.assertEqual(kwargs["company"], "Test Co")
		self.assertFalse(kwargs["raise_on_missing"])
		self.assertEqual(kwargs["verbose"], 0)

	def test_no_financial_year_still_gives_the_company(self):
		self.assertEqual(self.info(year=False), {"company": "Test Co"})

	def test_no_company_gives_nothing_rather_than_an_error(self):
		self.assertEqual(self.info(company=None), {})


class TestUsersOwnShortcuts(UnitTestCase):
	def test_get_shortcuts_gives_the_current_users_keys(self):
		with (
			patch.object(api, "resolve_for_user", return_value=[{"action": "pay"}]) as resolve,
			patch("frappe.session", SimpleNamespace(user="a@example.com")),
		):
			self.assertEqual(api.get_shortcuts(), [{"action": "pay"}])

		resolve.assert_called_once_with("a@example.com")

	def test_ensure_my_shortcuts_makes_the_record_the_first_time(self):
		record = SimpleNamespace(insert=lambda: setattr(record, "inserted", True))
		with (
			patch("frappe.session", SimpleNamespace(user="a@example.com")),
			patch("frappe.db.exists", return_value=False),
			patch("frappe.get_doc", return_value=record) as get_doc,
		):
			name = api.ensure_my_shortcuts()

		self.assertEqual(name, "a@example.com")
		get_doc.assert_called_once_with({"doctype": "Tally Setu User Shortcuts", "user": "a@example.com"})
		self.assertTrue(record.inserted)

	def test_ensure_my_shortcuts_leaves_an_existing_record_alone(self):
		with (
			patch("frappe.session", SimpleNamespace(user="a@example.com")),
			patch("frappe.db.exists", return_value=True),
			patch("frappe.get_doc") as get_doc,
		):
			self.assertEqual(api.ensure_my_shortcuts(), "a@example.com")

		get_doc.assert_not_called()

	def test_check_my_shortcuts_previews_the_users_unsaved_values(self):
		rows = [{"action": "Payment", "shortcut": "F10", "enabled": 1}]
		with patch.object(api, "preview_user_settings", return_value={"errors": []}) as preview:
			result = api.check_my_shortcuts("Alt + Letter", json.dumps(rows))

		self.assertEqual(result, {"errors": []})
		preview.assert_called_once_with("Alt + Letter", rows)


class TestBoot(UnitTestCase):
	def test_boot_data_holds_this_users_keys(self):
		from tally_setu import boot

		bootinfo = SimpleNamespace()
		with (
			patch("frappe.session", SimpleNamespace(user="a@example.com")),
			patch.object(boot, "resolve_for_user", return_value=[{"action": "pay", "key": "f2"}]) as resolve,
			patch.object(boot, "day_book_report", return_value="Tally Day Book"),
		):
			boot.boot_session(bootinfo)

		resolve.assert_called_once_with("a@example.com")
		self.assertEqual(
			bootinfo.tally_setu,
			{"shortcuts": [{"action": "pay", "key": "f2"}], "day_book": "Tally Day Book"},
		)

	def test_guests_get_nothing(self):
		from tally_setu import boot

		bootinfo = SimpleNamespace()
		with patch("frappe.session", SimpleNamespace(user="Guest")):
			boot.boot_session(bootinfo)

		self.assertFalse(hasattr(bootinfo, "tally_setu"))


class TestMissingRecords(UnitTestCase):
	def test_no_record_for_a_user_is_none_not_an_error(self):
		from tally_setu.shortcuts import get_user_settings

		with patch("frappe.get_cached_doc", side_effect=frappe.DoesNotExistError):
			self.assertIsNone(get_user_settings("nobody@example.com"))

	def test_a_site_that_has_not_migrated_yet_is_none_not_an_error(self):
		from tally_setu.shortcuts import get_user_settings

		with patch("frappe.get_cached_doc", side_effect=ImportError):
			self.assertIsNone(get_user_settings("a@example.com"))


def ledger(company="Test Co", account_type="Cash", is_group=0, disabled=0):
	"""A row as frappe.db.get_value returns it for an Account."""
	return frappe._dict(company=company, account_type=account_type, is_group=is_group, disabled=disabled)


class TestCashOrBankLedger(ApiTestCase):
	"""Tally users pick the Cash or Bank ledger itself, not a Mode of Payment."""

	def test_receipt_posts_to_the_ledger_chosen(self):
		with patch("frappe.db.get_value", return_value=ledger()):
			api.create_voucher("Receive", 100, account="Cash - TC", party_type="Customer", party="Cust")

		self.assertEqual(self.doc.paid_to, "Cash - TC")
		self.assertEqual(self.doc.paid_from, "Debtors - TC")
		self.assertIsNone(getattr(self.doc, "mode_of_payment", None))

	def test_payment_posts_from_the_ledger_chosen(self):
		with patch("frappe.db.get_value", return_value=ledger(account_type="Bank")):
			api.create_voucher(
				"Pay", 100, account="HDFC - TC", party_type="Supplier", party="Supp", reference_no="CHQ-1"
			)

		self.assertEqual(self.doc.paid_from, "HDFC - TC")
		self.assertEqual(self.doc.paid_to, "Debtors - TC")

	def test_contra_moves_money_between_the_two_ledgers_chosen(self):
		with patch("frappe.db.get_value", return_value=ledger()):
			api.create_voucher("Internal Transfer", 100, account_from="Cash - TC", account_to="Petty - TC")

		self.assertEqual((self.doc.paid_from, self.doc.paid_to), ("Cash - TC", "Petty - TC"))

	def test_a_ledger_that_is_not_cash_or_bank_is_refused(self):
		with (
			patch("frappe.db.get_value", return_value=ledger(account_type="Income Account")),
			self.assertRaises(frappe.ValidationError),
		):
			api.create_voucher("Pay", 100, account="Sales - TC", party_type="Supplier", party="Supp")

	def test_another_companys_ledger_is_refused(self):
		with (
			patch("frappe.db.get_value", return_value=ledger(company="Other Co")),
			self.assertRaises(frappe.ValidationError),
		):
			api.create_voucher("Pay", 100, account="Cash - OC", party_type="Supplier", party="Supp")

	def test_a_group_or_disabled_ledger_is_refused(self):
		for row in (ledger(is_group=1), ledger(disabled=1)):
			with patch("frappe.db.get_value", return_value=row), self.assertRaises(frappe.ValidationError):
				api.create_voucher("Pay", 100, account="Cash - TC", party_type="Supplier", party="Supp")

	def test_a_mode_of_payment_still_works(self):
		api.create_voucher("Pay", 100, mode_of_payment="Cash", party_type="Supplier", party="Supp")

		self.assertEqual(self.doc.paid_from, "Cash - TC")
		self.assertEqual(self.doc.mode_of_payment, "Cash")


class TestNarration(ApiTestCase):
	def test_payment_keeps_the_narration_typed(self):
		# Without custom_remarks ERPNext writes its own remarks over ours on save.
		api.create_voucher(
			"Pay", 100, mode_of_payment="Cash", party_type="Supplier", party="Supp", remarks="Rent for May"
		)

		self.assertEqual(self.doc.remarks, "Rent for May")
		self.assertEqual(self.doc.custom_remarks, 1)

	def test_payment_without_a_narration_lets_erpnext_write_one(self):
		api.create_voucher("Pay", 100, mode_of_payment="Cash", party_type="Supplier", party="Supp")

		self.assertIsNone(getattr(self.doc, "custom_remarks", None))


class TestLedgerBalance(UnitTestCase):
	def balance(self, may_read=True, **kwargs):
		def has_permission(doctype, *args, **kw):
			return may_read or doctype != "GL Entry"

		with (
			patch.object(api, "_get_company", return_value="Test Co"),
			patch("frappe.has_permission", side_effect=has_permission),
			patch("erpnext.accounts.utils.get_balance_on", return_value=-2500.0) as get_balance,
			patch("frappe.get_cached_value", return_value="Bank"),
		):
			result = api.get_ledger_balance(**kwargs)
		self.get_balance = get_balance
		return result

	def test_party_balance_for_that_company(self):
		self.assertEqual(self.balance(party_type="Customer", party="Cust"), {"balance": -2500.0})
		self.assertEqual(
			self.get_balance.call_args.kwargs,
			{"party_type": "Customer", "party": "Cust", "company": "Test Co"},
		)

	def test_account_balance_comes_with_its_type(self):
		self.assertEqual(self.balance(account="HDFC - TC"), {"balance": -2500.0, "account_type": "Bank"})

	def test_without_ledger_access_there_is_no_balance_and_no_error(self):
		self.assertEqual(self.balance(may_read=False, party_type="Customer", party="Cust"), {})
		# The type is still given: the dialog needs it to ask for a bank reference.
		self.assertEqual(self.balance(may_read=False, account="HDFC - TC"), {"account_type": "Bank"})

	def test_only_customers_and_suppliers(self):
		with self.assertRaises(frappe.ValidationError):
			self.balance(party_type="Employee", party="EMP-1")


class TestItemRate(UnitTestCase):
	def rate(self, details=None, error=None, voucher="sales", exists=True):
		with (
			patch.object(api, "_get_company", return_value="Test Co"),
			patch("frappe.has_permission", return_value=True),
			patch("frappe.db.exists", return_value=exists),
			patch("frappe.get_cached_value", return_value="INR"),
			patch("frappe.db.get_single_value", return_value="Standard Selling"),
			patch(
				"erpnext.stock.get_item_details.get_item_details",
				return_value=details,
				side_effect=error,
			) as get_details,
		):
			result = api.get_item_rate("ITEM-1", voucher, party="Cust")
		self.ctx = get_details.call_args.args[0] if get_details.call_args else None
		return result

	def test_no_rate_and_no_error_for_text_that_isnt_an_item_yet(self):
		# Asked for while the item is still being typed.
		self.assertEqual(self.rate(exists=False), {"rate": None})
		self.assertIsNone(self.ctx)

	def test_price_list_rate_when_no_rule_changes_it(self):
		self.assertEqual(self.rate({"rate": 0, "price_list_rate": 100}), {"rate": 100})

	def test_a_pricing_rule_rate_wins(self):
		self.assertEqual(self.rate({"rate": 90, "price_list_rate": 100}), {"rate": 90})

	def test_no_price_leaves_the_rate_to_the_user(self):
		self.assertEqual(self.rate({"rate": 0, "price_list_rate": 0}), {"rate": None})

	def test_an_unusable_item_gives_no_rate_rather_than_an_error(self):
		self.assertEqual(self.rate(error=frappe.ValidationError("Item disabled")), {"rate": None})

	def test_sales_asks_as_a_sales_invoice_for_the_customer(self):
		self.rate({"rate": 0, "price_list_rate": 1})
		self.assertEqual((self.ctx.doctype, self.ctx.customer), ("Sales Invoice", "Cust"))

	def test_purchase_asks_as_a_purchase_invoice_for_the_supplier(self):
		self.rate({"rate": 0, "price_list_rate": 1}, voucher="purchase")
		self.assertEqual((self.ctx.doctype, self.ctx.supplier), ("Purchase Invoice", "Cust"))

	def test_other_vouchers_are_refused(self):
		with self.assertRaises(frappe.ValidationError):
			self.rate(voucher="journal")


class TestVoucherDefaults(UnitTestCase):
	def test_company_currency_and_cash_ledger(self):
		with (
			patch.object(api, "_default_company", return_value="Test Co"),
			patch("frappe.get_cached_value", return_value=("Cash - TC", "INR")),
		):
			self.assertEqual(
				api.get_voucher_defaults(),
				{"company": "Test Co", "currency": "INR", "cash_account": "Cash - TC"},
			)

	def test_no_company_gives_nothing(self):
		with patch.object(api, "_default_company", return_value=None):
			self.assertEqual(api.get_voucher_defaults(), {})


class TestItemLines(ApiTestCase):
	"""Sales and Purchase take as many item lines as needed (Tally's item table)."""

	def test_every_filled_line_becomes_an_invoice_line(self):
		api.create_sales_voucher(
			"Cust",
			items=[
				{"item_code": "ITEM-1", "qty": 2, "rate": 100},
				{"item_code": "ITEM-2", "qty": "1.5", "rate": "40"},
				{"item_code": "", "qty": 1, "rate": 0},
			],
		)

		self.assertEqual(
			self.doc.items,
			[
				{"item_code": "ITEM-1", "qty": 2.0, "rate": 100.0},
				{"item_code": "ITEM-2", "qty": 1.5, "rate": 40.0},
			],
		)
		self.assertTrue(self.doc.submitted)

	def test_a_line_without_a_rate_is_refused(self):
		# It would otherwise post at zero without a word.
		with self.assertRaises(frappe.ValidationError):
			api.create_sales_voucher(
				"Cust",
				items=[
					{"item_code": "ITEM-1", "qty": 2, "rate": 100},
					{"item_code": "ITEM-2", "qty": 3, "rate": ""},
				],
			)

	def test_the_single_item_form_still_works(self):
		api.create_purchase_voucher("Supp", "ITEM-1", 3, 10)

		self.assertEqual(self.doc.items, [{"item_code": "ITEM-1", "qty": 3.0, "rate": 10.0}])

	def test_taxes_are_set_as_erpnexts_form_would(self):
		# Without this, a server-made invoice gets no GST even with a default template.
		api.create_sales_voucher("Cust", items=[{"item_code": "ITEM-1", "qty": 1, "rate": 5}])

		self.assertTrue(self.doc.missing_values_set)
		self.assertTrue(self.doc.taxes_set)

	def test_no_item_at_all_is_refused(self):
		with self.assertRaises(frappe.ValidationError):
			api.create_sales_voucher("Cust", items=[{"item_code": "", "qty": 1}])

	def test_a_line_with_no_qty_is_refused(self):
		with self.assertRaises(frappe.ValidationError):
			api.create_sales_voucher("Cust", items=[{"item_code": "ITEM-1", "qty": 0, "rate": 5}])


class TestItemPreview(UnitTestCase):
	def test_nothing_to_preview_without_a_party_or_an_item(self):
		self.assertEqual(api.preview_item_voucher("sales", None, [{"item_code": "I", "qty": 1}]), {})
		self.assertEqual(api.preview_item_voucher("sales", "Cust", []), {})

	def test_a_line_still_being_typed_is_left_out_without_a_message(self):
		# Item picked, qty not typed yet: no message box while typing.
		with patch.object(frappe, "throw") as throw:
			result = api.preview_item_voucher("sales", "Cust", [{"item_code": "I", "qty": ""}])
		self.assertEqual(result, {})
		throw.assert_not_called()

	def test_the_totals_and_tax_lines_erpnext_works_out(self):
		doc = FakeDoc()
		doc.net_total, doc.total_taxes_and_charges = 250, 45
		doc.grand_total, doc.rounded_total = 295, 295
		doc.taxes = [frappe._dict(description="GST @ 18", rate=18, tax_amount=45)]
		doc.calculate_taxes_and_totals = lambda: None

		with patch.object(api, "_build_item_voucher", return_value=doc):
			result = api.preview_item_voucher("sales", "Cust", [{"item_code": "I", "qty": 1, "rate": 1}])

		self.assertEqual(
			result,
			{
				"net_total": 250,
				"taxes": [{"description": "GST @ 18", "rate": 18, "amount": 45}],
				"total_taxes": 45,
				"grand_total": 295,
				"rounded_total": 295,
			},
		)

	def test_a_half_filled_voucher_gives_nothing_and_no_message_box(self):
		seen = {}

		def fail(*args, **kwargs):
			seen["muted"] = frappe.flags.mute_messages
			raise frappe.ValidationError("Item not found")

		frappe.flags.mute_messages = False
		with patch.object(api, "_build_item_voucher", side_effect=fail):
			result = api.preview_item_voucher("sales", "Cust", [{"item_code": "NOPE", "qty": 1}])

		self.assertEqual(result, {})
		self.assertTrue(seen["muted"], "ERPNext's messages are muted while previewing")
		self.assertFalse(frappe.flags.mute_messages, "and unmuted after")

	def test_only_sales_or_purchase(self):
		with self.assertRaises(frappe.ValidationError):
			api.preview_item_voucher("journal", "Cust", [{"item_code": "I", "qty": 1}])


class TestJournalLines(ApiTestCase):
	"""A Journal takes as many Dr and Cr lines as needed, as long as they balance."""

	def journal(self, lines, party_ledgers=()):
		with patch("frappe.get_all", return_value=list(party_ledgers)):
			return api.create_journal_voucher(lines=lines)

	def test_balanced_lines_post_as_they_are(self):
		result = self.journal(
			[
				{"account": "Rent - TC", "debit": 100},
				{"account": "Power - TC", "debit": "50"},
				{"account": "Cash - TC", "credit": 150},
				{"account": "", "debit": 0, "credit": 0},
			]
		)

		self.assertEqual(
			[
				(a["account"], a["debit_in_account_currency"], a["credit_in_account_currency"])
				for a in self.doc.accounts
			],
			[("Rent - TC", 100.0, 0.0), ("Power - TC", 50.0, 0.0), ("Cash - TC", 0.0, 150.0)],
		)
		self.assertEqual(result["amount"], 150.0)
		self.assertEqual(result["party"], "Rent - TC → Cash - TC (+1)")

	def test_lines_that_dont_balance_are_refused(self):
		with self.assertRaises(frappe.ValidationError):
			self.journal([{"account": "Rent - TC", "debit": 100}, {"account": "Cash - TC", "credit": 90}])

	def test_a_line_on_both_sides_or_neither_is_refused(self):
		for line in ({"account": "Rent - TC", "debit": 10, "credit": 10}, {"account": "Rent - TC"}):
			with self.subTest(line=line), self.assertRaises(frappe.ValidationError):
				self.journal([line, {"account": "Cash - TC", "credit": 10}])

	def test_one_line_alone_is_refused(self):
		with self.assertRaises(frappe.ValidationError):
			self.journal([{"account": "Rent - TC", "debit": 10}])

	def test_an_amount_without_an_account_is_refused(self):
		with self.assertRaises(frappe.ValidationError):
			self.journal([{"account": "", "debit": 10}, {"account": "Cash - TC", "credit": 10}])

	def test_a_party_ledger_is_refused(self):
		with self.assertRaises(frappe.ValidationError):
			self.journal(
				[{"account": "Debtors - TC", "debit": 10}, {"account": "Cash - TC", "credit": 10}],
				party_ledgers=["Debtors - TC"],
			)

	def test_the_one_debit_one_credit_form_still_works(self):
		with patch("frappe.get_all", return_value=[]):
			api.create_journal_voucher("Rent - TC", "Cash - TC", 100)

		self.assertEqual(len(self.doc.accounts), 2)


class TestBillWise(ApiTestCase):
	"""A Payment or Receipt can settle the party's bills (Tally's "Agst Ref")."""

	def test_bills_are_settled_and_the_rest_stays_as_an_advance(self):
		refs = [
			{"reference_doctype": "Sales Invoice", "reference_name": "SINV-1", "allocated_amount": 200},
			{"reference_doctype": "Sales Invoice", "reference_name": "SINV-2", "allocated_amount": 0},
		]
		api.create_voucher(
			"Receive", 300, mode_of_payment="Cash", party_type="Customer", party="C", references=refs
		)

		self.assertEqual(
			self.doc.references,
			[{"reference_doctype": "Sales Invoice", "reference_name": "SINV-1", "allocated_amount": 200.0}],
		)

	def test_bills_taking_more_than_the_amount_are_refused(self):
		refs = [{"reference_doctype": "Sales Invoice", "reference_name": "SINV-1", "allocated_amount": 400}]
		with self.assertRaises(frappe.ValidationError):
			api.create_voucher(
				"Receive", 300, mode_of_payment="Cash", party_type="Customer", party="C", references=refs
			)

	def test_only_invoices_and_journals_can_be_bills(self):
		refs = [{"reference_doctype": "Item", "reference_name": "ITEM-1", "allocated_amount": 5}]
		with self.assertRaises(frappe.ValidationError):
			api.create_voucher(
				"Pay", 10, mode_of_payment="Cash", party_type="Supplier", party="S", references=refs
			)

	def test_a_contra_takes_no_bills(self):
		refs = [{"reference_doctype": "Sales Invoice", "reference_name": "SINV-1", "allocated_amount": 5}]
		api.create_voucher(
			"Internal Transfer", 10, mode_of_payment_from="Cash", mode_of_payment_to="Bank", references=refs
		)

		self.assertEqual(self.doc.references, [])


class TestPendingBills(UnitTestCase):
	def bills(self, rows, allowed=True):
		seen = {}

		def outstanding(args):
			seen["args"] = args
			seen["muted"] = frappe.flags.mute_messages
			return rows

		with (
			patch.object(api, "_get_company", return_value="Test Co"),
			patch("frappe.has_permission", return_value=allowed),
			patch("erpnext.accounts.party.get_party_account", return_value="Debtors - TC"),
			patch(
				"erpnext.accounts.doctype.payment_entry.payment_entry.get_outstanding_reference_documents",
				side_effect=outstanding,
			),
		):
			result = api.get_pending_bills("Customer", "Cust")
		self.seen = seen
		return result

	def test_unpaid_bills_oldest_first(self):
		rows = [
			frappe._dict(
				voucher_type="Sales Invoice",
				voucher_no="SINV-2",
				posting_date="2026-11-02",
				outstanding_amount=50,
				invoice_amount=50,
			),
			frappe._dict(
				voucher_type="Sales Invoice",
				voucher_no="SINV-1",
				posting_date="2026-10-01",
				outstanding_amount=80,
				invoice_amount=100,
			),
			frappe._dict(
				voucher_type="Sales Invoice",
				voucher_no="CN-1",
				posting_date="2026-10-05",
				outstanding_amount=-20,
				invoice_amount=-20,
			),
			frappe._dict(
				voucher_type="Sales Order",
				voucher_no="SO-1",
				posting_date="2026-09-01",
				outstanding_amount=10,
				invoice_amount=10,
			),
		]

		bills = self.bills(rows)

		self.assertEqual([b["voucher_no"] for b in bills], ["SINV-1", "SINV-2"])
		self.assertEqual(bills[0]["outstanding_amount"], 80)
		self.assertEqual(self.seen["args"]["party_account"], "Debtors - TC")

	def test_erpnexts_no_bills_message_doesnt_pop_up(self):
		frappe.flags.mute_messages = False
		self.bills([])

		self.assertTrue(self.seen["muted"])
		self.assertFalse(frappe.flags.mute_messages)

	def test_nothing_for_someone_who_may_not_make_a_payment(self):
		self.assertEqual(self.bills([frappe._dict(voucher_no="X")], allowed=False), [])

	def test_only_customers_and_suppliers(self):
		with self.assertRaises(frappe.ValidationError):
			api.get_pending_bills("Employee", "E-1")


class TestRecentVouchers(UnitTestCase):
	def recent(self, kind, **kwargs):
		rows = [
			frappe._dict(
				name="ACC-PAY-1", posting_date="2026-11-30", party="Cust", paid_amount=300, remarks="Rent"
			)
		]
		with (
			patch.object(api, "_default_company", return_value="Test Co"),
			patch("frappe.get_list", return_value=rows) as get_list,
		):
			result = api.get_recent_vouchers(kind, **kwargs)
		self.get_list = get_list
		return result

	def test_latest_receipts_of_this_company(self):
		result = self.recent("receive")

		self.assertEqual(
			result,
			[
				{
					"doctype": "Payment Entry",
					"name": "ACC-PAY-1",
					"posting_date": "2026-11-30",
					"party": "Cust",
					"amount": 300.0,
					"remarks": "Rent",
				}
			],
		)
		args, kwargs = self.get_list.call_args
		self.assertEqual(args[0], "Payment Entry")
		self.assertEqual(kwargs["filters"], {"payment_type": "Receive", "docstatus": 1, "company": "Test Co"})
		self.assertEqual(kwargs["order_by"], "posting_date desc, creation desc")

	def test_no_more_than_fifty_at_a_time(self):
		self.recent("pay", start=-5, page_length=500)

		_, kwargs = self.get_list.call_args
		self.assertEqual((kwargs["start"], kwargs["page_length"]), (0, 50))

	def test_unknown_voucher_types_are_refused(self):
		with self.assertRaises(frappe.ValidationError):
			api.get_recent_vouchers("credit_note")
