import frappe


def execute():
	frappe.delete_doc("Print Format", "PP30 Summary", ignore_missing=True)
