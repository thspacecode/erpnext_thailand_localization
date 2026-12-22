import frappe


def execute():
	"""Remove the unused Supplier title customization without changing filing snapshots."""
	if frappe.db.exists("Custom Field", "Supplier-custom_thai_recipient_title"):
		frappe.delete_doc("Custom Field", "Supplier-custom_thai_recipient_title")
