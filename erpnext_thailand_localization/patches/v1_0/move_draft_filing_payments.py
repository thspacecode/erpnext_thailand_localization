import frappe


def execute():
	"""Keep existing draft payments internal until their Journal Entry is submitted."""
	for doctype in ("PP30 Filing", "PND3 Filing", "PND53 Filing"):
		for filing in frappe.get_all(
			doctype,
			filters={"payment_journal_entry": ["is", "set"]},
			fields=["name", "payment_journal_entry"],
		):
			if frappe.db.get_value("Journal Entry", filing.payment_journal_entry, "docstatus") == 0:
				frappe.db.set_value(
					doctype,
					filing.name,
					{
						"pending_payment_journal_entry": filing.payment_journal_entry,
						"payment_journal_entry": None,
					},
					update_modified=False,
				)
