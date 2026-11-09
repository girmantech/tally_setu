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
		super().__init__(name="X-0001", grand_total=0, items=[], accounts=[], party=None)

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
			self.assertEqual(frappe.allowed_http_methods_for_whitelisted_func[method], ["POST"])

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

	def test_blank_string_from_the_form_counts_as_no_reference(self):
		api.create_purchase_voucher("Supp", "ITEM-1", 1, 10, reference_no="")
		api.create_journal_voucher("Rent - TC", "Cash - TC", 100, reference_no="")

		self.assertFalse(getattr(self.doc, "bill_no", None))
		self.assertFalse(getattr(self.doc, "cheque_no", None))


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
		):
			boot.boot_session(bootinfo)

		resolve.assert_called_once_with("a@example.com")
		self.assertEqual(bootinfo.tally_setu, {"shortcuts": [{"action": "pay", "key": "f2"}]})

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
