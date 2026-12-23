import frappe
from frappe import _


@frappe.whitelist()
def get_filings(doctype: str, name: str) -> list[dict]:
	"""List every readable PP30 that selects this saved VAT Entry, in any status."""
	if doctype not in ("Sales VAT Entry", "Purchase VAT Entry"):
		frappe.throw(_("Select a Sales VAT Entry or Purchase VAT Entry."))
	entry = frappe.get_doc(doctype, name)
	entry.check_permission("read")
	if not frappe.has_permission("PP30 Filing", "read"):
		return []
	table = "sales_entries" if doctype == "Sales VAT Entry" else "purchase_entries"
	filings = {}
	queries = [({f"{table}.vat_entry": name}, "File")]
	for adjustment_table in ("sales_vat_adjustment", "purchase_vat_adjustment"):
		for action in ("Add", "Remove"):
			queries.append(
				(
					{
						f"{adjustment_table}.source_doctype": doctype,
						f"{adjustment_table}.source_name": name,
						f"{adjustment_table}.action": f"{action} {'Sales' if doctype == 'Sales VAT Entry' else 'Purchase'} VAT",
					},
					action,
				)
			)
	for filters, action in queries:
		rows = frappe.qb.get_query(
			"PP30 Filing",
			fields=[
				"name",
				"filing_title",
				"tax_month",
				"tax_year",
				"filing_type",
				"additional_filing_number",
			],
			filters=filters,
			distinct=True,
			ignore_permissions=False,
		).run(as_dict=True)
		for row in rows:
			if row.name not in filings:
				row.actions = []
				filings[row.name] = row
			if action not in filings[row.name].actions:
				filings[row.name].actions.append(action)
	return sorted(
		filings.values(),
		key=lambda row: (
			-int(row.tax_year),
			-int(row.tax_month),
			row.additional_filing_number or 0,
			row.name,
		),
	)
