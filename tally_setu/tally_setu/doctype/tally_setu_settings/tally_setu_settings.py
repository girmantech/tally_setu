import frappe
from frappe import _
from frappe.model.document import Document

from tally_setu.shortcuts import (
	ACTION_BY_LABEL,
	ACTIONS,
	display_key,
	effective_keys,
	get_errors,
	normalize_key,
)


class TallySetuSettings(Document):
	def onload(self):
		self.set_keys_in_use()

	def validate(self):
		self.ensure_one_row_per_action()
		for row in self.shortcuts:
			row.shortcut = normalize_key(row.shortcut)

		errors = get_errors(self)
		if errors:
			frappe.throw(errors, title=_("Invalid shortcuts"), as_list=True)

		self.set_keys_in_use()

	def on_update(self):
		# boot_session only runs on a cache miss, so without this every user
		# would keep the old keys until their boot cache happened to expire.
		frappe.cache.delete_key("bootinfo")

	def ensure_one_row_per_action(self):
		"""One row for each voucher, in ACTIONS order — rows can't be added or
		removed from the form, only edited."""
		first = {}
		for row in self.shortcuts:
			if row.action in ACTION_BY_LABEL:
				first.setdefault(row.action, row)

		self.set("shortcuts", [first[a["label"]] for a in ACTIONS if a["label"] in first])
		for action in ACTIONS:
			if action["label"] not in first:
				self.append("shortcuts", {"action": action["label"], "enabled": 1})

	def set_keys_in_use(self):
		"""Fill the read-only 'Key In Use' column with what the browser will actually bind."""
		keys = effective_keys(self)
		for row in self.shortcuts:
			action = ACTION_BY_LABEL.get(row.action)
			key = action and keys[action["action"]]
			row.effective_shortcut = display_key(key) if key else ""
