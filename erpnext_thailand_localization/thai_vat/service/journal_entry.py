import frappe
from frappe import _
from frappe.model.document import Document
from frappe.model.mapper import get_mapped_doc
from frappe.utils import flt


def get_journal_vat(source):
	"""Return the single configured VAT account and its signed company-currency GL amount."""
	if source.docstatus != 1:
		frappe.throw(_("VAT source must be submitted."))
	if source.get("custom_adjustment_reference_doctype") == "Purchase VAT Entry":
		from erpnext_thailand_localization.thai_vat.service.purchase_vat_allocation import (
			is_conversion_journal,
		)

		entry = frappe.get_doc("Purchase VAT Entry", source.custom_adjustment_reference_document)
		if entry.allocate_purchase_vat and is_conversion_journal(source, entry):
			frappe.throw(_("Pending allocation conversion journals cannot create another VAT Entry."))
	if source.get("custom_non_deductible_purchase_vat"):
		frappe.throw(_("Non-deductible VAT journals cannot create another VAT Entry."))
	company = frappe.get_cached_doc("Company", source.company)
	accounts = {row.account for row in source.accounts}
	matches = [
		(direction, company.get(f"custom_{direction}_value_added_tax_account"))
		for direction in ("sales", "purchase")
		if company.get(f"custom_{direction}_value_added_tax_account")
		and company.get(f"custom_{direction}_value_added_tax_account") in accounts
	]
	if len(matches) > 1:
		frappe.throw(_("Only Journal Entries with one configured VAT account are supported."))
	if not matches:
		frappe.throw(_("Journal Entry must contain a configured Company VAT account."))
	direction, account = matches[0]
	gl = frappe.qb.DocType("GL Entry")
	rows = (
		frappe.qb.from_(gl)
		.select(gl.debit, gl.credit)
		.where(
			(gl.voucher_type == "Journal Entry")
			& (gl.voucher_no == source.name)
			& (gl.company == source.company)
			& (gl.account == account)
			& (gl.is_cancelled == 0)
		)
	).run(as_dict=True)
	if not rows:
		frappe.throw(_("Journal Entry must have a non-cancelled VAT ledger entry."))
	amount = sum(flt(row.debit) - flt(row.credit) for row in rows)
	if direction == "sales":
		amount = -amount
	if not amount:
		frappe.throw(_("Journal Entry VAT ledger amount must not be zero."))
	return direction, account, amount


def validate_journal_vat(entry, source):
	"""Limit one manual VAT entry to the signed amount already posted in GL."""
	direction, account, amount = get_journal_vat(source)
	if entry.direction != direction or entry.account != account:
		frappe.throw(_("VAT Entry type and account must match the Journal Entry VAT account."))
	precision = entry.precision("tax_amount")
	tax = flt(entry.tax_amount, precision)
	amount = flt(amount, precision)
	if tax * amount < 0:
		frappe.throw(_("VAT amount must have the same sign as the Journal Entry VAT amount."))
	if abs(tax) > abs(amount):
		frappe.throw(_("VAT amount must not exceed the Journal Entry VAT amount."))


@frappe.whitelist()
def make_vat_entry(source_name: str, target_doc: str | Document | None = None):
	"""Open an unsaved VAT entry; leave party and financial details for manual input."""
	source = frappe.get_doc("Journal Entry", source_name, for_update=True)
	source.check_permission("read")
	direction, account, _amount = get_journal_vat(source)
	for doctype in ("Sales VAT Entry", "Purchase VAT Entry"):
		if frappe.db.exists(
			doctype,
			{"voucher_type": "Journal Entry", "voucher_no": source.name, "docstatus": ["!=", 2]},
		):
			frappe.throw(_("An active VAT Entry already exists for this source."))

	def set_target_values(source, target):
		if target.doctype != f"{direction.title()} VAT Entry":
			frappe.throw(_("VAT Entry type and account must match the Journal Entry VAT account."))
		target.account = account
		target.voucher_type = "Journal Entry"
		target.voucher_no = source.name
		target.auto_generated = 0
		target.validate_account()

	return get_mapped_doc(
		"Journal Entry",
		source_name,
		{
			"Journal Entry": {
				"doctype": f"{direction.title()} VAT Entry",
				"field_map": {"posting_date": "posting_date" if direction == "purchase" else "report_date"},
				"field_no_map": [
					"naming_series",
					"amended_from",
					"remarks",
					"pending_allocation_account",
					"allocate_purchase_vat",
				],
			}
		},
		target_doc,
		set_target_values,
	)


def before_cancel(doc, method=None):
	"""Keep the source locked until all linked VAT entries are cancelled."""
	frappe.get_doc("Journal Entry", doc.name, for_update=True)
	for doctype in ("Sales VAT Entry", "Purchase VAT Entry"):
		if frappe.db.exists(
			doctype,
			{"voucher_type": "Journal Entry", "voucher_no": doc.name, "docstatus": ["!=", 2]},
		):
			frappe.throw(_("Cancel the linked VAT Entry before cancelling this Journal Entry."))
