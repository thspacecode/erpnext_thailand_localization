import frappe

from erpnext_thailand_localization.thai_wht.service import pnd_status


def execute():
	"""Preserve previous filing labels in the audit trail before deriving completion."""
	for doctype in ("PND3 Filing", "PND53 Filing"):
		for name in frappe.get_all(doctype, pluck="name"):
			doc = frappe.get_doc(doctype, name)
			if doc.filing_status in ("Prepared", "Filed", "Accepted", "Rejected"):
				doc.add_comment("Info", frappe._("Previous filing status: {0}").format(doc.filing_status))
			pnd_status.update_status(doc)
