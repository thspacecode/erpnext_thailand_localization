"""Link manually reviewed accounting without posting additional PP30 ledger entries."""

import frappe
from frappe import _


def validate_accounting(filing, require_entry=False):
	"""Require one accounting choice and serialize reuse checks on the Journal Entry."""
	if filing.filing_type != "Additional Filing":
		if (
			filing.adjustment_journal_entry
			or filing.adjustment_without_accounting_entry
			or filing.no_accounting_entry_reason
		):
			frappe.throw(_("Adjustment accounting fields are only available for additional filings."))
		return
	if filing.adjustment_without_accounting_entry:
		if filing.adjustment_journal_entry:
			frappe.throw(_("Choose either an adjustment Journal Entry or no accounting entry, not both."))
		if not (filing.no_accounting_entry_reason or "").strip():
			frappe.throw(_("Explain why no accounting entry is required."))
		return
	if (filing.no_accounting_entry_reason or "").strip():
		frappe.throw(_("Select Adjustment Without Accounting Entry to enter a reason."))
	if not filing.adjustment_journal_entry:
		if require_entry:
			frappe.throw(_("Select a submitted Adjustment Journal Entry before submitting PP30."))
		return
	journal = frappe.get_doc("Journal Entry", filing.adjustment_journal_entry, for_update=True)
	journal.check_permission("read")
	if journal.docstatus != 1 or journal.company != filing.company:
		frappe.throw(_("Adjustment Journal Entry must be submitted and belong to the PP30 Company."))
	if filing.payment_journal_entry == journal.name:
		frappe.throw(_("Adjustment Journal Entry must differ from the payment Journal Entry."))
	if frappe.db.exists(
		"PP30 Filing",
		{
			"adjustment_journal_entry": journal.name,
			"docstatus": ["!=", 2],
			"name": ["!=", filing.name or ""],
		},
	):
		frappe.throw(_("Adjustment Journal Entry is already linked to another active PP30 Filing."))


def before_cancel_journal_entry(doc, method=None):
	"""Require cancellation of the submitted filing before its manual accounting entry."""
	frappe.get_doc("Journal Entry", doc.name, for_update=True)
	if frappe.db.exists("PP30 Filing", {"adjustment_journal_entry": doc.name, "docstatus": 1}):
		frappe.throw(_("Cancel the submitted PP30 Filing before cancelling its Adjustment Journal Entry."))
	if not frappe.db.exists("PP30 Filing", {"adjustment_journal_entry": doc.name}):
		return
	# Draft and cancelled filings retain their audit link; they do not block reversal.
	doc.ignore_linked_doctypes = (*(doc.get("ignore_linked_doctypes") or ()), "PP30 Filing")
