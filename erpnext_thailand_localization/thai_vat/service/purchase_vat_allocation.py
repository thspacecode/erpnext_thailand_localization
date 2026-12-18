"""Hold expense purchase VAT until a regular PP30 allocates the claimable share."""

import frappe
from frappe import _
from frappe.utils import getdate, nowdate

from erpnext_thailand_localization.thai_vat.service.reverse_vat import amount


def get_pending_account(company):
	"""Require a separate active THB pending Tax asset account."""
	if not company.get("custom_enable_purchase_vat_pending_allocation"):
		frappe.throw(_("Enable Purchase VAT Pending Allocation in Company first."))
	pending = company.get("custom_purchase_vat_pending_allocation_account")
	if not pending or pending in (
		company.custom_purchase_value_added_tax_account,
		company.custom_undue_purchase_value_added_tax_account,
		company.get("custom_sales_value_added_tax_account"),
		company.get("custom_undue_sales_value_added_tax_account"),
		company.get("custom_vat_credit_carried_forward_account"),
		company.get("custom_vat_payable_account"),
	):
		frappe.throw(_("Set a separate Purchase VAT Pending Allocation Account in Company."))
	account = frappe.get_cached_doc("Account", pending)
	if (
		account.company != company.name
		or account.is_group
		or account.disabled
		or account.root_type != "Asset"
		or account.account_type != "Tax"
		or account.account_currency != "THB"
		or company.default_currency != "THB"
	):
		frappe.throw(_("Pending allocation requires an active THB Tax asset account in the Company."))
	return pending


def get_templates(company):
	"""Read the Company's configured pending purchase tax templates."""
	return {row.tax_template for row in company.get("custom_purchase_vat_pending_allocation_templates") or []}


def validate_expense_source(invoice):
	"""Limit pending allocation to expense invoices with no stock or asset posting."""
	if (
		invoice.doctype != "Purchase Invoice"
		or invoice.get("update_stock")
		or any(
			row.get("is_fixed_asset") or row.get("enable_deferred_expense") or not row.get("expense_account")
			for row in invoice.get("items") or []
		)
	):
		frappe.throw(_("Purchase VAT pending allocation supports expense Purchase Invoices only."))


def validate_entry(entry):
	"""Keep the pending account snapshot tied to a supported source and conversion."""
	if not entry.allocate_purchase_vat:
		if entry.pending_allocation_account or entry.allocation_journal_entry:
			frappe.throw(_("Pending allocation details require Allocate Purchase VAT."))
		return
	if entry.allocation_journal_entry and entry.is_new():
		frappe.throw(_("Use Convert to Pending Allocation to link a conversion journal."))
	invoice = frappe.get_doc(entry.voucher_type, entry.voucher_no)
	invoice.check_permission("read")
	validate_expense_source(invoice)
	if not entry.allocation_journal_entry:
		if not entry.auto_generated:
			frappe.throw(_("Pending VAT recognition requires a generated Purchase Invoice source."))
		if not entry.undue_vat_account:
			company = frappe.get_cached_doc("Company", entry.company)
			if invoice.taxes_and_charges not in get_templates(company):
				frappe.throw(_("Select a configured pending allocation template on the Purchase Invoice."))
			validate_invoice(invoice)
	if not entry.pending_allocation_account:
		entry.pending_allocation_account = get_pending_account(
			frappe.get_cached_doc("Company", entry.company)
		)
	if not entry.allocation_journal_entry:
		pending = get_pending_account(frappe.get_cached_doc("Company", entry.company))
		if entry.pending_allocation_account != pending:
			frappe.throw(_("Pending allocation account must match the configured Company account."))
	if entry.account != entry.pending_allocation_account and not entry.allocation_journal_entry:
		frappe.throw(_("Use Convert to Pending Allocation for recognized purchase VAT."))


def is_filed(entry_name):
	"""Check submitted PP30 selections and adjustments without hiding restricted filings."""
	for child, filters in (
		("PP30 Purchase Entry", {"vat_entry": entry_name}),
		("PP30 Adjustment", {"source_doctype": "Purchase VAT Entry", "source_name": entry_name}),
	):
		parents = frappe.get_all(child, filters={**filters, "parenttype": "PP30 Filing"}, pluck="parent")
		if parents and frappe.db.exists("PP30 Filing", {"name": ["in", parents], "docstatus": 1}):
			return True
	return False


@frappe.whitelist()
def convert_to_pending_allocation(source_name: str, posting_date: str | None = None):
	"""Submit one dated conversion journal under the VAT Entry lock; never commit here."""
	entry = frappe.get_doc("Purchase VAT Entry", source_name, for_update=True)
	entry.check_permission("write")
	entry.check_permission("submit")
	if entry.docstatus != 1:
		frappe.throw(_("Select a submitted Purchase VAT Entry."))
	if entry.allocate_purchase_vat:
		frappe.throw(_("Purchase VAT Entry is already pending allocation."))
	if is_filed(entry.name):
		frappe.throw(_("Cancel the submitted PP30 before converting this VAT Entry."))
	entry.before_cancel()
	invoice = frappe.get_doc(entry.voucher_type, entry.voucher_no)
	invoice.check_permission("read")
	validate_expense_source(invoice)
	company = frappe.get_cached_doc("Company", entry.company)
	pending = get_pending_account(company)
	if entry.account != company.custom_purchase_value_added_tax_account:
		frappe.throw(_("Only recognized purchase VAT can be moved to pending allocation."))
	posting_date = getdate(posting_date or nowdate())
	if posting_date < getdate(entry.posting_date):
		frappe.throw(_("Conversion date must be on or after the Purchase VAT Entry posting date."))
	value = amount(entry.tax_amount)
	if not value:
		frappe.throw(_("Purchase VAT amount must not be zero."))
	journal = frappe.get_doc(
		doctype="Journal Entry",
		company=entry.company,
		posting_date=posting_date,
		user_remark=_("Pending allocation for Purchase VAT Entry {0}").format(entry.name),
		accounts=[
			dict(
				account=account,
				debit_in_account_currency=max(debit, 0),
				credit_in_account_currency=max(-debit, 0),
				cost_center=entry.conversion_cost_center or invoice.cost_center or company.cost_center,
			)
			for account, debit in ((pending, value), (entry.account, -value))
		],
	).insert()
	journal.submit()
	entry.db_set(
		{
			"allocate_purchase_vat": 1,
			"pending_allocation_account": pending,
			"allocation_journal_entry": journal.name,
		}
	)
	return journal.name


def before_cancel_journal_entry(journal):
	"""Keep conversion accounting until its submitted VAT Entry is cancelled."""
	if not journal.name:
		return
	name = frappe.db.get_value("Purchase VAT Entry", {"allocation_journal_entry": journal.name}, "name")
	if not name:
		return
	entry = frappe.get_doc("Purchase VAT Entry", name, for_update=True)
	if entry.docstatus == 1:
		frappe.throw(
			_("Cancel the Purchase VAT Entry before cancelling its pending allocation Journal Entry.")
		)
	journal.ignore_linked_doctypes = (*(journal.get("ignore_linked_doctypes") or ()), "Purchase VAT Entry")


def cancel_conversion(entry):
	"""Reverse the linked conversion through the normal journal cancellation lifecycle."""
	if entry.allocation_journal_entry:
		journal = frappe.get_doc("Journal Entry", entry.allocation_journal_entry, for_update=True)
		if journal.docstatus == 1:
			journal.cancel()


def get_allocation_gl_entries(entry, ratio, posting_date):
	"""Move pending VAT to input VAT and item expenses before normal PP30 settlement."""
	from erpnext_thailand_localization.thai_vat.service.reverse_vat import get_reverse_vat_gl_entries

	invoice = frappe.get_doc(entry.voucher_type, entry.voucher_no)
	invoice.check_permission("read")
	validate_expense_source(invoice)
	date = entry.posting_date
	if entry.allocation_journal_entry:
		journal = frappe.get_doc("Journal Entry", entry.allocation_journal_entry)
		if journal.docstatus != 1:
			frappe.throw(_("Pending allocation Journal Entry must be submitted."))
		date = journal.posting_date
	if getdate(posting_date) < getdate(date):
		frappe.throw(_("PP30 filing date must not be before the pending allocation posting date."))
	regular = frappe.get_cached_value("Company", entry.company, "custom_purchase_value_added_tax_account")
	value = amount(entry.tax_amount)
	rows = [
		frappe._dict(account=account, debit=max(debit, 0), credit=max(-debit, 0))
		for account, debit in ((regular, value), (entry.pending_allocation_account, -value))
	]
	expenses = get_reverse_vat_gl_entries(entry, ratio)
	for row in expenses:
		if row.account == entry.account:
			row.account = regular
	return rows + expenses, regular


def validate_invoice(invoice):
	"""Reject ambiguous templates and missing pending tax rows before invoice posting."""
	company = frappe.get_cached_doc("Company", invoice.company)
	if invoice.taxes_and_charges not in get_templates(company):
		return
	pending = get_pending_account(company)
	validate_expense_source(invoice)
	other_templates = {
		row.tax_template
		for field in (
			"custom_purchase_vat_templates",
			"custom_undue_purchase_value_added_tax_templates",
		)
		for row in company.get(field) or []
	}
	if invoice.taxes_and_charges in other_templates:
		frappe.throw(_("Pending allocation templates must differ from normal and undue VAT templates."))
	template = frappe.get_cached_doc("Purchase Taxes and Charges Template", invoice.taxes_and_charges)
	if template.company != invoice.company or template.disabled:
		frappe.throw(_("Select an active pending allocation tax template in the Company."))
	if not any(row.account_head == pending for row in invoice.taxes) or any(
		row.account_head
		in (
			company.custom_purchase_value_added_tax_account,
			company.custom_undue_purchase_value_added_tax_account,
		)
		for row in invoice.taxes
	):
		frappe.throw(_("Pending allocation template must post VAT only to the configured pending account."))
