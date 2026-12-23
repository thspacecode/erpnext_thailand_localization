"""Accountant-owned journals for additional PND filings, following PP30's flow."""

import frappe
from frappe import _

from erpnext_thailand_localization.thai_wht.service import pnd_ledger, pnd_payment


def validate_accounting(filing, require_entry=False):
	"""Require one accounting choice and prevent journal reuse across both PND forms."""
	if filing.filing_type != "Additional Filing":
		if any(
			filing.get(field)
			for field in (
				"adjustment_journal_entry",
				"adjustment_without_accounting_entry",
				"no_accounting_entry_reason",
			)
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
			frappe.throw(_("Select a submitted Adjustment Journal Entry before submitting PND."))
		return
	journal = frappe.get_doc("Journal Entry", filing.adjustment_journal_entry, for_update=True)
	journal.check_permission("read")
	if (
		journal.company != filing.company
		or journal.docstatus == 2
		or (require_entry and journal.docstatus != 1)
	):
		frappe.throw(_("Adjustment Journal Entry must be submitted and belong to the PND Company."))
	if journal.name in (filing.payment_journal_entry, filing.pending_payment_journal_entry):
		frappe.throw(_("Adjustment Journal Entry must differ from the payment Journal Entry."))
	for doctype in ("PND3 Filing", "PND53 Filing"):
		filters = {"adjustment_journal_entry": journal.name, "docstatus": ["!=", 2]}
		if doctype == filing.doctype:
			filters["name"] = ["!=", filing.name or ""]
		if frappe.db.exists(doctype, filters):
			frappe.throw(_("Adjustment Journal Entry is already linked to another active PND Filing."))


@frappe.whitelist()
def make_adjustment_journal(filing_doctype: str, source_name: str):
	"""Save one suggested draft journal; leave review and submission to the accountant."""
	pnd_payment.validate_doctype(filing_doctype)
	filing = frappe.get_doc(filing_doctype, source_name, for_update=True)
	filing.check_permission("write")
	if not frappe.has_permission("Journal Entry", "create"):
		frappe.throw(_("Not permitted to create Journal Entry."), frappe.PermissionError)
	if filing.docstatus != 0 or filing.filing_type != "Additional Filing":
		frappe.throw(_("Select a draft Additional Filing."))
	if filing.adjustment_without_accounting_entry:
		frappe.throw(_("Clear Adjustment Without Accounting Entry before creating a journal."))
	if filing.adjustment_journal_entry:
		validate_accounting(filing)
		return frappe.get_doc("Journal Entry", filing.adjustment_journal_entry)
	filing.validate()
	journal = frappe.new_doc("Journal Entry")
	journal.company = filing.company
	journal.posting_date = filing.filed_date
	journal.user_remark = _("Adjustment accounting for {0} {1}").format(filing.doctype, filing.name)
	for row in pnd_ledger.get_gl_entries(filing):
		journal.append(
			"accounts",
			{
				"account": row.account,
				"party_type": row.get("party_type"),
				"party": row.get("party"),
				"cost_center": row.cost_center,
				"debit_in_account_currency": row.debit,
				"credit_in_account_currency": row.credit,
			},
		)
	journal.insert()
	filing.adjustment_journal_entry = journal.name
	filing.save()
	return journal


def before_cancel_journal_entry(doc):
	"""Protect submitted filings and retain draft/cancelled audit links on reversal."""
	frappe.get_doc("Journal Entry", doc.name, for_update=True)
	linked = []
	for doctype in ("PND3 Filing", "PND53 Filing"):
		if frappe.db.exists(doctype, {"adjustment_journal_entry": doc.name, "docstatus": 1}):
			frappe.throw(_("Cancel the submitted PND Filing before cancelling its Adjustment Journal Entry."))
		if frappe.db.exists(doctype, {"adjustment_journal_entry": doc.name}):
			linked.append(doctype)
	doc.ignore_linked_doctypes = (*(doc.get("ignore_linked_doctypes") or ()), *linked)
