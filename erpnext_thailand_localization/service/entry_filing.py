import frappe


def get_filing_links():
	"""Map entry types to filing child tables and their link fields."""
	return {
		"Sales VAT Entry": [("PP30 Sales Entry", "vat_entry"), ("PP30 Adjustment", "source_name")],
		"Purchase VAT Entry": [("PP30 Purchase Entry", "vat_entry"), ("PP30 Adjustment", "source_name")],
		"Purchase WHT Entry": [
			("Thai PND 3 Filing Item", "purchase_withholding_tax_entry"),
			("Thai PND 53 Filing Item", "purchase_withholding_tax_entry"),
		],
	}


def set_entry_status(doc, method=None):
	"""Set the entry status from its current filing links."""
	doc.filing_status = get_entry_status(doc)


def get_entry_status(doc, excluded_filing=None):
	"""A link to any saved filing counts as filed, in any filing status."""
	if doc.doctype == "Purchase VAT Entry" and doc.non_deductible:
		return "Non-Deductible"
	for child, field in get_filing_links()[doc.doctype]:
		filters = {field: doc.name}
		if child == "PP30 Adjustment":
			filters["source_doctype"] = doc.doctype
		if excluded_filing:
			filters["parent"] = ["!=", excluded_filing]
		if frappe.db.exists(child, filters):
			return "Filed"
	return "Submitted"


def update_linked_entries(doc, method=None):
	"""Refresh current and removed entries when a filing changes or is deleted."""
	previous = doc.get_doc_before_save()
	for entry_type, links in get_filing_links().items():
		for child, field in links:
			if not any(df.options == child for df in doc.meta.get_table_fields()):
				continue
			names = set()
			for filing in (doc, previous):
				if filing:
					for df in filing.meta.get_table_fields():
						if df.options == child:
							names.update(
								row.get(field)
								for row in filing.get(df.fieldname)
								if child != "PP30 Adjustment" or row.source_doctype == entry_type
							)
			for name in names - {None, ""}:
				if not frappe.db.exists(entry_type, name):
					continue
				entry = frappe.get_doc(entry_type, name)
				status = get_entry_status(entry, doc.name if method == "on_trash" else None)
				if entry.filing_status != status:
					entry.db_set("filing_status", status, update_modified=False)


def backfill_entry_status():
	"""Set status for saved entries after the schema update."""
	for doctype in get_filing_links():
		for name in frappe.get_all(doctype, pluck="name"):
			doc = frappe.get_doc(doctype, name)
			frappe.db.set_value(doctype, name, "filing_status", get_entry_status(doc), update_modified=False)


def refresh_entry_status(doc, method=None):
	"""Keep status in sync with VAT actions that use db_set."""
	status = get_entry_status(doc)
	if doc.filing_status != status:
		doc.db_set("filing_status", status, update_modified=False)
