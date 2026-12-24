import json

import frappe
from frappe import _


def pp30_address(doc):
	"""Require the selected tax address's detailed components for PP30 printing."""
	if doc.get("filing_type") == "Additional Filing":
		from erpnext_thailand_localization.thai_vat.doctype.pp30_filing.additional_form import (
			calculate_additional_form,
		)

		calculate_additional_form(doc, require_complete=True)
	if doc.get("combined_filing"):
		frappe.throw(_("Official combined PP30 printing is not supported."))
	if doc.get("docstatus") == 1:
		branch = next(
			(row for row in doc.get("branches") or [] if row.company_tax_address == doc.company_tax_address),
			None,
		)
		if branch and branch.address_snapshot:
			return frappe._dict(json.loads(branch.address_snapshot))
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
