import json
import re
from pathlib import Path
from types import SimpleNamespace

from frappe.tests import UnitTestCase

from tally_setu.shortcuts import (
	ACTIONS,
	DEFAULT_SCHEME,
	SCHEMES,
	display_key,
	effective_keys,
	get_errors,
	key_error,
	normalize_key,
	preview_settings,
	resolve_shortcuts,
)

APP_DIR = Path(__file__).parent.parent
DOCTYPE_DIR = APP_DIR / "tally_setu" / "doctype"

# The letters of Tally's own Gateway of Tally that this app implements: Create,
# Alter, Chart of Accounts, Vouchers, Day Book, Balance Sheet, Profit & Loss.
# (T, for Configure, is ours and lives in the Button Bar rather than the menu.)
TALLY_GATEWAY_LETTERS = {"c", "a", "h", "v", "k", "b", "p"}


def settings(scheme=DEFAULT_SCHEME, **rows):
	"""Fake Tally Setu Settings: rows maps a voucher label to (override, enabled)."""
	return SimpleNamespace(
		scheme=scheme,
		shortcuts=[
			SimpleNamespace(action=label, shortcut=override, enabled=enabled)
			for label, (override, enabled) in rows.items()
		],
	)


def keys(resolved):
	return {s["action"]: s["key"] for s in resolved}


class TestDefaults(UnitTestCase):
	def test_default_scheme_is_tally_windows_keys(self):
		self.assertEqual(
			keys(resolve_shortcuts(settings())),
			{
				"contra": "f4",
				"pay": "f5",
				"receive": "f6",
				"journal": "f7",
				"sales": "f8",
				"purchase": "f9",
				"gateway": "alt+g",
			},
		)

	def test_alt_letter_scheme(self):
		self.assertEqual(
			keys(resolve_shortcuts(settings("Alt + Letter"))),
			{
				"contra": "alt+c",
				"pay": "alt+o",
				"receive": "alt+i",
				"journal": "alt+j",
				"sales": "alt+s",
				"purchase": "alt+p",
				"gateway": "alt+g",
			},
		)

	def test_gateway_creates_nothing_so_needs_no_document_permission(self):
		gateway = next(s for s in resolve_shortcuts(settings()) if s["action"] == "gateway")

		self.assertIsNone(gateway["doctype"])

	def test_gateway_key_can_be_remapped_or_switched_off_like_any_other(self):
		self.assertEqual(effective_keys(settings(Gateway=("Alt+H", 1)))["gateway"], "alt+h")
		self.assertNotIn("gateway", keys(resolve_shortcuts(settings(Gateway=("", 0)))))

	def test_every_action_has_a_handler_in_the_bundle(self):
		js = (APP_DIR / "public" / "js" / "tally_setu.bundle.js").read_text()

		for action in ACTIONS:
			name = action["action"]
			self.assertRegex(js, rf"(\b{name}:|VOUCHER_HANDLERS\.{name}\b)", name)

	def test_no_settings_means_defaults(self):
		self.assertEqual(effective_keys(None)["pay"], "f5")

	def test_every_built_in_key_is_allowed_and_unique_within_its_scheme(self):
		for column in SCHEMES.values():
			built_in = [action[column] for action in ACTIONS]
			self.assertEqual(len(built_in), len(set(built_in)), column)
			for key in built_in:
				self.assertIsNone(key_error(key), key)

	def test_default_scheme_exists(self):
		self.assertIn(DEFAULT_SCHEME, SCHEMES)


class TestOverrides(UnitTestCase):
	def test_override_replaces_only_that_vouchers_key(self):
		resolved = keys(resolve_shortcuts(settings(Payment=("F10", 1))))

		self.assertEqual(resolved["pay"], "f10")
		self.assertEqual(resolved["receive"], "f6")

	def test_override_is_normalised(self):
		self.assertEqual(effective_keys(settings(Payment=(" Alt + R ", 1)))["pay"], "alt+r")

	def test_blank_override_falls_back_to_the_scheme(self):
		self.assertEqual(effective_keys(settings("Alt + Letter", Payment=("", 1)))["pay"], "alt+o")

	def test_disabled_voucher_gets_no_key(self):
		resolved = keys(resolve_shortcuts(settings(Journal=("", 0))))

		self.assertNotIn("journal", resolved)
		self.assertEqual(len(resolved), len(ACTIONS) - 1)


class TestKeyHandling(UnitTestCase):
	def test_normalize_key_uses_the_browsers_modifier_order(self):
		self.assertEqual(normalize_key("Ctrl + ALT + X"), "alt+ctrl+x")
		self.assertEqual(normalize_key("Shift+Alt+F5"), "alt+shift+f5")
		self.assertEqual(normalize_key("Option+O"), "alt+o")

	def test_normalize_key_leaves_nonsense_for_key_error_to_reject(self):
		self.assertEqual(normalize_key(None), "")
		self.assertEqual(normalize_key(""), "")
		self.assertEqual(normalize_key("Banana+X"), "banana+x")

	def test_valid_keys(self):
		for key in ("f2", "f5", "f10", "alt+o", "alt+9", "alt+shift+f5", "alt+shift+ctrl+q", "ctrl+f5"):
			self.assertIsNone(key_error(key), key)

	def test_invalid_keys(self):
		for key in ("", "o", "9", "ctrl+s", "shift+x", "alt+", "f13", "f0", "banana", "alt+ab", "enter"):
			self.assertIsNotNone(key_error(key), key)

	def test_reserved_keys(self):
		for key in ("f1", "f3", "f11", "f12", "alt+f4", "ctrl+f4"):
			self.assertIn("reserved", key_error(key), key)

	def test_display_key(self):
		self.assertEqual(display_key("alt+o"), "Alt+O")
		self.assertEqual(display_key("f5"), "F5")
		self.assertEqual(display_key("alt+shift+f5"), "Alt+Shift+F5")


class TestValidation(UnitTestCase):
	def test_defaults_have_no_errors(self):
		self.assertEqual(get_errors(settings()), [])

	def test_two_vouchers_cannot_share_a_key(self):
		errors = get_errors(settings(Payment=("F6", 1)))

		self.assertEqual(len(errors), 1)
		self.assertIn("Payment", errors[0])
		self.assertIn("Receipt", errors[0])

	def test_disabling_a_voucher_frees_its_key(self):
		self.assertEqual(get_errors(settings(Payment=("F6", 1), Receipt=("", 0))), [])

	def test_every_bad_key_is_reported(self):
		errors = get_errors(settings(Payment=("o", 1), Sales=("f11", 1)))

		self.assertEqual(len(errors), 2)

	def test_scheme_clash_with_an_override_is_caught(self):
		# Receipt's Alt+I scheme key vs Payment overridden to the same key
		self.assertEqual(len(get_errors(settings("Alt + Letter", Payment=("Alt+I", 1)))), 1)


class TestPreview(UnitTestCase):
	"""What the settings form shows while it is still being edited."""

	def rows(self, **rows):
		return [
			{"action": label, "shortcut": override, "enabled": enabled}
			for label, (override, enabled) in rows.items()
		]

	def test_clean_form_previews_defaults_with_no_errors(self):
		preview = preview_settings(DEFAULT_SCHEME, self.rows(Payment=("", 1)))

		self.assertEqual(preview["errors"], [])
		self.assertEqual(
			[(k["label"], k["key"], k["display"]) for k in preview["keys"]][:3],
			[("Contra", "f4", "F4"), ("Payment", "f5", "F5"), ("Receipt", "f6", "F6")],
		)

	def test_preview_reports_the_errors_a_save_would(self):
		preview = preview_settings(DEFAULT_SCHEME, self.rows(Payment=("F6", 1)))

		self.assertEqual(len(preview["errors"]), 1)
		self.assertIn("Receipt", preview["errors"][0])

	def test_disabled_voucher_previews_as_no_key(self):
		keys = {k["label"]: k for k in preview_settings(DEFAULT_SCHEME, self.rows(Journal=("", 0)))["keys"]}

		self.assertIsNone(keys["Journal"]["key"])
		self.assertIsNone(keys["Journal"]["display"])

	def test_form_values_arrive_as_loose_json_types(self):
		# The form sends enabled as 0/1 (or "0"/"1" after a round trip) and shortcut as null when blank.
		rows = [{"action": "Payment", "shortcut": None, "enabled": "0"}]

		keys = {k["label"]: k["key"] for k in preview_settings(DEFAULT_SCHEME, rows)["keys"]}

		self.assertIsNone(keys["Payment"])


class TestWorkspaceMatchesCode(UnitTestCase):
	"""The workspace is static HTML; workspace_live.js overwrites the key text
	marked up in it. Until that runs (or if boot data is missing) the HTML's own
	text is what shows, so it must say the default keys."""

	MARKER = re.compile(r"<b class='ts-key ts-for-(\w+)'>([^<]*)<")

	def markers(self):
		path = DOCTYPE_DIR.parent / "workspace" / "tally_setu" / "tally_setu.json"
		blocks = json.loads(json.loads(path.read_text())["content"])
		html = " ".join(b["data"]["text"] for b in blocks if b["type"] == "paragraph")

		return self.MARKER.findall(html)

	def test_every_marker_names_a_real_voucher_and_shows_its_default_key(self):
		defaults = {a["action"]: display_key(a["tally_key"]) for a in ACTIONS}

		markers = self.markers()
		self.assertTrue(markers)
		for action, text in markers:
			self.assertIn(action, defaults)
			self.assertEqual(text, defaults[action], action)

	def info_markers(self):
		path = DOCTYPE_DIR.parent / "workspace" / "tally_setu" / "tally_setu.json"
		raw = json.loads(path.read_text())["content"]
		html = " ".join(b["data"]["text"] for b in json.loads(raw) if b["type"] == "paragraph")
		return re.findall(r"<div class='ts-info ts-field-(\w+)'>([^<]*)</div>", html), html

	def test_company_details_are_markers_not_fixed_text(self):
		markers, html = self.info_markers()

		self.assertEqual(sorted(name for name, _ in markers), ["company", "date", "last_entry", "period"])
		# Until the server answers the page shows a dash; any real name here would be wrong on other sites.
		self.assertTrue(all(text == "—" for _, text in markers))
		self.assertNotIn("Ashoka", html)

	def test_every_marked_field_is_one_workspace_live_js_can_fill(self):
		js = (APP_DIR / "public" / "js" / "workspace_live.js").read_text()
		markers, _ = self.info_markers()

		for name, _ in markers:
			self.assertIn(f'case "{name}":', js)

	def test_button_bar_lists_every_voucher(self):
		in_button_bar = {action for action, _ in self.markers()}

		self.assertEqual(in_button_bar, {a["action"] for a in ACTIONS if a["doctype"]})


class TestGatewayMatchesWorkspace(UnitTestCase):
	"""gateway.js binds the letters; the workspace's center menu shows them in
	bold. Python and JS can't share the list, so keep them honest here."""

	def gateway_js(self):
		return (APP_DIR / "public" / "js" / "gateway.js").read_text()

	def menu_html(self):
		path = APP_DIR / "tally_setu" / "workspace" / "tally_setu" / "tally_setu.json"
		blocks = json.loads(json.loads(path.read_text())["content"])
		screen = next(
			b["data"]["text"] for b in blocks if b["type"] == "paragraph" and "Masters" in b["data"]["text"]
		)
		# Only the centre panel, not the top bar or the Button Bar on either side of it.
		return screen.split("<div class='ts-gw'>")[1].split("<div class='ts-gw-bar'>")[0]

	def test_menu_bolds_exactly_the_letters_that_are_bound(self):
		bound = set(re.findall(r'letter: "([a-z])"', self.gateway_js())) - {"t"}
		bold = {letter.lower() for letter in re.findall(r"<b>([A-Za-z])</b>", self.menu_html())}

		self.assertEqual(bound, bold)

	def test_letters_are_tallys_own(self):
		bound = set(re.findall(r'letter: "([a-z])"', self.gateway_js())) - {"t"}

		self.assertEqual(bound, TALLY_GATEWAY_LETTERS)

	def test_every_menu_entry_is_a_row_the_arrow_keys_can_reach(self):
		html = self.menu_html()

		anchors = re.findall(r"<a ([^>]*)>", html)
		self.assertTrue(anchors)
		for attrs in anchors:
			self.assertIn("ts-gw-item", attrs)

	def test_the_row_highlighted_first_exists(self):
		# gateway_menu.js starts on this row, the menu's first.
		js = (APP_DIR / "public" / "js" / "gateway_menu.js").read_text()
		default = re.search(r'DEFAULT_ROW = "\.(ts-go-[a-z-]+)"', js).group(1)

		self.assertIn(default, self.menu_html())
		self.assertLess(
			self.menu_html().index(default), self.menu_html().index("ts-gw-item ts-gateway ts-go-alter")
		)

	def test_the_card_styles_are_loaded_with_the_desk(self):
		hooks = (APP_DIR / "hooks.py").read_text()
		css = APP_DIR / "public" / "css" / "gateway.css"

		self.assertIn("/assets/tally_setu/css/gateway.css", hooks)
		self.assertIn(".ts-gw-selected", css.read_text())

	def test_clickable_rows_without_a_link_are_all_wired_up(self):
		wired = set(re.findall(r'id: "([a-z-]+)"', self.gateway_js()))
		in_menu = set(re.findall(r"ts-go-([a-z-]+)", self.menu_html()))

		self.assertTrue(in_menu)
		self.assertLessEqual(in_menu, wired)


class TestDocTypeMatchesCode(UnitTestCase):
	"""The settings DocType's Select options are plain text in JSON; these keep
	them from drifting away from ACTIONS / SCHEMES."""

	def load(self, name):
		path = DOCTYPE_DIR / name / f"{name}.json"
		return {f["fieldname"]: f for f in json.loads(path.read_text())["fields"]}

	def test_action_options_are_the_voucher_labels(self):
		options = self.load("tally_setu_shortcut")["action"]["options"].split("\n")

		self.assertEqual(options, [action["label"] for action in ACTIONS])

	def test_scheme_options_and_default(self):
		scheme = self.load("tally_setu_settings")["scheme"]

		self.assertEqual(scheme["options"].split("\n"), list(SCHEMES))
		self.assertEqual(scheme["default"], DEFAULT_SCHEME)
