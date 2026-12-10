import frappe


def execute():
	"""Keep existing BMU conversion rows while transferring their schema ownership."""
	if frappe.db.exists("DocType", "Payment Entry VAT Conversion"):
		frappe.db.set_value("DocType", "Payment Entry VAT Conversion", "module", "Thai VAT")
	if frappe.db.exists("Custom Field", "Payment Entry-custom_vat_conversions"):
		frappe.db.set_value("Custom Field", "Payment Entry-custom_vat_conversions", "module", "Thai VAT")
