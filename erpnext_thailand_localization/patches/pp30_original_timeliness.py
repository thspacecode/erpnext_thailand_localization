"""Consolidate historical timeliness values on original regular filings."""

import frappe
from frappe import _


def execute():
	"""Copy only consistent legacy values and stop for conflicting filing evidence."""
	if "original_filing_timeliness" not in frappe.db.get_table_columns("PP30 Filing"):
		return
	table = frappe.qb.DocType("PP30 Filing")
	rows = (
		frappe.qb.from_(table)
		.select(table.original_filing, table.original_filing_timeliness)
		.where(table.filing_type == "Additional Filing")
		.run(as_dict=True)
	)
	values = {}
	for row in rows:
		if row.original_filing and row.original_filing_timeliness:
			values.setdefault(row.original_filing, set()).add(row.original_filing_timeliness)
	for name, choices in values.items():
		original = frappe.get_doc("PP30 Filing", name)
		if original.filing_timeliness:
			choices.add(original.filing_timeliness)
		if original.filing_type != "Regular Filing" or len(choices) != 1:
			frappe.throw(_("Review conflicting original filing timeliness for PP30 Filing {0}.").format(name))
		if not original.filing_timeliness:
			frappe.db.set_value(
				"PP30 Filing", name, "filing_timeliness", choices.pop(), update_modified=False
			)
	frappe.qb.update(table).set(table.filing_timeliness, None).where(
		table.filing_type == "Additional Filing"
	).run()
