import frappe
from frappe import _


def pp30_address(doc):
	"""Require the selected tax address's detailed components for PP30 printing."""
	if not doc.get("company_tax_address"):
		frappe.throw(_("Select a Company Tax Address with a Detailed Thai Address before printing PP30."))
	address = frappe.get_doc("Address", doc.company_tax_address)
	address.check_permission("read")
	if not address.get("custom_detailed_thai_address"):
		frappe.throw(
			_("Set Detailed Thai Address on Company Tax Address {0} before printing PP30.").format(
				address.name
			)
		)
	detailed = frappe.get_doc("Detailed Thai Address", address.custom_detailed_thai_address)
	detailed.check_permission("read")
	return detailed
