# Copyright (c) 2026, SpaceCode Co., Ltd. and contributors
# For license information, please see license.txt
import frappe
from erpnext.accounts.general_ledger import make_gl_entries, make_reverse_gl_entries
from frappe import _
from frappe.utils import flt, getdate

from erpnext_thailand_localization.thai_vat.controllers.vat_entry_controller import VATEntryController
from erpnext_thailand_localization.thai_vat.service import vat_source
from erpnext_thailand_localization.thai_vat.service.purchase_vat import get_purchase_vat_rows
from erpnext_thailand_localization.thai_vat.service.vat_entry import group_rows


class PurchaseVATEntry(VATEntryController):
	# begin: auto-generated types
	# This code is auto-generated. Do not modify anything in this block.

	from typing import TYPE_CHECKING

	if TYPE_CHECKING:
		from frappe.types import DF

		from erpnext_thailand_localization.thai_vat.doctype.vat_entry_detail.vat_entry_detail import (
			VATEntryDetail,
		)

		account: DF.Link
		allocate_purchase_vat: DF.Check
		amended_from: DF.Link | None
		auto_generated: DF.Check
		branch_code: DF.Data | None
		company: DF.Link
		company_currency: DF.Link | None
		company_tax_address: DF.Link | None
		conversion_cost_center: DF.Link | None
		expense_allowed: DF.Check
		filing_status: DF.Literal["Submitted", "Filed", "Non-Deductible"]
		naming_series: DF.Literal["PVAT-.YYYY.-.#####"]
		non_deductible: DF.Check
		original_document: DF.DynamicLink | None
		original_document_type: DF.Link | None
		party: DF.Link
		party_name: DF.Data | None
		pending_allocation_account: DF.Link | None
		posting_date: DF.Date
		remarks: DF.SmallText | None
		supplier_tax_address: DF.Link | None
		tax_amount: DF.Currency
		tax_base: DF.Currency
		tax_id: DF.Data | None
		tax_invoice_attachment: DF.Attach | None
		tax_invoice_date: DF.Date | None
		tax_invoice_number: DF.Data | None
		undue_vat_account: DF.Link | None
		vat_details: DF.Table[VATEntryDetail]
		vat_entry_type: DF.Literal["Tax Invoice", "Credit Note", "Debit Note"]
		voucher_no: DF.DynamicLink
		voucher_type: DF.Link
	# end: auto-generated types

	direction = "purchase"

	def validate(self):
		super().validate()
		if self.is_new() and (self.non_deductible or self.expense_allowed):
			frappe.throw(_("Use Mark as Non-Deductible on a submitted Purchase VAT Entry."))
		self.validate_supplier_tax_address()
		self.validate_unique_tax_invoice()
		self.validate_posting_date()
		self.validate_conversion()
		from erpnext_thailand_localization.thai_vat.service.purchase_vat_allocation import validate_entry

		validate_entry(self)

	def validate_supplier_tax_address(self):
		"""Snapshot the invoice tax address and require it to belong to the supplier."""
		previous = self.get_doc_before_save()
		if self.voucher_type == "Purchase Invoice":
			invoice = frappe.get_doc("Purchase Invoice", self.voucher_no)
			if invoice.supplier != self.party:
				frappe.throw(_("Supplier must match the source Purchase Invoice."))
			if not previous or not previous.supplier_tax_address:
				if self.supplier_tax_address and self.supplier_tax_address != invoice.supplier_address:
					frappe.throw(_("Supplier Tax Address must match the source Purchase Invoice."))
				self.supplier_tax_address = invoice.supplier_address
		if previous and previous.supplier_tax_address != self.supplier_tax_address:
			if previous.supplier_tax_address and (previous.auto_generated or previous.docstatus == 1):
				frappe.throw(_("Cancel and amend the Purchase VAT Entry to change Supplier Tax Address."))
		if not self.supplier_tax_address:
			return
		address = frappe.get_doc("Address", self.supplier_tax_address)
		address.check_permission("read")
		if not any(row.link_doctype == "Supplier" and row.link_name == self.party for row in address.links):
			frappe.throw(_("Supplier Tax Address must belong to the selected Supplier."))

	def validate_unique_tax_invoice(self):
		"""Serialize supplier checks and reject active duplicate invoices across companies."""
		if self.docstatus == 2 or not all((self.party, self.supplier_tax_address, self.tax_invoice_number)):
			return
		frappe.get_doc("Supplier", self.party, for_update=True)
		if frappe.db.get_value(
			"Purchase VAT Entry",
			{
				"party": self.party,
				"supplier_tax_address": self.supplier_tax_address,
				"tax_invoice_number": self.tax_invoice_number,
				"docstatus": ["!=", 2],
				"name": ["!=", self.name or ""],
			},
			"name",
			for_update=True,
		):
			frappe.throw(_("Tax Invoice Number already exists for this Supplier and Supplier Tax Address."))

	def before_submit(self):
		super().before_submit()
		if not self.supplier_tax_address:
			frappe.throw(_("Select a Supplier Tax Address before submitting."))
		self.validate_unique_tax_invoice()

	def onload(self):
		from erpnext_thailand_localization.thai_vat.service.purchase_vat_allocation import is_filed

		self.set_onload("is_filed", is_filed(self.name) if not self.is_new() else False)
		company = frappe.get_cached_doc("Company", self.company) if self.company else None
		self.set_onload(
			"enable_purchase_vat_pending_allocation",
			bool(company and company.get("custom_enable_purchase_vat_pending_allocation")),
		)

	def before_update_after_submit(self):
		previous = self.get_doc_before_save()
		if previous and any(
			self.get(field) != previous.get(field)
			for field in (
				"non_deductible",
				"expense_allowed",
				"allocate_purchase_vat",
				"pending_allocation_account",
			)
		):
			frappe.throw(_("Use the VAT actions to change allocation or non-deductible details."))

	def validate_account(self):
		if self.allocate_purchase_vat and self.account == self.pending_allocation_account:
			from erpnext_thailand_localization.thai_vat.service.purchase_vat_allocation import (
				get_pending_account,
			)

			company = frappe.get_cached_doc("Company", self.company)
			pending = get_pending_account(company)
			if self.account != pending:
				frappe.throw(_("Select the configured pending allocation account."))
			self.company_currency = company.default_currency
			return
		super().validate_account()

	def validate_posting_date(self):
		"""Keep VAT accounting dates valid and tied to their posting source."""
		if (
			self.posting_date
			and self.tax_invoice_date
			and getdate(self.posting_date) < getdate(self.tax_invoice_date)
		):
			frappe.throw(_("Posting Date must be on or after Tax Invoice Date."))
		previous = self.get_doc_before_save()
		if (
			previous
			and (previous.docstatus == 1 or previous.auto_generated)
			and getdate(self.posting_date) != getdate(previous.posting_date)
		):
			frappe.throw(_("Cancel and amend the Purchase VAT Entry to change Posting Date."))
		if self.voucher_type == "Purchase Invoice":
			invoice = frappe.get_doc("Purchase Invoice", self.voucher_no)
			expected = invoice.custom_vat_posting_date if self.undue_vat_account else invoice.posting_date
			if self.posting_date and expected and getdate(self.posting_date) != getdate(expected):
				frappe.throw(_("Posting Date must match the source VAT accounting date."))

	def validate_conversion(self):
		"""Tie conversion amounts and accounts to the submitted source tax rows."""
		previous = self.get_doc_before_save()
		if (
			previous
			and previous.undue_vat_account
			and (
				getdate(self.tax_invoice_date) != getdate(previous.tax_invoice_date)
				or any(
					self.get(field) != previous.get(field)
					for field in (
						"undue_vat_account",
						"account",
						"conversion_cost_center",
						"tax_base",
						"tax_amount",
						"voucher_type",
						"voucher_no",
						"party",
						"tax_invoice_number",
					)
				)
			)
		):
			frappe.throw(_("Generated purchase VAT conversion details cannot be changed."))
		if not self.undue_vat_account:
			return
		if self.voucher_type != "Purchase Invoice" or not self.auto_generated:
			frappe.throw(_("Purchase VAT conversion requires a generated Purchase Invoice source."))
		invoice = frappe.get_doc(self.voucher_type, self.voucher_no, for_update=True)
		if (
			self.party != invoice.supplier
			or self.tax_invoice_number != invoice.bill_no
			or not self.tax_invoice_date
			or getdate(self.tax_invoice_date) != getdate(invoice.bill_date)
		):
			frappe.throw(_("Purchase VAT conversion tax invoice details must match the source invoice."))
		company = frappe.get_cached_doc("Company", self.company)
		if self.undue_vat_account != company.custom_undue_purchase_value_added_tax_account:
			frappe.throw(_("Select the configured Company undue purchase VAT account."))
		account = frappe.get_cached_doc("Account", self.undue_vat_account)
		if (
			account.company != self.company
			or account.is_group
			or account.disabled
			or account.account_currency != company.default_currency
			or self.undue_vat_account == self.account
		):
			frappe.throw(_("Conversion requires a separate active undue VAT account in Company currency."))
		taxes = [row for row in invoice.taxes if row.account_head == self.undue_vat_account]
		rows = get_purchase_vat_rows(
			invoice,
			taxes,
			tax_invoice_number=self.tax_invoice_number,
			tax_invoice_date=self.tax_invoice_date,
			posting_date=self.posting_date,
		)
		expected = sorted(
			(row.vat_category, flt(row.get("rate")), flt(row.tax_base, 2), flt(row.tax_amount, 2))
			for row in group_rows(rows)
		)
		actual = sorted(
			(row.vat_category, flt(row.tax_rate), flt(row.tax_base, 2), flt(row.tax_amount, 2))
			for row in self.vat_details
		)
		if expected != actual or any(
			self.conversion_cost_center != row.get("conversion_cost_center") for row in rows
		):
			frappe.throw(_("Purchase VAT conversion must match the source invoice tax amounts."))

	def on_submit(self):
		"""Post conversion only; ordinary register entries do not create another ledger."""
		if not self.undue_vat_account:
			vat_source.link_purchase_vat_entry(self)
			return
		entries = []
		for account, debit in ((self.account, self.tax_amount), (self.undue_vat_account, -self.tax_amount)):
			entries.append(
				frappe._dict(
					company=self.company,
					posting_date=self.posting_date,
					voucher_type=self.doctype,
					voucher_no=self.name,
					account=account,
					account_currency=self.company_currency,
					debit=max(debit, 0),
					credit=max(-debit, 0),
					debit_in_account_currency=max(debit, 0),
					credit_in_account_currency=max(-debit, 0),
					debit_in_transaction_currency=max(debit, 0),
					credit_in_transaction_currency=max(-debit, 0),
					transaction_currency=self.company_currency,
					transaction_exchange_rate=1,
					cost_center=self.conversion_cost_center,
					remarks=f"Purchase VAT conversion for {self.voucher_no}",
					is_opening="No",
					against=self.undue_vat_account if account == self.account else self.account,
				)
			)
		make_gl_entries(entries, merge_entries=False)
		vat_source.link_purchase_vat_entry(self)

	def on_cancel(self):
		"""Reverse persisted GL, not current Company account settings."""
		if self.undue_vat_account:
			make_reverse_gl_entries(voucher_type=self.doctype, voucher_no=self.name)
			self.ignore_linked_doctypes = ("GL Entry", "Payment Ledger Entry")
		vat_source.clear_purchase_invoice_tax_details(self)
