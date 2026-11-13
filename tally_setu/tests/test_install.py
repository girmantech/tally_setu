from types import SimpleNamespace
from unittest.mock import patch

import frappe
from frappe.tests import UnitTestCase

from tally_setu import hooks, install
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


class TestTileOpensInSameTab(UnitTestCase):
	def run_fix(self, tile, app_name=None):
		with (
			patch("frappe.db.get_value", return_value=tile),
			patch("frappe.db.set_value") as set_value,
			patch.object(frappe.cache, "delete_key") as delete_key,
		):
			install.open_tile_in_same_tab(app_name)
		return set_value, delete_key

	def test_an_external_tile_is_pointed_at_the_sidebar(self):
		set_value, delete_key = self.run_fix(frappe._dict(name="Tally Setu", link_type="External"))

		set_value.assert_called_once()
		self.assertEqual(set_value.call_args.args[:2], ("Desktop Icon", "Tally Setu"))
		self.assertEqual(
			set_value.call_args.args[2],
			{"link_type": "Workspace Sidebar", "link_to": "Tally Setu", "link": ""},
		)
		self.assertEqual(delete_key.call_count, 2, "every user's icons and boot data are dropped")

	def test_a_tile_already_pointed_at_the_sidebar_is_left_alone(self):
		set_value, _ = self.run_fix(frappe._dict(name="Tally Setu", link_type="Workspace Sidebar"))

		set_value.assert_not_called()

	def test_a_site_with_no_tile_is_left_alone(self):
		set_value, _ = self.run_fix(None)

		set_value.assert_not_called()

	def test_installing_some_other_app_is_none_of_our_business(self):
		set_value, _ = self.run_fix(frappe._dict(name="Tally Setu", link_type="External"), "erpnext")

		set_value.assert_not_called()

	def test_it_runs_after_install_and_after_migrate(self):
		self.assertEqual(hooks.after_app_install, "tally_setu.install.open_tile_in_same_tab")
		self.assertIn("tally_setu.install.open_tile_in_same_tab", hooks.after_migrate)
		# and still makes the settings rows
		self.assertIn("tally_setu.install.ensure_settings_rows", hooks.after_migrate)
