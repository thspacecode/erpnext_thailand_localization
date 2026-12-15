import frappe
from frappe import _
from frappe.utils import getdate, nowdate

from erpnext_thailand_localization.thai_vat.service.reverse_vat import amount


def get_payable(filing):
	"""Read the actual liability account posted by this filing, not current settings."""
	rows = frappe.get_all(
		"GL Entry",
		filters={"voucher_type": "PP30 Filing", "voucher_no": filing.name, "is_cancelled": 0},
		fields=["account", "debit", "credit"],
	)
	source_accounts = {
		frappe.get_cached_value(doctype, row.vat_entry, "account")
		for table, doctype in (
			("sales_entries", "Sales VAT Entry"),
			("purchase_entries", "Purchase VAT Entry"),
		)
		for row in filing.get(table) or []
	}
	balances = {}
	for row in rows:
		balances[row.account] = balances.get(row.account, 0) + amount(row.credit) - amount(row.debit)
	matches = [
		account
		for account, balance in balances.items()
		if account not in source_accounts
		and balance == amount(filing.vat_payable)
		and balance > 0
		and frappe.get_cached_value("Account", account, "root_type") == "Liability"
	]
	if len(matches) != 1:
		frappe.throw(_("Cannot identify the posted PP30 VAT payable account."))
	return matches[0]


def get_paid_amount(filing, exclude=None):
	"""Count only submitted linked payments; drafts and cancellations do not pay tax."""
	journal = frappe.qb.DocType("Journal Entry")
	detail = frappe.qb.DocType("Journal Entry Account")
	rows = (
		frappe.qb.from_(journal)
		.join(detail)
		.on(detail.parent == journal.name)
		.select(detail.debit_in_account_currency, detail.credit_in_account_currency)
		.where(
			(journal.custom_pp30_filing == filing.name)
			& (journal.docstatus == 1)
			& (journal.name != (exclude or ""))
			& (detail.account == get_payable(filing))
		)
		.for_update()
	).run()
	return sum((amount(debit) - amount(credit) for debit, credit in rows), amount(0))


def get_filing(name):
	"""Serialize payment submission and filing cancellation on the filing row."""
	filing = frappe.get_doc("PP30 Filing", name, for_update=True)
	filing.check_permission("read")
	if filing.docstatus != 1 or amount(filing.vat_payable) <= 0:
		frappe.throw(_("Select a submitted PP30 Filing with VAT payable."))
	return filing


@frappe.whitelist()
def make_payment(source_name: str, bank_account: str):
	"""Create an unsaved Bank Entry for the outstanding liability."""
	if not frappe.has_permission("Journal Entry", "create"):
		frappe.throw(_("Not permitted to create Journal Entry."), frappe.PermissionError)
	filing = get_filing(source_name)
	bank = frappe.get_doc("Account", bank_account)
	bank.check_permission("read")
	validate_bank(bank, filing.company)
	outstanding = amount(filing.vat_payable) - get_paid_amount(filing)
	if outstanding <= 0:
		frappe.throw(_("This PP30 Filing is already fully paid."))
	return frappe.new_doc("Journal Entry").update(
		{
			"voucher_type": "Bank Entry",
			"company": filing.company,
			"posting_date": nowdate(),
			"custom_pp30_filing": filing.name,
			"user_remark": _("Payment for PP30 Filing {0}").format(filing.name),
			"accounts": [
				{"account": get_payable(filing), "debit_in_account_currency": outstanding},
				{"account": bank.name, "credit_in_account_currency": outstanding},
			],
		}
	)


def validate_bank(bank, company):
	"""Limit payments to active THB bank ledgers in the filing Company."""
	if (
		bank.company != company
		or bank.account_type != "Bank"
		or bank.account_currency != "THB"
		or bank.is_group
		or bank.disabled
	):
		frappe.throw(_("Select an active THB Bank account in the PP30 Company."))


def validate_payment(doc, method=None):
	"""Validate linked payments on save and recheck outstanding on submission."""
	previous = doc.get_doc_before_save()
	if previous and previous.get("custom_pp30_filing") != doc.get("custom_pp30_filing"):
		frappe.throw(_("PP30 Filing cannot be changed on a saved Journal Entry."))
	if not doc.get("custom_pp30_filing"):
		return
	filing = get_filing(doc.custom_pp30_filing)
	if doc.company != filing.company or doc.voucher_type != "Bank Entry" or len(doc.accounts) != 2:
		frappe.throw(_("PP30 payment requires a two-account Bank Entry in the filing Company."))
	payable = get_payable(filing)
	debits = [row for row in doc.accounts if row.account == payable]
	banks = [row for row in doc.accounts if row.account != payable]
	if len(debits) != 1 or len(banks) != 1:
		frappe.throw(_("PP30 payment must debit VAT Payable and credit Bank."))
	debit, credit = debits[0], banks[0]
	validate_bank(frappe.get_cached_doc("Account", credit.account), filing.company)
	value = amount(debit.debit_in_account_currency)
	if (
		value <= 0
		or amount(debit.credit_in_account_currency)
		or amount(credit.debit_in_account_currency)
		or amount(credit.credit_in_account_currency) != value
	):
		frappe.throw(_("PP30 payment must debit VAT Payable and credit Bank."))
	if getdate(doc.posting_date) < getdate(filing.filing_date):
		frappe.throw(_("Payment date must not be before the PP30 filing date."))
	if value > amount(filing.vat_payable) - get_paid_amount(filing, exclude=doc.name):
		frappe.throw(_("Payment exceeds the outstanding PP30 VAT payable."))


def before_cancel_filing(doc, method=None):
	"""Cancel submitted payments before reversing their tax liability."""
	frappe.get_doc("PP30 Filing", doc.name, for_update=True)
	if frappe.db.exists("Journal Entry", {"custom_pp30_filing": doc.name, "docstatus": 1}):
		frappe.throw(_("Cancel the submitted PP30 payment Journal Entries before cancelling this filing."))
