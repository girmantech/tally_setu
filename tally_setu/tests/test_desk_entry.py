import json
from pathlib import Path

from frappe.tests import UnitTestCase

from tally_setu import hooks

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

	def test_sidebar_starts_at_the_workspace(self):
		sidebar = load("workspace_sidebar", "tally_setu.json")
		workspace = load("tally_setu", "workspace", "tally_setu", "tally_setu.json")

		first = sidebar["items"][0]
		self.assertEqual((first["type"], first["link_type"]), ("Link", "Workspace"))
		self.assertEqual(first["link_to"], workspace["name"])

	def test_sidebar_links_the_day_book(self):
		sidebar = load("workspace_sidebar", "tally_setu.json")
		report = load("tally_setu", "report", "tally_day_book", "tally_day_book.json")

		linked = {i["link_to"] for i in sidebar["items"] if i.get("link_type") == "Report"}
		self.assertIn(report["name"], linked)

	def test_sidebar_links_name_what_they_open(self):
		sidebar = load("workspace_sidebar", "tally_setu.json")

		for item in sidebar["items"]:
			if item["type"] == "Link":
				self.assertTrue(item.get("link_to"), item["label"])
