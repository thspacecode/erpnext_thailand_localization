import frappe


def execute():
	for doctype in ("PND3 Filing", "PND53 Filing"):
		for old_value, new_value in (("Normal", "Regular Filing"), ("Additional", "Additional Filing")):
			for name in frappe.get_all(doctype, filters={"filing_type": old_value}, pluck="name"):
				frappe.db.set_value(doctype, name, "filing_type", new_value, update_modified=False)
