import frappe
from frappe import _
from frappe.model.document import Document

from tally_setu.shortcuts import (
	effective_keys,
	ensure_one_row_per_action,
	get_errors,
	normalize_key,
	set_keys_in_use,
)


class TallySetuSettings(Document):
	def onload(self):
		set_keys_in_use(self, effective_keys(self))

	def validate(self):
		ensure_one_row_per_action(self)
		for row in self.shortcuts:
			row.shortcut = normalize_key(row.shortcut)

		errors = get_errors(self)
		if errors:
			frappe.throw(errors, title=_("Invalid shortcuts"), as_list=True)

		set_keys_in_use(self, effective_keys(self))

	def on_update(self):
		# boot_session only runs on a cache miss, so without this every user
		# would keep the old keys until their boot cache happened to expire.
		frappe.cache.delete_key("bootinfo")
