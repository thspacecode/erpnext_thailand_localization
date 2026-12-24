import frappe
from frappe import _


def sync_detailed_thai_address(doc, method=None):
	if not doc.get("custom_managed_by_detailed_thai_address"):
		return

	if not doc.get("custom_detailed_thai_address"):
		frappe.throw(_("Detailed Thai Address is required for a managed Address."))

	source = frappe.get_doc("Detailed Thai Address", doc.custom_detailed_thai_address)
	if (
		doc.is_new()
		or doc.has_value_changed("custom_detailed_thai_address")
		or doc.has_value_changed("custom_managed_by_detailed_thai_address")
	):
		source.check_permission("read")
	doc.update(source.get_address_values())


@frappe.whitelist()
def get_address_values(name: str):
	source = frappe.get_doc("Detailed Thai Address", name)
	source.check_permission("read")
	return source.get_address_values()
