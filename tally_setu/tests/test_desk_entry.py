import json
from pathlib import Path

from frappe.tests import UnitTestCase

APP_DIR = Path(__file__).parent.parent


def load(*parts):
	return json.loads(APP_DIR.joinpath(*parts).read_text())


class TestDeskEntry(UnitTestCase):
	"""The icon on the Desk home screen and the sidebar it opens are plain files
	Frappe syncs on migrate; these keep them pointing at each other and at the
	workspace, since a typo only shows up as a missing icon."""

	def test_desktop_icon_opens_the_apps_sidebar(self):
		icon = load("desktop_icon", "tally_setu.json")
		sidebar = load("workspace_sidebar", "tally_setu.json")

		self.assertEqual(icon["link_type"], "Workspace Sidebar")
		self.assertEqual(icon["link_to"], sidebar["name"])
		self.assertEqual(icon["app"], "tally_setu")
		self.assertEqual(icon["standard"], 1)
		self.assertEqual(icon["hidden"], 0)
		self.assertFalse(icon["parent_icon"], "a top-level icon, not tucked inside a folder")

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
