import json
from pathlib import Path
from unittest.mock import patch

import frappe
from frappe.tests import UnitTestCase

from tally_setu import hooks
from tally_setu.patches import replace_desktop_icon_with_app_tile as swap

APP_DIR = Path(__file__).parent.parent


def load(*parts):
	return json.loads(APP_DIR.joinpath(*parts).read_text())


class TestDeskEntry(UnitTestCase):
	"""The tile on the Desk home screen and the sidebar it opens. The tile comes from the
	app's `add_to_apps_screen` hook, and the sidebar is a plain file Frappe syncs on
	migrate; these keep them pointing at each other and at the workspace, since a typo
	only shows up as a missing tile."""

	def test_the_app_declares_a_tile_that_opens_the_workspace(self):
		(tile,) = hooks.add_to_apps_screen
		workspace = load("tally_setu", "workspace", "tally_setu", "tally_setu.json")

		self.assertEqual(tile["name"], hooks.app_name)
		self.assertEqual(tile["title"], hooks.app_title)
		self.assertEqual(tile["route"], "/desk/" + workspace["name"].lower().replace(" ", "-"))

	def test_the_tiles_logo_is_a_file_the_app_ships(self):
		(tile,) = hooks.add_to_apps_screen
		prefix = f"/assets/{hooks.app_name}/"

		self.assertTrue(tile["logo"].startswith(prefix))
		self.assertTrue(APP_DIR.joinpath("public", tile["logo"][len(prefix) :]).is_file())

	def test_no_standard_icon_takes_the_name_the_tile_needs(self):
		# An icon's name is its label and must be unique: a shipped icon called
		# "Tally Setu" would stop Frappe making the app's tile, silently.
		for path in APP_DIR.glob("desktop_icon/*.json"):
			self.assertNotEqual(json.loads(path.read_text())["label"], hooks.app_title, path.name)

	def test_the_tile_swap_runs_after_models_sync(self):
		patches = (APP_DIR / "patches.txt").read_text()
		after_sync = patches.split("[post_model_sync]")[1]

		self.assertIn("tally_setu.patches.replace_desktop_icon_with_app_tile", after_sync)

	def test_sidebar_starts_at_the_workspace(self):
		sidebar = load("workspace_sidebar", "tally_setu.json")
		workspace = load("tally_setu", "workspace", "tally_setu", "tally_setu.json")

		first = sidebar["items"][0]
		self.assertEqual((first["type"], first["link_type"]), ("Link", "Workspace"))
		self.assertEqual(first["link_to"], workspace["name"])

	def test_sidebar_links_the_day_book(self):
		sidebar = load("workspace_sidebar", "tally_setu.json")
		report = load("tally_setu", "report", "day_book", "day_book.json")

		linked = {i["link_to"] for i in sidebar["items"] if i.get("link_type") == "Report"}
		self.assertIn(report["name"], linked)

	def test_sidebar_links_name_what_they_open(self):
		sidebar = load("workspace_sidebar", "tally_setu.json")

		for item in sidebar["items"]:
			if item["type"] == "Link":
				self.assertTrue(item.get("link_to"), item["label"])


class TestTileSwap(UnitTestCase):
	"""The patch that gives a site, which had Tally Setu before, its tile."""

	def run_patch(self, existing=None, tile_exists=False, highest=4):
		"""Run the patch against a pretend site; returns what it deleted and made."""
		made = []
		asked = []

		def get_value(doctype, filters, fields=None, as_dict=False):
			asked.append(fields)
			return existing

		def get_all(doctype, **kwargs):
			asked.append(kwargs.get("fields"))
			return [] if highest is None else [highest]

		class Doc:
			def __init__(self, values):
				made.append(values)

			def insert(self, **kwargs):
				return self

		with (
			patch("frappe.db.get_value", side_effect=get_value),
			patch("frappe.get_all", side_effect=get_all),
			patch("frappe.db.exists", return_value=tile_exists),
			patch("frappe.db.delete") as delete_rows,
			patch.object(frappe.cache, "delete_key"),
			patch("frappe.get_doc", side_effect=lambda values: Doc(values)),
		):
			swap.execute()
		self.asked = asked
		return delete_rows, made

	def test_no_query_is_an_sql_function_written_as_a_string(self):
		# Newer Frappe refuses "max(idx)" and the like in a select, which stopped this
		# patch on a customer's site. Both lookups the patch can make are checked.
		self.run_patch(existing=None)

		for fields in self.asked:
			for field in [fields] if isinstance(fields, str) else fields or []:
				self.assertNotIn("(", str(field), "an SQL function in a select")

	def test_a_site_with_the_old_icon_loses_it_and_gets_the_tile_in_its_place(self):
		old = frappe._dict(icon_type="Link", app="tally_setu", idx=11)

		delete_rows, made = self.run_patch(existing=old)

		self.assertIn(("Desktop Icon", {"name": "Tally Setu"}), [c.args for c in delete_rows.call_args_list])
		(tile,) = made
		self.assertEqual(
			(tile["icon_type"], tile["link_type"], tile["link_to"], tile["app"], tile["idx"]),
			("App", "Workspace Sidebar", "Tally Setu", "tally_setu", 11),
		)
		self.assertNotIn("link", tile)
		self.assertEqual(tile["logo_url"], "/assets/tally_setu/images/tally-setu.svg")

	def test_a_site_with_no_icon_gets_the_tile_after_the_others(self):
		delete_rows, made = self.run_patch(existing=None, highest=4)

		delete_rows.assert_not_called()
		self.assertEqual(made[0]["idx"], 5)

	def test_a_site_with_no_app_tiles_at_all_gets_the_first_position(self):
		_, made = self.run_patch(existing=None, highest=None)

		self.assertEqual(made[0]["idx"], 1)

	def test_a_site_that_already_has_the_tile_is_left_alone(self):
		old = frappe._dict(icon_type="App", app="tally_setu", idx=3)

		delete_rows, made = self.run_patch(existing=old, tile_exists=True)

		delete_rows.assert_not_called()
		self.assertEqual(made, [])
