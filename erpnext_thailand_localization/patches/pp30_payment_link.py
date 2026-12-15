import frappe
from frappe import _


def execute():
	"""Move draft-feature payment links onto PP30 without deleting payment records."""
	field = "Journal Entry-custom_pp30_filing"
	if not frappe.db.exists("Custom Field", field):
		return
	groups = {}
	for row in frappe.get_all(
		"Journal Entry",
		filters={"custom_pp30_filing": ["is", "set"], "docstatus": ["!=", 2]},
		fields=["name", "custom_pp30_filing"],
	):
		groups.setdefault(row.custom_pp30_filing, []).append(row.name)
	for filing, payments in groups.items():
		if len(payments) != 1:
			frappe.throw(_("Resolve multiple active PP30 payments for {0} before migration.").format(filing))
		frappe.db.set_value("PP30 Filing", filing, "payment_journal_entry", payments[0])
	frappe.delete_doc("Custom Field", field)
