from datetime import date

import frappe
from frappe import _
from frappe.utils import getdate

from erpnext_thailand_localization.mixins.document_mixin import DocumentMixin
from erpnext_thailand_localization.thai_vat.service import tax_adjustment, vat_source
from erpnext_thailand_localization.thai_vat.service.purchase_vat import get_purchase_vat_rows
from erpnext_thailand_localization.thai_vat.service.vat_entry import create_entries


class PurchaseInvoiceVATMixin(DocumentMixin):
	def before_validate(self):
		super().before_validate()
		tax_adjustment.set_adjustment_flags(self)

	def validate(self):
		super().validate()
		tax_adjustment.validate_adjustment(self)

	def on_submit(self):
		super().on_submit()
		vat_source.on_submit(self)

	def before_cancel(self):
		super().before_cancel()
		vat_source.before_cancel(self)

	def onload(self):
		super().onload()
		self.set_vat_flags()

	def before_submit(self):
		super().before_submit()
		self.validate_vat_invoice_details()
		from erpnext_thailand_localization.thai_vat.service.purchase_vat_allocation import validate_invoice

		validate_invoice(self)

	def validate_vat_invoice_details(self):
		"""Require supplier tax details only when submitting a normal VAT template."""
		company = frappe.get_cached_doc("Company", self.company)
		from erpnext_thailand_localization.thai_vat.service.purchase_vat_allocation import get_templates

		templates = {
			row.tax_template for row in company.get("custom_purchase_vat_templates") or []
		} | get_templates(company)
		if self.taxes_and_charges in templates and not all(
			self.get(field) for field in ("bill_no", "bill_date")
		):
			frappe.throw(_("Supplier Invoice No and Supplier Invoice Date are required before submission."))

	def set_vat_flags(self):
		"""Set tax invoice action and field-lock flags for submitted invoices."""
		if self.docstatus == 1:
			company = frappe.get_cached_doc("Company", self.company)
			self.set_onload(
				"enable_purchase_vat_pending_allocation",
				bool(company.get("custom_enable_purchase_vat_pending_allocation")),
			)
			account = company.get("custom_undue_purchase_value_added_tax_account")
			templates = {
				row.tax_template
				for row in company.get("custom_undue_purchase_value_added_tax_templates") or []
			}
			has_purchase_vat_entry = bool(
				frappe.db.exists(
					"Purchase VAT Entry",
					{"voucher_type": self.doctype, "voucher_no": self.name, "docstatus": ["!=", 2]},
				)
			)
			self.set_onload("has_purchase_vat_entry", has_purchase_vat_entry)
			self.set_onload(
				"can_create_tax_invoice",
				self.taxes_and_charges in templates
				and bool(account and any(row.account_head == account for row in self.taxes))
				and not any(frappe.get_hooks("disable_purchase_undue_vat"))
				and not has_purchase_vat_entry,
			)

	def before_update_after_submit(self):
		super().before_update_after_submit()
		previous = self.get_doc_before_save()
		if (
			previous
			and any(
				self.get(field) != previous.get(field)
				for field in ("bill_no", "bill_date", "custom_vat_posting_date")
			)
			and frappe.db.exists(
				"Purchase VAT Entry",
				{"voucher_type": self.doctype, "voucher_no": self.name, "docstatus": ["!=", 2]},
			)
		):
			frappe.throw(_("Cancel and amend the Purchase Invoice to change recognized tax invoice details."))

	@frappe.whitelist()
	def create_purchase_vat_entry(
		self,
		tax_invoice_number: str,
		tax_invoice_date: str | date,
		tax_posting_date: str | date,
		allocate_purchase_vat: bool = False,
	):
		"""Recognize undue purchase VAT only through the explicit tax invoice action."""
		if any(frappe.get_hooks("disable_purchase_undue_vat")):
			frappe.throw(_("Purchase undue VAT is disabled."))
		self.check_permission("write")
		# Reload under the source lock to serialize requests and reject stale form data.
		invoice = frappe.get_doc(self.doctype, self.name, for_update=True)
		invoice.check_permission("write")
		if invoice.docstatus != 1:
			frappe.throw(_("Tax Invoice requires a submitted Purchase Invoice."))
		if frappe.db.exists(
			"Purchase VAT Entry",
			{"voucher_type": invoice.doctype, "voucher_no": invoice.name, "docstatus": ["!=", 2]},
		):
			frappe.throw(_("A Purchase VAT Entry already exists for this invoice."))
		if not tax_invoice_number or not tax_invoice_date or not tax_posting_date:
			frappe.throw(_("Tax Invoice No, Tax Invoice Date and Tax Posting Date are required."))
		if (invoice.bill_no and invoice.bill_no != tax_invoice_number) or (
			invoice.bill_date and getdate(invoice.bill_date) != getdate(tax_invoice_date)
		):
			frappe.throw(_("Tax invoice details must match the supplier invoice number and date."))
		company = frappe.get_cached_doc("Company", invoice.company)
		templates = {
			row.tax_template for row in company.get("custom_undue_purchase_value_added_tax_templates") or []
		}
		if invoice.taxes_and_charges not in templates:
			frappe.throw(_("Select a configured Undue Purchase VAT template to create a Purchase VAT Entry."))
		account = company.get("custom_undue_purchase_value_added_tax_account")
		taxes = [row for row in invoice.taxes if account and row.account_head == account]
		if not taxes:
			frappe.throw(_("Tax Invoice requires purchase undue VAT on the invoice."))
		if getdate(tax_posting_date) < getdate(tax_invoice_date):
			frappe.throw(_("Posting Date must be on or after Tax Invoice Date."))
		invoice.bill_no = invoice.bill_no or tax_invoice_number
		invoice.bill_date = invoice.bill_date or tax_invoice_date
		invoice.custom_vat_posting_date = tax_posting_date
		invoice.save()
		rows = get_purchase_vat_rows(
			invoice,
			taxes,
			tax_invoice_number=invoice.bill_no,
			tax_invoice_date=invoice.bill_date,
			posting_date=invoice.get("custom_vat_posting_date") or invoice.bill_date,
		)
		branch_code = None
		if invoice.get("supplier_address"):
			branch_code = frappe.get_cached_value("Address", invoice.supplier_address, "custom_branch_code")
		from frappe.utils import cint

		from erpnext_thailand_localization.thai_vat.service.purchase_vat_allocation import get_pending_account

		allocate_purchase_vat = bool(cint(allocate_purchase_vat))
		pending = get_pending_account(company) if allocate_purchase_vat else None
		entries = create_entries(
			invoice.doctype,
			invoice.name,
			[
				{
					key: row[key]
					for key in ("field_name", "row_name", "vat_category", "rate", "tax_base", "tax_amount")
				}
				for row in rows
			],
			direction="Purchase",
			party=invoice.supplier,
			party_name=invoice.get("supplier_name"),
			tax_id=invoice.get("tax_id"),
			branch_code=branch_code,
			company_tax_address=invoice.get("billing_address"),
			tax_invoice_number=invoice.bill_no,
			tax_invoice_date=invoice.bill_date,
			posting_date=invoice.custom_vat_posting_date,
			undue_vat_account=account,
			allocate_purchase_vat=allocate_purchase_vat,
			pending_allocation_account=pending,
			conversion_cost_center=taxes[0].get("cost_center") or invoice.get("cost_center"),
		)
		if not entries:
			frappe.throw(_("No purchase undue VAT amount is available to convert."))
		return [entry.name for entry in entries]
