import json
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from frappe.tests import UnitTestCase

from tally_setu.shortcuts import (
	ACTIONS,
	DEFAULT_SCHEME,
	SCHEMES,
	effective_keys,
	ensure_one_row_per_action,
	get_errors,
	preview_user_settings,
	resolve_for_user,
	resolve_shortcuts,
	set_keys_in_use,
	user_for_record,
	user_layer_allowed,
)

APP_DIR = Path(__file__).parent.parent
DOCTYPE_DIR = APP_DIR / "tally_setu" / "doctype"


def rows_of(rows):
	return [
		SimpleNamespace(action=label, shortcut=override, enabled=enabled)
		for label, (override, enabled) in rows.items()
	]


def site(scheme=DEFAULT_SCHEME, allow=1, **rows):
	"""Fake Tally Setu Settings: rows maps a voucher label to (override, enabled)."""
	return SimpleNamespace(scheme=scheme, allow_user_shortcuts=allow, shortcuts=rows_of(rows))


def mine(scheme="", **rows):
	"""Fake Tally Setu User Shortcuts. A blank scheme means "the same as the site's"."""
	return SimpleNamespace(scheme=scheme, shortcuts=rows_of(rows))


def keys(resolved):
	return {s["action"]: s["key"] for s in resolved}


class TestLayers(UnitTestCase):
	def test_with_nothing_of_the_users_it_is_just_the_sites(self):
		self.assertEqual(effective_keys(site(), None), effective_keys(site()))
		self.assertEqual(effective_keys(site(), mine())["pay"], "f5")

	def test_the_users_override_beats_the_sites_override_and_scheme(self):
		keys_ = effective_keys(site(Payment=("F10", 1)), mine(Payment=("F2", 1)))

		self.assertEqual(keys_["pay"], "f2")
		self.assertEqual(keys_["receive"], "f6")

	def test_the_users_override_is_tidied_like_any_typed_key(self):
		self.assertEqual(effective_keys(site(), mine(Payment=(" Alt + R ", 1)))["pay"], "alt+r")

	def test_a_blank_user_scheme_follows_the_site_overrides_and_all(self):
		keys_ = effective_keys(site("Alt + Letter", Payment=("F10", 1)), mine(""))

		self.assertEqual(keys_["pay"], "f10")
		self.assertEqual(keys_["receive"], "alt+i")

	def test_a_user_scheme_replaces_the_sites_overrides_too(self):
		# Their whole base set, not a patch on the admin's.
		keys_ = effective_keys(site(Payment=("F10", 1)), mine("Alt + Letter"))

		self.assertEqual(keys_["pay"], "alt+o")
		self.assertEqual(keys_["receive"], "alt+i")

	def test_user_override_and_site_override_on_different_vouchers_combine(self):
		keys_ = effective_keys(site(Payment=("F10", 1)), mine(Receipt=("F2", 1)))

		self.assertEqual((keys_["pay"], keys_["receive"]), ("f10", "f2"))

	def test_a_voucher_the_user_switched_off_has_no_key_for_them_only(self):
		keys_ = effective_keys(site(), mine(Journal=("", 0)))

		self.assertIsNone(keys_["journal"])
		self.assertEqual(effective_keys(site())["journal"], "f7")

	def test_a_voucher_the_admin_switched_off_stays_off_whatever_the_user_sets(self):
		keys_ = effective_keys(site(Journal=("", 0)), mine(Journal=("F2", 1)))

		self.assertIsNone(keys_["journal"])

	def test_the_admin_switch_holds_against_a_user_scheme_too(self):
		self.assertIsNone(effective_keys(site(Journal=("", 0)), mine("Alt + Letter"))["journal"])

	def test_a_locked_site_ignores_the_users_choices(self):
		keys_ = effective_keys(site(allow=0, Payment=("F10", 1)), mine("Alt + Letter", Receipt=("F2", 1)))

		self.assertEqual(keys_, effective_keys(site(allow=0, Payment=("F10", 1))))

	def test_a_site_that_never_saved_the_lock_setting_allows_users(self):
		for value in (None, 1, "1"):
			self.assertTrue(user_layer_allowed(site(allow=value)), value)
		for value in (0, "0"):
			self.assertFalse(user_layer_allowed(site(allow=value)), value)
		self.assertTrue(user_layer_allowed(SimpleNamespace()))
		self.assertTrue(user_layer_allowed(None))

	def test_every_voucher_gets_an_answer(self):
		self.assertEqual(set(effective_keys(site(), mine())), {a["action"] for a in ACTIONS})

	def test_unknown_scheme_names_fall_back_instead_of_failing(self):
		self.assertEqual(effective_keys(site(), mine("Not A Scheme"))["pay"], "f5")


class TestUserValidation(UnitTestCase):
	def test_a_clean_user_layer_has_no_errors(self):
		self.assertEqual(get_errors(site(), mine("Alt + Letter", Payment=("F10", 1))), [])

	def test_the_users_key_cannot_clash_with_a_site_key_they_inherit(self):
		errors = get_errors(site(), mine(Payment=("F6", 1)))

		self.assertEqual(len(errors), 1)
		self.assertIn("Payment", errors[0])
		self.assertIn("Receipt", errors[0])

	def test_moving_the_other_voucher_too_clears_the_clash(self):
		self.assertEqual(get_errors(site(), mine(Payment=("F6", 1), Receipt=("F2", 1))), [])

	def test_the_users_keys_follow_the_same_rules_as_the_admins(self):
		for bad in ("o", "ctrl+s", "f12", "banana"):
			self.assertEqual(len(get_errors(site(), mine(Payment=(bad, 1)))), 1, bad)


class TestResolveForAUser(UnitTestCase):
	def test_gives_the_users_keys(self):
		resolved = keys(resolve_shortcuts(site(), mine(Payment=("F10", 1))))

		self.assertEqual(resolved["pay"], "f10")
		self.assertEqual(resolved["receive"], "f6")

	def test_leaves_out_what_is_switched_off_for_them(self):
		resolved = keys(resolve_shortcuts(site(), mine(Journal=("", 0))))

		self.assertNotIn("journal", resolved)

	def test_without_a_user_layer_it_is_unchanged(self):
		self.assertEqual(resolve_shortcuts(site(), None), resolve_shortcuts(site()))

	def test_a_clash_the_user_layer_caused_drops_the_user_layer(self):
		# The user picked F10 for Payment; later the admin gave Receipt F10 as well.
		# Binding both would open two dialogs on one key, so the user's choices go.
		changed_site = site(Receipt=("F10", 1))
		user = mine(Payment=("F10", 1))

		self.assertEqual(resolve_shortcuts(changed_site, user), resolve_shortcuts(changed_site))
		resolved = keys(resolve_shortcuts(changed_site, user))
		self.assertEqual(len(set(resolved.values())), len(resolved), "no two vouchers share a key")

	def test_resolve_for_user_reads_what_is_saved(self):
		with (
			patch("tally_setu.shortcuts.get_settings", return_value=site(Receipt=("F10", 1))),
			patch("tally_setu.shortcuts.get_user_settings", return_value=mine(Payment=("F2", 1))) as get_mine,
		):
			resolved = keys(resolve_for_user("a@example.com"))

		get_mine.assert_called_once_with("a@example.com")
		self.assertEqual((resolved["pay"], resolved["receive"]), ("f2", "f10"))

	def test_a_user_with_no_record_gets_the_sites_keys(self):
		with (
			patch("tally_setu.shortcuts.get_settings", return_value=site()),
			patch("tally_setu.shortcuts.get_user_settings", return_value=None),
		):
			self.assertEqual(keys(resolve_for_user("a@example.com"))["pay"], "f5")


class TestPreviewForAUser(UnitTestCase):
	def preview(self, site_settings, scheme="", **rows):
		form_rows = [
			{"action": label, "shortcut": override, "enabled": enabled}
			for label, (override, enabled) in rows.items()
		]
		with patch("tally_setu.shortcuts.get_settings", return_value=site_settings):
			return preview_user_settings(scheme, form_rows)

	def test_shows_the_keys_the_user_would_get_and_no_errors(self):
		preview = self.preview(site(), Payment=("F10", 1))

		self.assertEqual(preview["errors"], [])
		shown = {k["label"]: k["display"] for k in preview["keys"]}
		self.assertEqual((shown["Payment"], shown["Receipt"]), ("F10", "F6"))
		self.assertFalse(preview["locked"])
		self.assertEqual(preview["admin_off"], [])

	def test_reports_a_clash_with_a_site_key(self):
		self.assertEqual(len(self.preview(site(), Payment=("F6", 1))["errors"]), 1)

	def test_says_when_the_admin_has_locked_it(self):
		self.assertTrue(self.preview(site(allow=0))["locked"])

	def test_lists_what_the_admin_switched_off(self):
		preview = self.preview(site(Journal=("", 0), Sales=("", 0)))

		self.assertEqual(preview["admin_off"], ["Journal", "Sales"])

	def test_a_voucher_off_for_everyone_shows_no_key(self):
		shown = {k["label"]: k["key"] for k in self.preview(site(Journal=("", 0)))["keys"]}

		self.assertIsNone(shown["Journal"])


class FakeRecord(SimpleNamespace):
	"""Enough of a Document for the row helpers."""

	def __init__(self, rows):
		super().__init__(shortcuts=list(rows))

	def set(self, key, value):
		setattr(self, key, list(value))

	def append(self, table, row):
		self.shortcuts.append(SimpleNamespace(**row))


class TestRowHelpers(UnitTestCase):
	def test_makes_one_row_per_voucher_in_order(self):
		record = FakeRecord([])

		ensure_one_row_per_action(record)

		self.assertEqual([r.action for r in record.shortcuts], [a["label"] for a in ACTIONS])
		self.assertTrue(all(r.enabled == 1 for r in record.shortcuts))

	def test_drops_duplicates_and_unknown_rows_and_keeps_the_first_of_each(self):
		first = SimpleNamespace(action="Payment", shortcut="F10", enabled=1)
		record = FakeRecord(
			[
				first,
				SimpleNamespace(action="Payment", shortcut="F2", enabled=1),
				SimpleNamespace(action="Banana", shortcut="F3", enabled=1),
			]
		)

		ensure_one_row_per_action(record)

		self.assertEqual(len(record.shortcuts), len(ACTIONS))
		payment = [r for r in record.shortcuts if r.action == "Payment"]
		self.assertEqual(payment, [first])
		self.assertNotIn("Banana", [r.action for r in record.shortcuts])

	def test_fills_the_key_in_use_column(self):
		record = FakeRecord(rows_of({"Payment": ("", 1), "Journal": ("", 1)}))

		set_keys_in_use(record, {"pay": "alt+o", "journal": None})

		self.assertEqual([r.effective_shortcut for r in record.shortcuts], ["Alt+O", ""])


class TestWhoseRecordItIs(UnitTestCase):
	def test_a_normal_user_can_only_make_their_own(self):
		self.assertEqual(
			user_for_record("boss@example.com", "me@example.com", ["Desk User"]), "me@example.com"
		)

	def test_a_blank_user_means_the_person_making_it(self):
		self.assertEqual(user_for_record(None, "me@example.com", ["Desk User"]), "me@example.com")
		self.assertEqual(user_for_record("", "admin@example.com", ["System Manager"]), "admin@example.com")

	def test_a_system_manager_can_make_one_for_someone_else(self):
		self.assertEqual(
			user_for_record("other@example.com", "admin@example.com", ["Desk User", "System Manager"]),
			"other@example.com",
		)


class TestUserDocTypeMatchesCode(UnitTestCase):
	def load(self, name):
		return json.loads((DOCTYPE_DIR / name / f"{name}.json").read_text())

	def fields(self, name):
		return {f["fieldname"]: f for f in self.load(name)["fields"]}

	def test_scheme_options_are_blank_then_the_known_schemes(self):
		options = self.fields("tally_setu_user_shortcuts")["scheme"]["options"].split("\n")

		self.assertEqual(options, ["", *SCHEMES])

	def test_one_record_per_user_named_after_them(self):
		doctype = self.load("tally_setu_user_shortcuts")

		self.assertEqual(doctype["autoname"], "field:user")
		self.assertEqual(doctype["naming_rule"], "By fieldname")
		self.assertEqual(self.fields("tally_setu_user_shortcuts")["user"]["unique"], 1)
		self.assertEqual(self.fields("tally_setu_user_shortcuts")["user"]["default"], "__user")

	def test_it_uses_the_same_table_as_the_site_settings(self):
		mine_fields = self.fields("tally_setu_user_shortcuts")
		site_fields = self.fields("tally_setu_settings")

		self.assertEqual(mine_fields["shortcuts"]["options"], site_fields["shortcuts"]["options"])
		self.assertIn("key_hints", mine_fields)

	def test_a_user_can_reach_only_their_own_record(self):
		perms = {p["role"]: p for p in self.load("tally_setu_user_shortcuts")["permissions"]}

		self.assertEqual(set(perms), {"System Manager", "Desk User"})
		self.assertEqual(perms["Desk User"]["if_owner"], 1)
		self.assertNotIn("if_owner", perms["System Manager"])
		for ptype in ("read", "write", "create", "delete"):
			self.assertEqual(perms["Desk User"][ptype], 1, ptype)
		for ptype in ("share", "export", "report", "email", "print"):
			self.assertNotIn(ptype, perms["Desk User"], ptype)

	def test_the_site_settings_has_the_lock_and_it_defaults_to_allowing_users(self):
		lock = self.fields("tally_setu_settings")["allow_user_shortcuts"]

		self.assertEqual(lock["fieldtype"], "Check")
		self.assertEqual(lock["default"], "1")

	def test_the_lock_comes_before_the_table_it_describes(self):
		order = self.load("tally_setu_settings")["field_order"]

		self.assertLess(order.index("allow_user_shortcuts"), order.index("shortcuts"))
