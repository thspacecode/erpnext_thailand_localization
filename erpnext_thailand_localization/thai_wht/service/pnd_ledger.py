from decimal import Decimal

import frappe
from erpnext.accounts.general_ledger import make_gl_entries, make_reverse_gl_entries
from erpnext.accounts.party import get_party_account
from frappe import _

from erpnext_thailand_localization.thai_vat.service.pp30_ledger import get_revenue_department
from erpnext_thailand_localization.thai_vat.service.reverse_vat import amount


def get_gl_entries(filing):
	"""Adapt PP30 direct posting to settle WHT and recognize any surcharge."""
	company = frappe.get_doc("Company", filing.company, for_update=True)
	if filing.currency != "THB" or company.default_currency != "THB" or not filing.filed_date:
		frappe.throw(_("PND posting requires a Filed Date and a THB Company and filing."))
	if amount(filing.total_tax_amount) < 0 or amount(filing.surcharge_amount) < 0:
		frappe.throw(_("PND tax and surcharge cannot be negative."))
	if amount(filing.grand_total) != amount(filing.total_tax_amount) + amount(filing.surcharge_amount):
		frappe.throw(_("PND Grand Total must equal tax plus surcharge."))
	field = (
		"custom_purchase_withholding_tax_pnd3_account"
		if filing.doctype == "PND3 Filing"
		else "custom_purchase_withholding_tax_pnd53_account"
	)
	withholding = company.get(field)
	party = get_revenue_department()
	payable = get_party_account("Supplier", party, filing.company)
	validate_account(withholding, filing.company, "Liability")
	validate_account(payable, filing.company, "Liability", "Payable")
	if withholding == payable:
		frappe.throw(_("PND withholding and Revenue Department payable accounts must differ."))
	rows = [
		frappe._dict(account=withholding, debit=amount(filing.total_tax_amount), credit=0),
		frappe._dict(
			account=payable, debit=0, credit=amount(filing.grand_total), party_type="Supplier", party=party
		),
	]
	if amount(filing.surcharge_amount):
		validate_account(filing.surcharge_account, filing.company, "Expense")
		rows.append(
			frappe._dict(account=filing.surcharge_account, debit=amount(filing.surcharge_amount), credit=0)
		)
	result = []
	for row in rows:
		if not row.debit and not row.credit:
			continue
		row.update(
			company=filing.company,
			posting_date=filing.filed_date,
			voucher_type=filing.doctype,
			voucher_no=filing.name,
			account_currency="THB",
			transaction_currency="THB",
			transaction_exchange_rate=1,
			debit_in_account_currency=row.debit,
			credit_in_account_currency=row.credit,
			debit_in_transaction_currency=row.debit,
			credit_in_transaction_currency=row.credit,
			cost_center=company.cost_center,
			remarks=_("PND withholding tax settlement"),
			is_opening="No",
		)
		result.append(row)
	if sum((row.debit - row.credit for row in result), Decimal(0)):
		frappe.throw(_("PND accounting entries must balance."))
	return result


def validate_account(name, company, root_type, account_type=None):
	"""Require active THB ledgers in the filing Company."""
	if not name:
		frappe.throw(_("Set the PND withholding, payable and applicable surcharge accounts."))
	account = frappe.get_cached_doc("Account", name)
	if (
		account.company != company
		or account.is_group
		or account.disabled
		or account.account_currency != "THB"
		or account.root_type != root_type
		or (account_type and account.account_type != account_type)
	):
		frappe.throw(_("PND posting requires active THB accounts of the correct type in the filing Company."))


def post_gl_entries(filing):
	"""Post in the submission transaction, as PP30 Filing does."""
	if frappe.db.exists(
		"Journal Entry",
		{
			"custom_reference_doctype": filing.doctype,
			"custom_reference_doc": filing.name,
			"docstatus": ["<", 2],
		},
	):
		frappe.throw(
			_("Cancel or delete the legacy PND liability Journal Entry before submitting this filing.")
		)
	rows = get_gl_entries(filing)
	if rows:
		make_gl_entries(rows, merge_entries=True)


def cancel_gl_entries(filing):
	"""Reverse direct filing entries; keep legacy journal reversals explicit."""
	if frappe.db.exists(
		"GL Entry", {"voucher_type": filing.doctype, "voucher_no": filing.name, "is_cancelled": 0}
	):
		make_reverse_gl_entries(voucher_type=filing.doctype, voucher_no=filing.name)
	filing.ignore_linked_doctypes = ("GL Entry", "Payment Ledger Entry")
