import frappe
from frappe import _
from frappe.utils import getdate, now_datetime, nowdate

from erpnext_thailand_localization.service.monthly_filing import validate_filing_reference
from erpnext_thailand_localization.thai_vat.service.reverse_vat import amount
from erpnext_thailand_localization.thai_wht.service import pnd_payment


def get_status(doc):
	"""Use PP30 completion rules for both PND forms without changing docstatus."""
	if doc.docstatus == 2:
		return "Cancelled"
	if doc.docstatus == 0:
		return "Draft"
	if (
		doc.payment_journal_entry
		and frappe.db.get_value("Journal Entry", doc.payment_journal_entry, "docstatus") == 1
	):
		return "Complete (Paid)"
	if doc.get("no_payment_confirmed_on"):
		return "Complete (No-Payment)"
	return "Submitted"


def update_status(doc):
	"""Persist a derived status within the current transaction."""
	doc.filing_status = get_status(doc)
	doc.db_set("filing_status", doc.filing_status, update_modified=False)


def validate_completion_fields(doc):
	"""Keep confirmation fields under the audited completion actions."""
	previous = doc.get_doc_before_save()
	fields = (
		"filing_status",
		"no_payment_confirmed_on",
		"no_payment_confirmed_by",
		"completion_date",
		"completion_note",
	)
	if previous and any(doc.get(field) != previous.get(field) for field in fields):
		frappe.throw(_("Use the filing completion actions to change completion details."))
	if not previous:
		for field in fields[1:]:
			doc.set(field, None)


@frappe.whitelist()
def complete_no_payment(doctype: str, name: str, confirmation_date: str, note: str):
	"""Record confirmation only when no amount remains payable."""
	pnd_payment.validate_doctype(doctype)
	doc = frappe.get_doc(doctype, name, for_update=True)
	doc.check_permission("submit")
	validate_filing_reference(doc)
	if doc.docstatus != 1 or get_status(doc) != "Submitted":
		frappe.throw(_("Only a submitted, incomplete filing can be completed without payment."))
	payable_fields = ("total_tax_amount", "surcharge_amount", "grand_total")
	if any(amount(doc.get(field)) > 0 for field in payable_fields):
		frappe.throw(_("No-payment completion requires no tax or surcharge payable."))
	if not confirmation_date or not note or not note.strip():
		frappe.throw(_("Enter a confirmation date and a confirmation reference or note."))
	date = getdate(confirmation_date)
	if date < getdate(doc.filed_date or doc.tax_period) or date > getdate(nowdate()):
		frappe.throw(_("Confirmation date must be between the filing date and today."))
	doc.db_set(
		{
			"completion_date": date,
			"completion_note": note.strip(),
			"no_payment_confirmed_on": now_datetime(),
			"no_payment_confirmed_by": frappe.session.user,
		}
	)
	update_status(doc)
	doc.add_comment(
		"Info", _("Confirmed complete without payment: {0}").format(frappe.utils.escape_html(note.strip()))
	)


@frappe.whitelist()
def undo_no_payment_completion(doctype: str, name: str, reason: str):
	"""Return a no-payment completion to submitted with an audit reason."""
	pnd_payment.validate_doctype(doctype)
	doc = frappe.get_doc(doctype, name, for_update=True)
	doc.check_permission("submit")
	if doc.docstatus != 1 or get_status(doc) != "Complete (No-Payment)":
		frappe.throw(_("Only a no-payment completion can be undone."))
	if not reason or not reason.strip():
		frappe.throw(_("Enter a reason to undo completion."))
	doc.db_set(
		{
			"completion_date": None,
			"completion_note": None,
			"no_payment_confirmed_on": None,
			"no_payment_confirmed_by": None,
		}
	)
	update_status(doc)
	doc.add_comment(
		"Info", _("No-payment completion undone: {0}").format(frappe.utils.escape_html(reason.strip()))
	)


def update_payment_status(doc):
	"""Refresh the linked filing after payment submission or cancellation."""
	doctype, name = pnd_payment.find_payment(doc.name)
	if name:
		update_status(frappe.get_doc(doctype, name, for_update=True))
