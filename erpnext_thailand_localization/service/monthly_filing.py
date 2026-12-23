import frappe
from frappe import _


def validate_filing_details(doc):
	"""Keep the filing reference immutable after its first saved value."""
	field = "reference_no" if doc.doctype == "PP30 Filing" else "filing_reference"
	previous = doc.get_doc_before_save()
	if previous and previous.get(field) and previous.get(field) != doc.get(field):
		frappe.throw(_("Filing Reference No can only be set once."))
	if doc.filing_type == "Additional Filing":
		doc.filing_timeliness = None


def validate_filing_reference(doc):
	"""Require the RD reference before completing or paying a filing."""
	field = "reference_no" if doc.doctype == "PP30 Filing" else "filing_reference"
	if not (doc.get(field) or "").strip():
		frappe.throw(_("Enter Filing Reference No before continuing."))
