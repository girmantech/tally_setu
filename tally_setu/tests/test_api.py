from types import SimpleNamespace
from unittest.mock import patch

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
