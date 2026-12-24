from math import isfinite
from typing import ClassVar, Literal

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import flt

from erpnext_thailand_localization.thai_vat.service.journal_entry import validate_journal_vat


class VATEntryController(Document):
	direction: ClassVar[Literal["sales", "purchase"]]

	@property
	def party_type(self) -> Literal["Customer", "Supplier"]:
		return "Customer" if self.direction == "sales" else "Supplier"

	def validate(self):
		previous = self.get_doc_before_save()
		if previous and self.auto_generated != previous.auto_generated:
			frappe.throw(_("Auto Generated cannot be changed."))
		self.validate_generated_details(previous)
		self.validate_account()
		self.validate_amounts()
		self.validate_source()
		self.set_party_details()
		if self.company_tax_address:
			self.validate_company_details()

	def validate_account(self):
		company = frappe.get_cached_doc("Company", self.company)
		account = frappe.get_cached_doc("Account", self.account)
		if self.account != company.get(f"custom_{self.direction}_value_added_tax_account"):
			frappe.throw(_("Select the configured Company VAT account."))
		if account.company != self.company or account.is_group or account.disabled:
			frappe.throw(_("VAT account must be an active ledger account in the selected Company."))
		if account.account_currency != company.default_currency:
			frappe.throw(_("VAT account must use the Company currency."))
		self.company_currency = company.default_currency

	def validate_source(self):
		if self.voucher_type not in (
			"Sales Invoice",
			"Purchase Invoice",
			"Payment Entry",
			"Journal Entry",
		):
			frappe.throw(_("Unsupported VAT source document type."))
		source = frappe.get_doc(self.voucher_type, self.voucher_no, for_update=True)
		source.check_permission("read")
		if source.company != self.company or source.docstatus != 1:
			frappe.throw(_("VAT source must be submitted and belong to the selected Company."))
		for doctype in ("Sales VAT Entry", "Purchase VAT Entry"):
			filters = {
				"voucher_type": self.voucher_type,
				"voucher_no": self.voucher_no,
				"docstatus": ["!=", 2],
			}
			if doctype == self.doctype:
				filters["name"] = ["!=", self.name or ""]
			if frappe.db.exists(doctype, filters):
				frappe.throw(_("An active VAT Entry already exists for this source."))

		self.set_tax_adjustment_details(source)
		if self.voucher_type == "Journal Entry":
			validate_journal_vat(self, source)

	def set_tax_adjustment_details(self, source):
		self.vat_entry_type = "Tax Invoice"
		self.original_document_type = None
		self.original_document = None
		if source.doctype in ("Sales Invoice", "Purchase Invoice") and source.get(
			"custom_is_tax_adjustment_note"
		):
			self.vat_entry_type = source.custom_tax_adjustment_type
			self.original_document_type = source.doctype
			self.original_document = source.custom_tax_adjustment_against

	def validate_generated_details(self, previous):
		if not previous or not previous.auto_generated:
			return
		fields = ("vat_category", "tax_base", "tax_rate", "tax_amount")
		before = [tuple(row.get(field) for field in fields) for row in previous.vat_details]
		after = [tuple(row.get(field) for field in fields) for row in self.vat_details]
		if before != after or any(
			self.get(field) != previous.get(field)
			for field in ("account", "voucher_type", "voucher_no", "company", "party")
		):
			frappe.throw(_("Generated VAT financial details cannot be changed."))

	def validate_amounts(self):
		self.tax_base = self.tax_amount = 0
		for row in self.get("vat_details") or []:
			if not all(isfinite(flt(row.get(field))) for field in ("tax_base", "tax_amount", "tax_rate")):
				frappe.throw(_("VAT amounts must be finite numbers."))
			if row.vat_category not in ("Taxable", "Zero Rated", "Exempt"):
				frappe.throw(_("Select an explicit VAT category."))
			if not flt(row.tax_base) and flt(row.tax_amount):
				frappe.throw(_("Tax base must not be zero when VAT amount is nonzero."))
			if flt(row.tax_base) * flt(row.tax_amount) < 0:
				frappe.throw(_("Tax base and VAT amount must have the same sign."))
			if flt(row.tax_rate) < 0:
				frappe.throw(_("VAT rate must not be negative."))
			if row.vat_category != "Taxable" and (flt(row.tax_amount) or flt(row.tax_rate)):
				frappe.throw(_("Zero-rated and exempt entries must have zero VAT and rate."))
			self.tax_base += flt(row.tax_base)
			self.tax_amount += flt(row.tax_amount)

	def set_party_details(self):
		party = frappe.get_doc(self.party_type, self.party)
		party.check_permission("read")
		previous = self.get_doc_before_save()
		if not previous or previous.party != self.party:
			self.party_name = self.party_name or party.get(f"{self.party_type.lower()}_name")
			self.tax_id = self.tax_id or party.get("tax_id")
			self.branch_code = self.branch_code or party.get("branch_code")

	def before_submit(self):
		self.set_party_details()
		self.validate_company_details()
		self.validate_report_details()

	def before_cancel(self):
		frappe.get_doc(self.doctype, self.name, for_update=True)
		child = "PP30 Purchase Entry" if self.direction == "purchase" else "PP30 Sales Entry"
		rows = frappe.get_all(
			child, filters={"vat_entry": self.name, "parenttype": "PP30 Filing"}, pluck="parent"
		)
		if rows and frappe.db.exists("PP30 Filing", {"name": ["in", rows], "docstatus": 1}):
			frappe.throw(_("Cancel the submitted PP30 before cancelling this VAT Entry."))

	def validate_company_details(self):
		company = frappe.get_doc("Company", self.company)
		company.check_permission("read")
		if company.default_currency != "THB":
			frappe.throw(_("VAT reporting requires Company currency THB."))
		if not self.company_tax_address:
			frappe.throw(_("Select a Company Tax Address before submitting."))
		address = frappe.get_doc("Address", self.company_tax_address)
		address.check_permission("read")
		if not any(row.link_doctype == "Company" and row.link_name == self.company for row in address.links):
			frappe.throw(_("Company Tax Address must belong to the selected Company."))

	def validate_report_details(self):
		date_field = "posting_date" if self.direction == "purchase" else "report_date"
		for field in ("tax_invoice_number", "tax_invoice_date", date_field):
			if not self.get(field):
				frappe.throw(
					_(
						"Tax invoice number, tax invoice date and accounting/reporting date are required before submission."
					)
				)
		if (
			not self.tax_id
			or not self.tax_id.isascii()
			or not self.tax_id.isdigit()
			or len(self.tax_id) != 13
		):
			frappe.throw(_("Tax ID must contain exactly 13 digits."))
		if (
			not self.branch_code
			or not self.branch_code.isascii()
			or not self.branch_code.isdigit()
			or len(self.branch_code) > 5
		):
			frappe.throw(_("Branch Code must contain 1 to 5 digits."))
		if not self.party_name:
			frappe.throw(_("Party Name is required for VAT reporting."))
		self.validate_amounts()
