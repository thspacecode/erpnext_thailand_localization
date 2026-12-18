from decimal import Decimal, InvalidOperation

import frappe
from frappe import _


def amount(value):
	"""Read finite money without binary floating point rounding."""
	try:
		result = Decimal(str(value or 0))
		if not result.is_finite():
			raise InvalidOperation
		return result
	except (InvalidOperation, ValueError):
		frappe.throw(_("VAT amounts and allocation ratios must be finite numbers."))


def get_claimable_vat(vat_entry, allocation_ratio):
	"""Return the claimable share, rounded once per VAT Entry."""
	ratio = amount(allocation_ratio)
	if not 0 <= ratio <= 1:
		frappe.throw(_("VAT allocation ratio must be between zero and one."))
	return (amount(vat_entry.tax_amount) * ratio).quantize(Decimal("0.01"))


def get_reverse_vat_gl_entries(vat_entry, allocation_ratio):
	"""Propose balanced item-account reversals; never persist or post ledger rows."""
	claimable = get_claimable_vat(vat_entry, allocation_ratio)
	reversal = amount(vat_entry.tax_amount) - claimable
	if not reversal:
		return []
	if vat_entry.doctype != "Purchase VAT Entry" or vat_entry.docstatus != 1:
		frappe.throw(_("VAT reversal requires a submitted Purchase VAT Entry."))
	if vat_entry.voucher_type != "Purchase Invoice":
		frappe.throw(_("Non-claimable VAT requires a Purchase Invoice with item tax details."))
	invoice = frappe.get_doc("Purchase Invoice", vat_entry.voucher_no)
	invoice.check_permission("read")
	if invoice.docstatus != 1 or invoice.company != vat_entry.company:
		frappe.throw(_("VAT source must be submitted and belong to the selected Company."))
	accounts = {
		vat_entry.account,
		vat_entry.get("undue_vat_account"),
		vat_entry.get("pending_allocation_account"),
	}
	taxes = {row.name for row in invoice.taxes if row.account_head in accounts}
	item_amounts = {}
	for detail in invoice.item_wise_tax_details:
		if detail.tax_row in taxes:
			item_amounts[detail.item_row] = item_amounts.get(detail.item_row, Decimal(0)) + amount(
				detail.amount
			)
	if not item_amounts or sum(item_amounts.values()) != amount(vat_entry.tax_amount):
		frappe.throw(_("Item VAT details must match the selected VAT Entry amount."))
	items = {row.name: row for row in invoice.get("items")}
	if invoice.get("update_stock") or any(
		row.get("is_fixed_asset") or row.get("enable_deferred_expense") for row in invoice.get("items")
	):
		frappe.throw(
			_("VAT expense reversal does not support stock posting, fixed assets or deferred expenses.")
		)
	if not set(item_amounts).issubset(items):
		frappe.throw(_("VAT item details must reference source invoice items."))
	from erpnext.accounts.doctype.accounting_dimension.accounting_dimension import get_accounting_dimensions

	dimensions = ["cost_center", "project", *get_accounting_dimensions()]
	rows = []
	allocated = Decimal(0)
	cumulative_tax = Decimal(0)
	for index, (name, tax) in enumerate(item_amounts.items()):
		item = items[name]
		cumulative_tax += tax
		value = (cumulative_tax * (1 - amount(allocation_ratio))).quantize(Decimal("0.01")) - allocated
		if index == len(item_amounts) - 1:
			value = reversal - allocated
		allocated += value
		if not value:
			continue
		if not item.expense_account:
			frappe.throw(_("Each VAT source item must have an expense account."))
		context = {field: item.get(field) or invoice.get(field) for field in dimensions}
		rows.extend(
			[
				frappe._dict(
					context, account=item.expense_account, debit=max(value, 0), credit=max(-value, 0)
				),
				frappe._dict(context, account=vat_entry.account, debit=max(-value, 0), credit=max(value, 0)),
			]
		)
	return rows
