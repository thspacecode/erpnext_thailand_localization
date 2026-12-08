import frappe


def execute():
	"""Keep VAT settings while replacing default links with template lists."""
	update_field("custom_undue_value_added_tax_section", label="Value Added Tax")
	update_field("custom_undue_sales_value_added_tax_column", label="Sales")
	update_field("custom_undue_value_added_tax_column", label="Purchase")

	for direction in ("sales", "purchase"):
		title = direction.title()
		account = f"custom_{direction}_value_added_tax_account"
		templates = f"custom_{direction}_vat_templates"
		undue_account = f"custom_undue_{direction}_value_added_tax_account"
		undue_templates = f"custom_undue_{direction}_value_added_tax_templates"
		update_field(account, label=f"{title} VAT Account")
		if not frappe.db.exists("Custom Field", {"dt": "Company", "fieldname": templates}):
			frappe.get_doc(
				{
					"doctype": "Custom Field",
					"dt": "Company",
					"module": "Thai VAT",
					"fieldname": templates,
					"label": f"{title} VAT Tax Template",
					"fieldtype": "Table",
					"options": f"Undue {title} Value Added Tax Template",
					"insert_after": account,
				}
			).insert()
		update_field(undue_account, label=f"{title} Undue VAT Account", insert_after=templates)
		update_field(undue_templates, label=f"{title} Undue VAT Tax Template")
		remove_default_template(direction, undue_templates)

	update_field(
		"custom_combined_vat_filing_section", insert_after="custom_undue_purchase_value_added_tax_templates"
	)
	frappe.clear_cache(doctype="Company")


def update_field(fieldname, **values):
	"""Update app-owned Custom Fields through the Document API."""
	field = frappe.get_doc("Custom Field", f"Company-{fieldname}")
	field.update(values)
	field.save()


def remove_default_template(direction, templates):
	"""Preserve each old default in the undue template list before deleting its field."""
	fieldname = f"default_undue_{direction}_value_added_tax_template"
	name = frappe.db.exists("Custom Field", {"dt": "Company", "fieldname": fieldname})
	if not name:
		return
	for company_name in frappe.get_all("Company", pluck="name"):
		company = frappe.get_doc("Company", company_name)
		default = company.get(fieldname)
		if default and default not in {row.tax_template for row in company.get(templates) or []}:
			company.append(templates, {"tax_template": default})
			company.save()
	frappe.delete_doc("Custom Field", name)
