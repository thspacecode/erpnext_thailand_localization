import frappe
from frappe.modules.utils import sync_customizations


def execute():
	"""Preserve conversion references before retiring the VAT Entry link field."""
	sync_customizations("erpnext_thailand_localization")
	if not frappe.db.has_column("Purchase VAT Entry", "allocation_journal_entry"):
		return
	entries = frappe.get_all(
		"Purchase VAT Entry",
		fields=["name", "allocation_journal_entry"],
		filters={"allocation_journal_entry": ["is", "set"]},
	)
	for entry in entries:
		journal = frappe.get_doc("Journal Entry", entry.allocation_journal_entry)
		if journal.get("custom_adjustment_reference_document") and (
			journal.custom_adjustment_reference_doctype != "Purchase VAT Entry"
			or journal.custom_adjustment_reference_document != entry.name
		):
			frappe.throw(f"Journal Entry {journal.name} already has a different adjustment reference.")
		journal.db_set(
			{
				"custom_adjustment_reference_doctype": "Purchase VAT Entry",
				"custom_adjustment_reference_document": entry.name,
			}
		)
