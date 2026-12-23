import frappe
from frappe import _
from frappe.utils import getdate, nowdate

from erpnext_thailand_localization.service.monthly_filing import validate_filing_reference
from erpnext_thailand_localization.thai_vat.service.reverse_vat import amount


def get_liability_voucher(filing):
	"""Use direct filing GL; retain payment support for legacy liability journals."""
	if filing.filing_type == "Additional Filing":
		if not filing.adjustment_journal_entry:
			frappe.throw(_("Additional filing payment requires a submitted Adjustment Journal Entry."))
		journal = frappe.get_doc("Journal Entry", filing.adjustment_journal_entry, for_update=True)
		journal.check_permission("read")
		if journal.docstatus != 1 or journal.company != filing.company:
			frappe.throw(_("Adjustment Journal Entry must be submitted in the filing Company."))
		return {"voucher_type": "Journal Entry", "voucher_no": journal.name}
	if frappe.db.exists(
		"GL Entry", {"voucher_type": filing.doctype, "voucher_no": filing.name, "is_cancelled": 0}
	):
		return {"voucher_type": filing.doctype, "voucher_no": filing.name}
	name = frappe.db.get_value(
		"Journal Entry",
		{"custom_reference_doctype": filing.doctype, "custom_reference_doc": filing.name, "docstatus": 1},
		"name",
	)
	if not name:
		frappe.throw(_("Submit the PND liability Journal Entry before creating a payment."))
	journal = frappe.get_doc("Journal Entry", name, for_update=True)
	journal.check_permission("read")
	if journal.docstatus != 1 or journal.company != filing.company:
		frappe.throw(_("PND liability Journal Entry must be submitted in the filing Company."))
	return {"voucher_type": "Journal Entry", "voucher_no": journal.name}


def get_payable(filing):
	"""Read one full Supplier liability from the posted journal, not current settings."""
	rows = frappe.get_all(
		"GL Entry",
		filters={**get_liability_voucher(filing), "is_cancelled": 0, "party_type": "Supplier"},
		fields=["account", "party", "debit", "credit"],
	)
	balances = {}
	for row in rows:
		key = (row.account, row.party)
		balances[key] = balances.get(key, 0) + amount(row.credit) - amount(row.debit)
	matches = [key for key, value in balances.items() if value == amount(filing.grand_total) and value > 0]
	if len(matches) != 1:
		frappe.throw(_("Cannot identify the posted PND payable account and Supplier."))
	return matches[0]


def get_filing(doctype, name):
	"""Serialize payment submission and filing cancellation on the filing row."""
	validate_doctype(doctype)
	filing = frappe.get_doc(doctype, name, for_update=True)
	filing.check_permission("read")
	if filing.docstatus != 1 or amount(filing.grand_total) <= 0 or filing.currency != "THB":
		frappe.throw(_("Select a submitted PND Filing with tax payable."))
	return filing


@frappe.whitelist()
def make_payment(
	filing_doctype: str, source_name: str, bank_account: str, reference_no: str, reference_date: str
):
	"""Save and link one draft Bank Entry while holding the filing lock."""
	if not frappe.has_permission("Journal Entry", "create"):
		frappe.throw(_("Not permitted to create Journal Entry."), frappe.PermissionError)
	filing = get_filing(filing_doctype, source_name)
	filing.check_permission("write")
	validate_filing_reference(filing)
	from erpnext_thailand_localization.thai_wht.service.pnd_status import get_status

	if get_status(filing) != "Submitted":
		frappe.throw(_("Only a submitted, incomplete filing can be paid."))
	payment_name = filing.pending_payment_journal_entry or filing.payment_journal_entry
	if payment_name:
		payment = frappe.get_doc("Journal Entry", payment_name)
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
			"user_remark": _("Payment for PND Filing {0}").format(filing.name),
			"accounts": [
				{
					"account": get_payable(filing)[0],
					"party_type": "Supplier",
					"party": party,
					"debit_in_account_currency": amount(filing.grand_total),
				},
				{"account": bank.name, "credit_in_account_currency": amount(filing.grand_total)},
			],
		}
	)
	validate_payment_details(payment, filing)
	payment.insert()
	filing.db_set({"pending_payment_journal_entry": payment.name, "payment_status": "Draft"})
	return payment


def get_posted_party(filing):
	"""Preserve the Supplier recorded on the posted liability."""
	return get_payable(filing)[1]


def validate_bank(bank, company):
	"""Limit payments to active THB bank ledgers in the filing Company."""
	if (
		bank.company != company
		or bank.account_type != "Bank"
		or bank.account_currency != "THB"
		or bank.is_group
		or bank.disabled
	):
		frappe.throw(_("Select an active THB Bank account in the PND Company."))


def validate_payment(doc, method=None):
	"""Validate payment edits and submission through the link owned by PND."""
	doctype, name = find_payment(doc.name)
	if not name:
		return
	filing = get_filing(doctype, name)
	validate_filing_reference(filing)
	validate_payment_details(doc, filing)


def validate_payment_details(doc, filing):
	"""Require a full payment to the Supplier on the posted liability."""
	if doc.company != filing.company or doc.voucher_type != "Bank Entry" or len(doc.accounts) != 2:
		frappe.throw(_("PND payment requires a two-account Bank Entry in the filing Company."))
	payable = get_payable(filing)[0]
	debits = [row for row in doc.accounts if row.account == payable]
	banks = [row for row in doc.accounts if row.account != payable]
	if len(debits) != 1 or len(banks) != 1:
		frappe.throw(_("PND payment must debit Tax Payable and credit Bank."))
	debit, credit = debits[0], banks[0]
	validate_bank(frappe.get_cached_doc("Account", credit.account), filing.company)
	value = amount(debit.debit_in_account_currency)
	if (
		value <= 0
		or amount(debit.credit_in_account_currency)
		or amount(credit.debit_in_account_currency)
		or amount(credit.credit_in_account_currency) != value
	):
		frappe.throw(_("PND payment must debit Tax Payable and credit Bank."))
	if getdate(doc.posting_date) < getdate(filing.filed_date or filing.tax_period):
		frappe.throw(_("Payment date must not be before the PND filing date."))
	if value != amount(filing.grand_total):
		frappe.throw(_("Payment must equal the full PND tax payable amount."))
	if debit.party_type != "Supplier" or debit.party != get_posted_party(filing):
		frappe.throw(_("Payment Supplier must match the PND payable ledger."))
	if debit.reference_type or debit.reference_name:
		frappe.throw(_("Do not set a reference on the PND payment payable row."))
	if credit.reference_type or credit.reference_name:
		frappe.throw(_("Do not set a reference on the payment Bank row."))
	if credit.party_type or credit.party:
		frappe.throw(_("Do not set a party on the payment Bank row."))


def before_cancel_filing(doc, method=None):
	"""Cancel submitted payments before reversing their tax liability."""
	frappe.get_doc(doc.doctype, doc.name, for_update=True)
	if (
		doc.payment_journal_entry
		and frappe.db.get_value("Journal Entry", doc.payment_journal_entry, "docstatus") == 1
	):
		frappe.throw(_("Cancel the submitted PND payment Journal Entries before cancelling this filing."))


def on_trash_payment(doc, method=None):
	"""Unlink a deleted draft while serializing with payment creation."""
	doctype, name = find_payment(doc.name)
	if name:
		filing = frappe.get_doc(doctype, name, for_update=True)
		if doc.docstatus != 0:
			frappe.throw(_("Only a draft PND payment can be deleted."))
		filing.db_set(
			{"payment_journal_entry": None, "pending_payment_journal_entry": None, "payment_status": "Unpaid"}
		)


def before_cancel_payment(doc, method=None):
	"""Allow reversal of a payment referenced by a submitted filing."""
	doctype, name = find_payment(doc.name)
	if name:
		frappe.get_doc(doctype, name, for_update=True)
		doc.ignore_linked_doctypes = (*(doc.get("ignore_linked_doctypes") or ()), doctype)


def validate_payment_link(doc, method=None):
	"""Only the payment action may replace the read-only link."""
	previous = doc.get_doc_before_save()
	if not previous:
		doc.payment_journal_entry = None
		doc.pending_payment_journal_entry = None
		doc.payment_status = "Unpaid"
	if previous and (
		previous.payment_journal_entry != doc.payment_journal_entry
		or previous.pending_payment_journal_entry != doc.pending_payment_journal_entry
		or previous.payment_status != doc.payment_status
	):
		frappe.throw(_("Use Create Payment Journal Entry to change the payment link."))


def validate_doctype(doctype):
	"""Limit dynamic filing access to the two supported PND forms."""
	if doctype not in ("PND3 Filing", "PND53 Filing"):
		frappe.throw(_("Unsupported PND filing type."))


def find_payment(name):
	"""Find the filing that owns this payment link."""
	for doctype in ("PND3 Filing", "PND53 Filing"):
		for field in ("payment_journal_entry", "pending_payment_journal_entry"):
			filing = frappe.db.get_value(doctype, {field: name}, "name")
			if filing:
				return doctype, filing
	return None, None


def update_payment_status(doc, method=None):
	"""Derive payment status after Journal Entry submission or cancellation."""
	doctype, name = find_payment(doc.name)
	if name:
		filing = frappe.get_doc(doctype, name, for_update=True)
		filing.db_set("payment_status", {0: "Draft", 1: "Paid", 2: "Cancelled"}[doc.docstatus])


def before_cancel_liability(doc, method=None):
	"""Reverse submitted payments before reversing their posted liability."""
	if doc.custom_reference_doctype not in ("PND3 Filing", "PND53 Filing"):
		return
	filing = frappe.get_doc(doc.custom_reference_doctype, doc.custom_reference_doc, for_update=True)
	before_cancel_filing(filing)


def update_payment_link(doc):
	"""Expose the payment link only after successful Journal Entry submission."""
	doctype, name = find_payment(doc.name)
	if name and doc.docstatus == 1:
		filing = frappe.get_doc(doctype, name, for_update=True)
		filing.db_set({"payment_journal_entry": doc.name, "pending_payment_journal_entry": None})
