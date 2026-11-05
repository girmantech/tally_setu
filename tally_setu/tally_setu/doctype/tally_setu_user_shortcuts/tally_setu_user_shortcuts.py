import frappe
from frappe import _
from frappe.model.document import Document

from tally_setu.shortcuts import (
	effective_keys,
	ensure_one_row_per_action,
	get_errors,
	get_settings,
	normalize_key,
	set_keys_in_use,
	user_for_record,
)


class TallySetuUserShortcuts(Document):
	"""One person's own shortcut choices, on top of the site's (Tally Setu Settings).
	The record is named after the user, so there is at most one each."""

	def before_naming(self):
		# Naming reads `user`, so fix who this is before it does: someone without
		# System Manager can only ever make a record for themselves.
		self.user = user_for_record(self.user, frappe.session.user, frappe.get_roles())

	def onload(self):
		set_keys_in_use(self, effective_keys(get_settings(), self))

	def validate(self):
		ensure_one_row_per_action(self)
		for row in self.shortcuts:
			row.shortcut = normalize_key(row.shortcut)

		site = get_settings()
		errors = get_errors(site, self)
		if errors:
			frappe.throw(errors, title=_("Invalid shortcuts"), as_list=True)

		set_keys_in_use(self, effective_keys(site, self))

	def on_update(self):
		self.clear_boot_cache()

	def on_trash(self):
		self.clear_boot_cache()

	def clear_boot_cache(self):
		# boot_session only runs on a cache miss, so this person would keep their
		# old keys until their boot cache happened to expire.
		frappe.cache.hdel("bootinfo", self.user)
