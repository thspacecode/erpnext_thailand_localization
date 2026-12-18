import frappe
from frappe import _
from frappe.utils import getdate, nowdate

from erpnext_thailand_localization.thai_vat.service.reverse_vat import amount


def get_liability_voucher(filing):
	"""Use the submitted adjustment journal for an additional filing's liability."""
	if filing.filing_type != "Additional Filing":
		return {"voucher_type": "PP30 Filing", "voucher_no": filing.name}
	if not filing.adjustment_journal_entry:
		frappe.throw(_("Additional filing payment requires a submitted Adjustment Journal Entry."))
	journal = frappe.get_doc("Journal Entry", filing.adjustment_journal_entry, for_update=True)
	journal.check_permission("read")
	if journal.docstatus != 1 or journal.company != filing.company:
		frappe.throw(_("Adjustment Journal Entry must be submitted and belong to the PP30 Company."))
	return {"voucher_type": "Journal Entry", "voucher_no": journal.name}


def get_payable(filing):
	"""Read the actual liability account posted by this filing, not current settings."""
	rows = frappe.get_all(
		"GL Entry",
		filters={**get_liability_voucher(filing), "is_cancelled": 0},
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


def get_filing(name):
	"""Serialize payment submission and filing cancellation on the filing row."""
	filing = frappe.get_doc("PP30 Filing", name, for_update=True)
	filing.check_permission("read")
	if filing.docstatus != 1 or amount(filing.vat_payable) <= 0:
		frappe.throw(_("Select a submitted PP30 Filing with VAT payable."))
	return filing


@frappe.whitelist()
def make_payment(source_name: str, bank_account: str, reference_no: str, reference_date: str):
	"""Save and link one draft Bank Entry while holding the filing lock."""
	if not frappe.has_permission("Journal Entry", "create"):
		frappe.throw(_("Not permitted to create Journal Entry."), frappe.PermissionError)
	filing = get_filing(source_name)
	filing.check_permission("write")
	if filing.payment_journal_entry:
		payment = frappe.get_doc("Journal Entry", filing.payment_journal_entry)
		payment.check_permission("read")
		if payment.docstatus != 2:
			return payment
	bank = frappe.get_doc("Account", bank_account)
	bank.check_permission("read")
	validate_bank(bank, filing.company)
	party = get_posted_party(filing)
	payment = frappe.new_doc("Journal Entry").update(
		{
			"voucher_type": "Bank Entry",
			"company": filing.company,
			"posting_date": nowdate(),
			"cheque_no": reference_no,
			"cheque_date": reference_date,
			"user_remark": _("Payment for PP30 Filing {0}").format(filing.name),
			"accounts": [
				{
					"account": get_payable(filing),
					"party_type": "Supplier",
					"party": party,
					"debit_in_account_currency": amount(filing.vat_payable),
				},
				{"account": bank.name, "credit_in_account_currency": amount(filing.vat_payable)},
			],
		}
	)
	validate_payment_details(payment, filing)
	payment.insert()
	filing.db_set("payment_journal_entry", payment.name)
	return payment


def get_posted_party(filing):
	"""Preserve the Supplier recorded on the liability if settings later change."""
	party = frappe.db.get_value(
		"GL Entry",
		{
			**get_liability_voucher(filing),
			"account": get_payable(filing),
			"is_cancelled": 0,
			"party_type": "Supplier",
		},
		"party",
	)
	if not party:
		frappe.throw(_("PP30 payable ledger must record the Revenue Department Supplier."))
	return party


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
	"""Validate payment edits and submission through the link owned by PP30."""
	name = frappe.db.get_value("PP30 Filing", {"payment_journal_entry": doc.name}, "name")
	if not name:
		return
	filing = get_filing(name)
	validate_payment_details(doc, filing)


def validate_payment_details(doc, filing):
	"""Require a full payment to the Supplier on the posted liability."""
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
	if value != amount(filing.vat_payable):
		frappe.throw(_("Payment must equal the full PP30 VAT payable amount."))
	if debit.party_type != "Supplier" or debit.party != get_posted_party(filing):
		frappe.throw(_("Payment Supplier must match the PP30 payable ledger."))
	if credit.party_type or credit.party:
		frappe.throw(_("Do not set a party on the payment Bank row."))


def before_cancel_filing(doc, method=None):
	"""Cancel submitted payments before reversing their tax liability."""
	frappe.get_doc("PP30 Filing", doc.name, for_update=True)
	if (
		doc.payment_journal_entry
		and frappe.db.get_value("Journal Entry", doc.payment_journal_entry, "docstatus") == 1
	):
		frappe.throw(_("Cancel the submitted PP30 payment Journal Entries before cancelling this filing."))


def on_trash_payment(doc, method=None):
	"""Unlink a deleted draft while serializing with payment creation."""
	name = frappe.db.get_value("PP30 Filing", {"payment_journal_entry": doc.name}, "name")
	if name:
		filing = frappe.get_doc("PP30 Filing", name, for_update=True)
		if doc.docstatus != 0:
			frappe.throw(_("Only a draft PP30 payment can be deleted."))
		filing.db_set("payment_journal_entry", None)


def before_cancel_payment(doc, method=None):
	"""Allow reversal of a payment referenced by a submitted filing."""
	name = frappe.db.get_value("PP30 Filing", {"payment_journal_entry": doc.name}, "name")
	if name:
		frappe.get_doc("PP30 Filing", name, for_update=True)
		doc.ignore_linked_doctypes = (*(doc.get("ignore_linked_doctypes") or ()), "PP30 Filing")


def validate_payment_link(doc, method=None):
	"""Only the payment action may replace the read-only link."""
	previous = doc.get_doc_before_save()
	if previous and previous.payment_journal_entry != doc.payment_journal_entry:
		frappe.throw(_("Use Create Payment Journal Entry to change the payment link."))
