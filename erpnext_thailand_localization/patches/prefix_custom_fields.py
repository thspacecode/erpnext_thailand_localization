import re

import frappe
from frappe.custom.doctype.custom_field.custom_field import rename_fieldname


def execute():
	"""Rename localization Custom Fields without losing their stored values."""
	fields = frappe.get_all(
		"Custom Field",
		filters={"module": ["in", ["Thai VAT", "Thai WHT", "ERPNext Thailand Localization"]]},
		fields=["name", "dt", "fieldname"],
	)
	for field in fields:
		if field.fieldname.startswith("custom_"):
			continue
		new_fieldname = f"custom_{field.fieldname}"
		rename_fieldname(field.name, new_fieldname)
		frappe.rename_doc("Custom Field", field.name, f"{field.dt}-{new_fieldname}", force=True)
		update_references(field.dt, field.fieldname, new_fieldname)
	frappe.clear_cache()


def update_references(doctype, old, new):
	"""Update field expressions in the localization's Custom Fields."""
	for name in frappe.get_all(
		"Custom Field",
		filters={"module": ["in", ["Thai VAT", "Thai WHT", "ERPNext Thailand Localization"]]},
		pluck="name",
	):
		field = frappe.get_doc("Custom Field", name)
		changed = False
		for prop in (
			"depends_on",
			"mandatory_depends_on",
			"read_only_depends_on",
			"fetch_from",
			"insert_after",
			"link_filters",
		):
			value = field.get(prop)
			if value and (field.dt == doctype or prop == "fetch_from"):
				replacement = re.sub(rf"\b{re.escape(old)}\b", new, value)
				if replacement != value:
					field.set(prop, replacement)
					changed = True
		if changed:
			field.save()
