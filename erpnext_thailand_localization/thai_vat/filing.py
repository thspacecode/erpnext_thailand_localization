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
	return frappe.qb.get_query(
		"PP30 Filing",
		fields=["name", "tax_month", "tax_year"],
		filters={f"{table}.vat_entry": name},
		order_by="tax_year desc, tax_month desc, name asc",
		distinct=True,
		ignore_permissions=False,
	).run(as_dict=True)
