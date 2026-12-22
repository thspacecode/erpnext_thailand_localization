import frappe
from frappe import _
from frappe.utils import cint, getdate, nowdate

from erpnext_thailand_localization.thai_vat.service.purchase_vat_allocation import (
	get_conversion_journal,
	is_filed,
	validate_entry,
	validate_expense_source,
)
from erpnext_thailand_localization.thai_vat.service.reverse_vat import amount, get_reverse_vat_gl_entries


def validate_source(entry):
	"""Require unfiled regular or pending invoice VAT before reclassification."""
	entry.check_permission("write")
	entry.check_permission("submit")
	if entry.docstatus != 1 or entry.voucher_type != "Purchase Invoice":
		frappe.throw(_("Select a submitted Purchase Invoice VAT Entry."))
	if entry.non_deductible:
		frappe.throw(_("VAT Entry is already non-deductible."))
	if is_filed(entry.name):
		frappe.throw(_("Cancel the submitted PP30 before marking this VAT Entry as non-deductible."))
	company = frappe.get_cached_doc("Company", entry.company)
	if entry.allocate_purchase_vat:
		validate_entry(entry)
	elif entry.account != company.custom_purchase_value_added_tax_account:
		frappe.throw(_("Only regular or pending input VAT can be marked as non-deductible."))
	invoice = frappe.get_doc("Purchase Invoice", entry.voucher_no)
	invoice.check_permission("read")
	validate_expense_source(invoice)
	if invoice.docstatus != 1 or invoice.company != entry.company:
		frappe.throw(_("VAT source must be submitted and belong to the selected Company."))
	if not amount(entry.tax_amount):
		frappe.throw(_("Purchase VAT amount must not be zero."))
	return company, invoice


@frappe.whitelist()
def mark_non_deductible(source_name: str, posting_date: str | None = None, expense_allowed: int = 0):
	"""Post a full VAT reclassification and keep the source out of PP30 selection."""
	entry = frappe.get_doc("Purchase VAT Entry", source_name, for_update=True)
	journal = build_adjustment_journal(entry, posting_date, expense_allowed)
	allowed = cint(expense_allowed)
	journal.flags.non_deductible_vat_action = True
	journal.insert()
	journal.submit()
	entry.db_set({"non_deductible": 1, "expense_allowed": allowed})
	return journal.name


@frappe.whitelist()
def preview_non_deductible(source_name: str, posting_date: str | None = None, expense_allowed: int = 0):
	"""Calculate the same proposed accounts as posting without saving documents."""
	frappe.has_permission("Journal Entry", "create", throw=True)
	frappe.has_permission("Journal Entry", "submit", throw=True)
	entry = frappe.get_doc("Purchase VAT Entry", source_name)
	journal = build_adjustment_journal(entry, posting_date, expense_allowed)
	return {
		"currency": entry.company_currency,
		"accounts": [
			{"account": row.account, "debit": row.debit, "credit": row.credit, "cost_center": row.cost_center}
			for row in journal.accounts
		],
	}


def build_adjustment_journal(entry, posting_date, expense_allowed):
	"""Build an unsaved journal shared by the preview and the posting action."""
	company, invoice = validate_source(entry)
	date = getdate(posting_date or nowdate())
	conversion = get_conversion_journal(entry) if entry.allocate_purchase_vat else None
	if conversion and date < getdate(conversion.posting_date):
		frappe.throw(_("Adjustment date must be on or after the pending allocation conversion date."))
	if date < getdate(entry.posting_date):
		frappe.throw(_("Adjustment date must be on or after the Purchase VAT Entry posting date."))
	allowed = cint(expense_allowed)
	if allowed not in (0, 1):
		frappe.throw(_("Expense Allowed must be checked or unchecked."))
	credit_account = entry.pending_allocation_account if entry.allocate_purchase_vat else entry.account
	if allowed:
		rows = get_reverse_vat_gl_entries(entry, 0)
		for row in rows:
			if row.account == entry.account:
				row.account = credit_account
	else:
		account_name = company.get("custom_non_deductible_purchase_vat_account")
		if not account_name:
			frappe.throw(_("Set Non-Deductible Purchase VAT Account in Company."))
		account = frappe.get_doc("Account", account_name)
		if (
			account.company != entry.company
			or account.is_group
			or account.disabled
			or account.root_type != "Expense"
			or account.account_currency != "THB"
			or company.default_currency != "THB"
		):
			frappe.throw(_("Select an active THB expense account in the Company."))
		value = amount(entry.tax_amount)
		rows = [
			frappe._dict(account=account, debit=max(debit, 0), credit=max(-debit, 0))
			for account, debit in ((account_name, value), (credit_account, -value))
		]
	journal = frappe.get_doc(
		doctype="Journal Entry",
		company=entry.company,
		posting_date=date,
		custom_adjustment_reference_doctype=entry.doctype,
		custom_adjustment_reference_document=entry.name,
		custom_non_deductible_purchase_vat=1,
		user_remark=_("Non-deductible VAT for {0}").format(entry.name),
		accounts=[
			{
				**row,
				"debit_in_account_currency": row.debit,
				"credit_in_account_currency": row.credit,
				"cost_center": row.get("cost_center") or invoice.cost_center or company.cost_center,
			}
			for row in rows
		],
	)
	return journal


def validate_journal(journal):
	"""Reserve the accounting marker for the service that updates VAT status."""
	if journal.get("custom_non_deductible_purchase_vat") and not journal.flags.non_deductible_vat_action:
		previous = journal.get_doc_before_save()
		if not previous or previous.docstatus != 1:
			frappe.throw(_("Use Mark as Non-Deductible on the Purchase VAT Entry."))


def cancel_journal(journal):
	"""Restore VAT eligibility only when its marked adjustment journal is cancelled."""
	if not journal.get("custom_non_deductible_purchase_vat"):
		return
	entry = frappe.get_doc(
		"Purchase VAT Entry", journal.custom_adjustment_reference_document, for_update=True
	)
	if is_filed(entry.name):
		frappe.throw(_("Cancel the submitted PP30 before cancelling this adjustment."))
	entry.db_set({"non_deductible": 0, "expense_allowed": 0})
