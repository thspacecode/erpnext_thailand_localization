import frappe


def execute():
	"""Add VAT checkboxes and separate them from the two-column settings."""
	add_field("custom_enable_vat", "Enable Value Added Tax", "Check", "custom_undue_value_added_tax_section")
	add_field("custom_vat_settings_section", "", "Section Break", "custom_enable_vat", hide_border=0)
	move_field("custom_undue_sales_value_added_tax_column", "custom_vat_settings_section")
	for direction in ("sales", "purchase"):
		fieldname = f"custom_enable_undue_{direction}_vat"
		add_field(
			fieldname,
			f"Enable Undue {direction.title()} VAT",
			"Check",
			f"custom_{direction}_vat_templates",
		)
		move_field(f"custom_undue_{direction}_value_added_tax_account", fieldname)
	for fieldname, hide_border in (
		("custom_undue_value_added_tax_section", 1),
		("custom_vat_settings_section", 0),
	):
		field = frappe.get_doc("Custom Field", f"Company-{fieldname}")
		field.hide_border = hide_border
		field.save()
	frappe.clear_cache(doctype="Company")


def add_field(fieldname, label, fieldtype, insert_after, **properties):
	"""Create an app-owned field only when it does not exist."""
	if not frappe.db.exists("Custom Field", {"dt": "Company", "fieldname": fieldname}):
		frappe.get_doc(
			{
				"doctype": "Custom Field",
				"dt": "Company",
				"module": "Thai VAT",
				"fieldname": fieldname,
				"label": label,
				"fieldtype": fieldtype,
				"insert_after": insert_after,
				**properties,
			}
		).insert()


def move_field(fieldname, insert_after):
	"""Keep existing field values while changing display order."""
	field = frappe.get_doc("Custom Field", f"Company-{fieldname}")
	field.insert_after = insert_after
	field.save()
