import frappe


def execute():
	"""Preserve existing purchase VAT accounting dates when replacing Report Date."""
	if not frappe.db.has_column("Purchase VAT Entry", "report_date"):
		return
	entry = frappe.qb.DocType("Purchase VAT Entry")
	# Undue VAT GL already uses the legacy report date. Never rewrite posted GL.
	frappe.qb.update(entry).set(entry.posting_date, entry.report_date).where(
		entry.report_date.isnotnull() & entry.posting_date.isnull()
	).run()
	for row in frappe.get_all(
		"Purchase VAT Entry",
		filters={"voucher_type": "Purchase Invoice", "undue_vat_account": ["is", "not set"]},
		fields=["name", "voucher_no"],
	):
		posting_date = frappe.db.get_value("Purchase Invoice", row.voucher_no, "posting_date")
		if posting_date:
			frappe.db.set_value(
				"Purchase VAT Entry", row.name, "posting_date", posting_date, update_modified=False
			)
