from decimal import Decimal

import frappe
from erpnext.accounts.general_ledger import make_gl_entries, merge_similar_entries
from frappe import _

from erpnext_thailand_localization.thai_vat.service.reverse_vat import (
	amount,
	get_claimable_vat,
	get_reverse_vat_gl_entries,
)


def get_gl_entries(filing):
	"""Build expense reversals and settle only the selected VAT amounts."""
	company = frappe.get_doc("Company", filing.company, for_update=True)
	payable = company.get("custom_vat_payable_account")
	credit_account = company.get("custom_vat_credit_carried_forward_account")
	if not payable or not credit_account:
		frappe.throw(_("Set VAT Payable Account and VAT Credit Carried Forward Account on Company."))
	for name, root, account_type in ((payable, "Liability", "Payable"), (credit_account, "Asset", "Tax")):
		account = frappe.get_doc("Account", name)
		if (
			account.company != filing.company
			or account.root_type != root
			or account.is_group
			or account.disabled
			or account.account_currency != "THB"
			or account.account_type != account_type
		):
			frappe.throw(
				_(
					"VAT settlement requires an active THB Payable liability account and Tax credit asset account in the selected Company."
				)
			)
	if (
		len(
			{
				payable,
				credit_account,
				company.custom_purchase_value_added_tax_account,
				company.custom_sales_value_added_tax_account,
			}
		)
		!= 4
	):
		frappe.throw(_("VAT settlement accounts must differ from input and output VAT accounts."))
	rows = []
	for table, doctype in (("sales_entries", "Sales VAT Entry"), ("purchase_entries", "Purchase VAT Entry")):
		for row in filing.get(table) or []:
			entry = frappe.get_doc(doctype, row.vat_entry)
			value = amount(entry.tax_amount)
			settlement_account = entry.account
			if table == "purchase_entries":
				ratio = amount(100 if row.allocation_percentage is None else row.allocation_percentage) / 100
				if entry.get("allocate_purchase_vat"):
					from erpnext_thailand_localization.thai_vat.service.purchase_vat_allocation import (
						get_allocation_gl_entries,
					)

					allocation, settlement_account = get_allocation_gl_entries(
						entry, ratio, filing.filing_date
					)
					for allocation_row in allocation:
						allocation_row.remarks = _("1. Pending purchase VAT allocation")
					rows.extend(allocation)
				else:
					rows.extend(get_reverse_vat_gl_entries(entry, ratio))
				value = -get_claimable_vat(entry, ratio)
			rows.append(frappe._dict(account=settlement_account, debit=max(value, 0), credit=max(-value, 0)))
	credit = amount(filing.carried_forward_credit)
	if credit:
		ledger = frappe.qb.DocType("GL Entry")
		balance = (
			frappe.qb.from_(ledger)
			.select(ledger.debit, ledger.credit)
			.where(
				(ledger.company == filing.company)
				& (ledger.account == credit_account)
				& (ledger.is_cancelled == 0)
				& (ledger.posting_date <= filing.filing_date)
			)
			.for_update()
			.run()
		)
		if credit > sum((amount(debit) - amount(credit) for debit, credit in balance), Decimal(0)):
			frappe.throw(_("Carried-forward VAT credit exceeds the available ledger balance."))
	net_credit = amount(filing.excess_vat) - credit
	rows.extend(
		[
			frappe._dict(account=credit_account, debit=max(net_credit, 0), credit=max(-net_credit, 0)),
			frappe._dict(
				account=payable,
				debit=0,
				credit=amount(filing.vat_payable),
				**(
					{"party_type": "Supplier", "party": get_revenue_department()}
					if amount(filing.vat_payable)
					else {}
				),
			),
		]
	)
	result = []
	for row in rows:
		if not row.debit and not row.credit:
			continue
		account = frappe.get_cached_doc("Account", row.account)
		if account.account_currency != "THB":
			frappe.throw(_("PP30 posting requires THB ledger accounts."))
		row.update(
			company=filing.company,
			posting_date=filing.filing_date,
			voucher_type=filing.doctype,
			voucher_no=filing.name,
			account_currency="THB",
			transaction_currency="THB",
			transaction_exchange_rate=1,
			debit_in_account_currency=row.debit,
			credit_in_account_currency=row.credit,
			debit_in_transaction_currency=row.debit,
			credit_in_transaction_currency=row.credit,
			cost_center=row.get("cost_center") or company.cost_center,
			remarks=row.get("remarks") or _("2. VAT settlement"),
			is_opening="No",
		)
		result.append(row)
	if sum((row.debit - row.credit for row in result), Decimal(0)) != 0:
		frappe.throw(_("PP30 accounting entries must balance."))
	return sorted(result, key=lambda row: row.remarks)


def post_gl_entries(filing):
	"""Use ERPNext posting in the caller's submission transaction."""
	if not filing.filing_date:
		frappe.throw(_("Set Filing Date before submitting PP30."))
	rows = get_gl_entries(filing)
	groups = {}
	for row in rows:
		groups.setdefault(row.remarks, []).append(row)
	merged = []
	for group in groups.values():
		merged.extend(merge_similar_entries(group))
	make_gl_entries(merged, merge_entries=False)


def get_revenue_department():
	"""Require the enabled Supplier configured for tax settlement."""
	party = frappe.db.get_single_value("Thai Localization Settings", "revenue_department")
	if not party:
		frappe.throw(_("Set Revenue Department in Thai Localization Settings."))
	if not frappe.db.exists("Supplier", {"name": party, "disabled": 0}):
		frappe.throw(_("Revenue Department Supplier must be enabled."))
	return party
