import re

from frappe.tests import UnitTestCase

from tally_setu.shortcuts import ACTIONS, resolve_shortcuts

# frappe.ui.keys.get_key() output: lowercase, modifiers ordered alt+shift+ctrl+<key>
CANONICAL_KEY = re.compile(r"^(alt\+)?(shift\+)?(ctrl\+)?([a-z0-9]|f([1-9]|1[0-2]))$")


class TestShortcuts(UnitTestCase):
	def test_defaults_are_tally_windows_keys(self):
		keys = {s["action"]: s["key"] for s in resolve_shortcuts()}

		self.assertEqual(
			keys,
			{
				"contra": "f4",
				"pay": "f5",
				"receive": "f6",
				"journal": "f7",
				"sales": "f8",
				"purchase": "f9",
			},
		)

	def test_every_key_is_in_the_spelling_the_browser_produces(self):
		for action in ACTIONS:
			for scheme in ("tally_key", "alt_key"):
				self.assertRegex(action[scheme], CANONICAL_KEY, f"{action['action']}.{scheme}")

	def test_no_two_actions_share_a_key_within_a_scheme(self):
		for scheme in ("tally_key", "alt_key"):
			keys = [action[scheme] for action in ACTIONS]
			self.assertEqual(len(keys), len(set(keys)), scheme)
