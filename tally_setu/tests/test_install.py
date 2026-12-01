from types import SimpleNamespace
from unittest.mock import patch

from frappe.tests import UnitTestCase

from tally_setu import install
from tally_setu.shortcuts import ACTIONS


class FakeSettings(SimpleNamespace):
	def __init__(self, rows=None, allow=1):
		count = len(ACTIONS) if rows is None else rows
		super().__init__(shortcuts=[object()] * count, allow_user_shortcuts=allow, saved=False)

	def save(self, ignore_permissions=False):
		self.saved = True


class TestEnsureSettingsRows(UnitTestCase):
	def run_install(self, settings):
		with patch("frappe.get_doc", return_value=settings):
			install.ensure_settings_rows()
		return settings

	def test_a_complete_record_is_left_alone(self):
		self.assertFalse(self.run_install(FakeSettings()).saved)

	def test_missing_rows_are_made(self):
		self.assertTrue(self.run_install(FakeSettings(rows=0)).saved)

	def test_a_record_from_before_the_lock_existed_is_set_to_allow_users(self):
		settings = self.run_install(FakeSettings(allow=None))

		self.assertEqual(settings.allow_user_shortcuts, 1)
		self.assertTrue(settings.saved)

	def test_an_admin_who_locked_it_is_not_overridden(self):
		settings = self.run_install(FakeSettings(allow=0))

		self.assertEqual(settings.allow_user_shortcuts, 0)
		self.assertFalse(settings.saved)


class TestRemoveSidebar(UnitTestCase):
	def test_the_apps_sidebar_is_deleted(self):
		with (
			patch("frappe.db.table_exists", return_value=True),
			patch("frappe.get_all", return_value=["Tally Setu"]) as get_all,
			patch("frappe.delete_doc") as delete_doc,
		):
			install.remove_sidebar()

		self.assertEqual(get_all.call_args.kwargs["filters"], {"app": "tally_setu"})
		delete_doc.assert_called_once_with(
			"Workspace Sidebar", "Tally Setu", ignore_permissions=True, force=True
		)

	def test_nothing_to_do_where_frappe_has_no_sidebars(self):
		with (
			patch("frappe.db.table_exists", return_value=False),
			patch("frappe.get_all") as get_all,
		):
			install.remove_sidebar()

		get_all.assert_not_called()
