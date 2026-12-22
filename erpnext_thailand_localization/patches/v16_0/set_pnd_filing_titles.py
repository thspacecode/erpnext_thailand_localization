import frappe


def execute():
	for doctype in ("PND3 Filing", "PND53 Filing"):
		for name in frappe.get_all(doctype, pluck="name"):
			doc = frappe.get_doc(doctype, name)
			doc.set_filing_title()
			frappe.db.set_value(doctype, name, "filing_title", doc.filing_title, update_modified=False)
