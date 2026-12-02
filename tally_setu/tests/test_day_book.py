import json
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import frappe
from frappe.tests import UnitTestCase

from tally_setu import boot
from tally_setu.patches import remove_old_day_book
from tally_setu.tally_setu.report.tally_day_book.tally_day_book import (
	build_rows,
	execute,
	get_columns,
	validate_filters,
)

APP_DIR = Path(__file__).parent.parent
REPORT_DIR = APP_DIR / "tally_setu" / "report" / "tally_day_book"


def line(
	voucher_type, voucher_no, account, debit=0, credit=0, party=None, party_type=None, date="2026-10-23"
):
	return frappe._dict(
		posting_date=date,
		voucher_type=voucher_type,
		voucher_no=voucher_no,
		account=account,
		party_type=party_type,
		party=party,
		debit=debit,
		credit=credit,
	)


NAMES = {("Supplier", "SUP-1"): "Abc Supplier", ("Customer", "CUST-1"): "Abc Customer"}


class TestVoucherLines(UnitTestCase):
	"""One line per voucher, the way the screenshot of Tally's Day Book shows it."""

	def rows(self, *entries):
		return build_rows(list(entries), NAMES)

	def test_purchase_shows_the_supplier_with_the_amount_on_the_credit_side(self):
		(row,) = self.rows(
			line("Purchase Invoice", "PINV-1", "Stock Received But Not Billed", debit=100),
			line("Purchase Invoice", "PINV-1", "GST Input", debit=18),
			line("Purchase Invoice", "PINV-1", "Creditors", credit=118, party="SUP-1", party_type="Supplier"),
		)

		self.assertEqual(
			row,
			{
				"posting_date": "2026-10-23",
				"particulars": "Abc Supplier",
				"voucher_type": "Purchase Invoice",
				"voucher_no": "PINV-1",
				"debit": 0,
				"credit": 118,
			},
		)

	def test_sale_shows_the_customer_on_the_debit_side(self):
		(row,) = self.rows(
			line("Sales Invoice", "SINV-1", "Debtors", debit=118, party="CUST-1", party_type="Customer"),
			line("Sales Invoice", "SINV-1", "Sales", credit=100),
			line("Sales Invoice", "SINV-1", "GST Output", credit=18),
		)

		self.assertEqual((row["particulars"], row["debit"], row["credit"]), ("Abc Customer", 118, 0))

	def test_receipt_and_payment_follow_the_party_not_the_bank(self):
		receipt, payment = self.rows(
			line("Payment Entry", "PE-1", "Cash", debit=50),
			line("Payment Entry", "PE-1", "Debtors", credit=50, party="CUST-1", party_type="Customer"),
			line("Payment Entry", "PE-2", "Creditors", debit=70, party="SUP-1", party_type="Supplier"),
			line("Payment Entry", "PE-2", "Cash", credit=70),
		)

		self.assertEqual(
			(receipt["particulars"], receipt["debit"], receipt["credit"]), ("Abc Customer", 0, 50)
		)
		self.assertEqual(
			(payment["particulars"], payment["debit"], payment["credit"]), ("Abc Supplier", 70, 0)
		)

	def test_contra_without_a_party_shows_the_account_debited(self):
		(row,) = self.rows(
			line("Payment Entry", "PE-3", "Bank", debit=500),
			line("Payment Entry", "PE-3", "Cash", credit=500),
		)

		self.assertEqual((row["particulars"], row["debit"], row["credit"]), ("Bank", 500, 0))

	def test_journal_with_several_debits_says_as_per_details(self):
		(row,) = self.rows(
			line("Journal Entry", "JV-1", "Rent", debit=60),
			line("Journal Entry", "JV-1", "Electricity", debit=40),
			line("Journal Entry", "JV-1", "Cash", credit=100),
		)

		self.assertEqual(row["particulars"], "Rent (as per details)")
		self.assertEqual((row["debit"], row["credit"]), (100, 0))

	def test_a_party_with_no_known_name_shows_its_id(self):
		(row,) = build_rows(
			[line("Sales Invoice", "S-9", "Debtors", debit=5, party="CUST-9", party_type="Customer")], {}
		)

		self.assertEqual(row["particulars"], "CUST-9")

	def test_vouchers_stay_in_posting_order_one_row_each(self):
		rows = self.rows(
			line(
				"Sales Invoice",
				"A",
				"Debtors",
				debit=1,
				party="CUST-1",
				party_type="Customer",
				date="2026-10-22",
			),
			line("Sales Invoice", "A", "Sales", credit=1, date="2026-10-22"),
			line("Journal Entry", "B", "Rent", debit=2, date="2026-10-23"),
			line("Journal Entry", "B", "Cash", credit=2, date="2026-10-23"),
		)

		self.assertEqual([r["voucher_no"] for r in rows], ["A", "B"])
		self.assertEqual([r["posting_date"] for r in rows], ["2026-10-22", "2026-10-23"])

	def test_no_entries_no_rows(self):
		self.assertEqual(build_rows([], {}), [])


class TestReportShape(UnitTestCase):
	def test_columns_are_tallys_in_tallys_order(self):
		columns = get_columns()

		self.assertEqual(
			[c["label"] for c in columns], ["Date", "Particulars", "Vch Type", "Vch No.", "Debit", "Credit"]
		)
		self.assertEqual(
			[c["fieldname"] for c in columns],
			["posting_date", "particulars", "voucher_type", "voucher_no", "debit", "credit"],
		)

	def test_voucher_number_links_to_its_voucher(self):
		voucher_no = next(c for c in get_columns() if c["fieldname"] == "voucher_no")

		self.assertEqual((voucher_no["fieldtype"], voucher_no["options"]), ("Dynamic Link", "voucher_type"))

	def test_every_row_key_is_a_column(self):
		(row,) = build_rows([line("Journal Entry", "J", "Cash", debit=1)], {})

		self.assertEqual(set(row), {c["fieldname"] for c in get_columns()})

	def test_filters_are_checked(self):
		for bad in (
			{},
			{"company": "X"},
			{"company": "X", "from_date": "2026-10-02", "to_date": "2026-10-01"},
		):
			with self.assertRaises(frappe.ValidationError):
				validate_filters(frappe._dict(bad))

		validate_filters(frappe._dict(company="X", from_date="2026-10-01", to_date="2026-10-01"))

	def test_execute_asks_for_a_company_first(self):
		with self.assertRaises(frappe.ValidationError):
			execute({"from_date": "2026-10-01", "to_date": "2026-10-01"})


class TestReportFiles(UnitTestCase):
	def test_definition(self):
		report = json.loads((REPORT_DIR / "tally_day_book.json").read_text())

		self.assertEqual((report["report_type"], report["ref_doctype"]), ("Script Report", "GL Entry"))
		# Not "Day Book": ERPNext 16.60 and later have a report of that name.
		self.assertEqual(
			(report["is_standard"], report["name"], report["report_name"], report["module"]),
			("Yes", "Tally Day Book", "Tally Day Book", "Tally Setu"),
		)
		self.assertEqual(report["add_total_row"], 1)
		self.assertIn("Accounts User", [r["role"] for r in report["roles"]])

	def test_the_filters_script_is_named_for_the_report(self):
		self.assertIn(
			'frappe.query_reports["Tally Day Book"]', (REPORT_DIR / "tally_day_book.js").read_text()
		)

	def test_it_hands_over_to_erpnexts_day_book_where_there_is_one(self):
		script = (REPORT_DIR / "tally_day_book.js").read_text()

		self.assertIn("frappe.boot.tally_setu?.day_book", script)
		self.assertIn("frappe.route_flags.replace_route = true", script)

	def test_k_on_the_gateway_opens_it(self):
		gateway = (APP_DIR / "public" / "js" / "gateway.js").read_text()
		workspace = (APP_DIR / "tally_setu" / "workspace" / "tally_setu" / "tally_setu.json").read_text()

		# Whichever Day Book the server chose: ERPNext's or Tally Setu's.
		self.assertIn('id: "day-book"', gateway)
		self.assertIn('frappe.boot.tally_setu?.day_book || "Tally Day Book"', gateway)
		# The menu row goes the same way, not to a fixed report.
		self.assertIn("<a class='ts-gw-item ts-gateway ts-go-day-book'>Day Boo<b>K</b></a>", workspace)
		self.assertNotIn("query-report/Day Book", workspace)

	def test_fixed_links_open_tally_setus_report(self):
		# Links saved in files can't tell the ERPNext version apart; they open "Tally
		# Day Book", which hands over to ERPNext's where there is one.
		workspace = json.loads(
			(APP_DIR / "tally_setu" / "workspace" / "tally_setu" / "tally_setu.json").read_text()
		)
		step = json.loads(
			(
				APP_DIR / "tally_setu" / "onboarding_step" / "view_your_day_book" / "view_your_day_book.json"
			).read_text()
		)
		reports = {link["link_to"] for link in workspace["links"] if link.get("link_type") == "Report"}

		self.assertIn("Tally Day Book", reports)
		self.assertNotIn("Day Book", reports)
		self.assertEqual(step["reference_report"], "Tally Day Book")


class TestWhichDayBook(UnitTestCase):
	"""ERPNext 16.60 and later have a Day Book of their own; earlier ones get Tally Setu's."""

	def choose(self, found):
		with patch("frappe.db.get_value", return_value=found) as get_value:
			chosen = boot.day_book_report()
		return chosen, get_value.call_args.args[1]

	def test_erpnexts_where_it_has_one(self):
		chosen, filters = self.choose("Day Book")

		self.assertEqual(chosen, "Day Book")
		# Only ERPNext's: a standard Accounts report, switched on. An old record of Tally
		# Setu's own (module Tally Setu) doesn't count.
		self.assertEqual(
			filters, {"name": "Day Book", "module": "Accounts", "is_standard": "Yes", "disabled": 0}
		)

	def test_tally_setus_on_earlier_erpnext(self):
		self.assertEqual(self.choose(None)[0], "Tally Day Book")

	def test_sent_to_the_browser_at_login(self):
		bootinfo = SimpleNamespace()
		with (
			patch("frappe.session", SimpleNamespace(user="someone@example.com")),
			patch.object(boot, "resolve_for_user", return_value=[]),
			patch.object(boot, "day_book_report", return_value="Day Book"),
		):
			boot.boot_session(bootinfo)

		self.assertEqual(bootinfo.tally_setu["day_book"], "Day Book")


class TestOldDayBookPatch(UnitTestCase):
	def run_patch(self, module):
		with (
			patch("frappe.db.get_value", return_value=module),
			patch("frappe.db.delete") as delete,
		):
			remove_old_day_book.execute()
		return delete

	def test_tally_setus_old_record_goes(self):
		delete = self.run_patch("Tally Setu")

		deleted = [c.args[0] for c in delete.call_args_list]
		self.assertEqual(deleted, ["Has Role", "Report Column", "Report Filter", "Custom Role", "Report"])
		self.assertEqual(delete.call_args_list[-1].args[1], {"name": "Day Book"})

	def test_erpnexts_day_book_stays(self):
		self.run_patch("Accounts").assert_not_called()

	def test_nothing_to_do_on_a_fresh_site(self):
		self.run_patch(None).assert_not_called()
