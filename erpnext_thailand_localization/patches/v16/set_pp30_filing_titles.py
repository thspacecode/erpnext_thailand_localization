import frappe


def execute():
	for values in frappe.get_all(
		"PP30 Filing",
		fields=[
			"name",
			"company",
			"branch_no",
			"tax_year",
			"tax_month",
			"filing_type",
			"additional_filing_number",
		],
	):
		doc = frappe.get_doc({"doctype": "PP30 Filing", **values})
		doc.set_filing_title()
		frappe.db.set_value("PP30 Filing", doc.name, "filing_title", doc.filing_title, update_modified=False)
