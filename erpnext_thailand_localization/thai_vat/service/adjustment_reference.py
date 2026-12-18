import frappe
from frappe import _


def validate_reference(journal):
	"""Require a readable reference pair and the same company when one is present."""
	doctype = journal.get("custom_adjustment_reference_doctype")
	name = journal.get("custom_adjustment_reference_document")
	if bool(doctype) != bool(name):
		frappe.throw(_("Set both Adjustment Reference DocType and Adjustment Reference Document."))
	if not doctype:
		return
	if frappe.get_meta(doctype).issingle or frappe.get_meta(doctype).istable:
		frappe.throw(_("Select a document type that supports document links."))
	reference = frappe.get_doc(doctype, name)
	reference.check_permission("read")
	if reference.meta.has_field("company") and reference.company != journal.company:
		frappe.throw(_("Adjustment reference must belong to the Journal Entry Company."))
