import frappe


def execute():
	for name in ("PP30 Purchase VAT Report", "PP30 Sales VAT Report"):
		if frappe.db.exists("Print Format", name):
			frappe.delete_doc("Print Format", name)
