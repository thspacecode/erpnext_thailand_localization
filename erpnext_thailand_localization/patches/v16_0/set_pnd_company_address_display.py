import frappe


def execute():
	for doctype in ("PND3 Filing", "PND53 Filing"):
		for name in frappe.get_all(doctype, pluck="name"):
			doc = frappe.get_doc(doctype, name)
			address = ", ".join(
				str(doc.get(field))
				for field in (
					"company_address_line1",
					"company_address_line2",
					"company_subdistrict",
					"company_province",
					"company_postal_code",
				)
				if doc.get(field)
			)
			frappe.db.set_value(doctype, name, "company_address_display", address, update_modified=False)
