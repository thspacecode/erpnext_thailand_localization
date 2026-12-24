# Copyright (c) 2026, SpaceCode Co., Ltd. and contributors
# For license information, please see license.txt

import frappe
from erpnext.accounts.general_ledger import make_gl_entries, make_reverse_gl_entries
from frappe import _
from frappe.utils import flt

from erpnext_thailand_localization.thai_vat.controllers.vat_entry_controller import VATEntryController
from erpnext_thailand_localization.thai_vat.service.vat_entry import group_rows


class SalesVATEntry(VATEntryController):
	# begin: auto-generated types
	# This code is auto-generated. Do not modify anything in this block.

	from typing import TYPE_CHECKING

	if TYPE_CHECKING:
		from frappe.types import DF

		from erpnext_thailand_localization.thai_vat.doctype.vat_entry_detail.vat_entry_detail import (
			VATEntryDetail,
		)

		account: DF.Link
		amended_from: DF.Link | None
		auto_generated: DF.Check
		branch_code: DF.Data | None
		company: DF.Link
		company_currency: DF.Link | None
		company_tax_address: DF.Link | None
		filing_status: DF.Literal["Submitted", "Filed"]
		naming_series: DF.Literal["SVAT-.YYYY.-.#####"]
		original_document: DF.DynamicLink | None
		original_document_type: DF.Link | None
		party: DF.Link
		party_name: DF.Data | None
		remarks: DF.SmallText | None
		report_date: DF.Date | None
		tax_amount: DF.Currency
		tax_base: DF.Currency
		tax_id: DF.Data | None
		tax_invoice_date: DF.Date | None
		tax_invoice_number: DF.Data | None
		vat_details: DF.Table[VATEntryDetail]
		vat_entry_type: DF.Literal["Tax Invoice", "Credit Note", "Debit Note"]
		voucher_no: DF.DynamicLink
		voucher_type: DF.Link
	# end: auto-generated types

	direction = "sales"

	def validate(self):
		super().validate()
		self.validate_conversion()

	def get_conversion_rows(self):
		"""Use the locked payment snapshot, not current invoice amounts or Company settings."""
		if self.voucher_type != "Payment Entry":
			return []
		payment = frappe.get_doc("Payment Entry", self.voucher_no, for_update=True)
		return payment.get("custom_vat_conversions") or []

	def validate_conversion(self):
		"""Keep generated payment VAT tied to its persisted allocation and balanced conversion."""
		rows = self.get_conversion_rows()
		if not rows:
			return
		payment = frappe.get_doc("Payment Entry", self.voucher_no)
		if not self.auto_generated or not payment.custom_is_tax_invoice or self.party != payment.party:
			frappe.throw(_("Sales VAT conversion requires a generated customer tax-invoice payment source."))
		from erpnext_thailand_localization.thai_vat.service.vat_source import payment_rows

		groups = group_rows(payment_rows(payment))
		expected = sorted(
			(row.vat_category, flt(row.rate), flt(row.tax_base, 2), flt(row.tax_amount, 2)) for row in groups
		)
		actual = sorted(
			(row.vat_category, flt(row.tax_rate), flt(row.tax_base, 2), flt(row.tax_amount, 2))
			for row in self.vat_details
		)
		if actual != expected:
			frappe.throw(_("Sales VAT conversion must match the payment VAT allocation."))
		precision = self.precision("tax_amount")
		vat_rows = [row for row in rows if row.account == self.account]
		if (
			not vat_rows
			or flt(sum(row.credit - row.debit for row in vat_rows), precision)
			!= flt(self.tax_amount, precision)
			or flt(sum(row.tax_base for row in vat_rows), precision) != flt(self.tax_base, precision)
			or flt(sum(row.debit - row.credit for row in rows), precision)
		):
			frappe.throw(_("Sales VAT conversion must match the payment VAT allocation."))
		for row in rows:
			account = frappe.get_cached_doc("Account", row.account)
			if (
				account.company != self.company
				or account.is_group
				or account.disabled
				or account.account_currency != self.company_currency
			):
				frappe.throw(_("Sales VAT conversion requires active Company-currency ledger accounts."))

	def on_submit(self):
		"""Post conversion under the register voucher; legacy payments already own their GL."""
		rows = self.get_conversion_rows()
		if not rows:
			return
		if frappe.db.exists(
			"GL Entry",
			{
				"voucher_type": "Payment Entry",
				"voucher_no": self.voucher_no,
				"account": self.account,
				"is_cancelled": 0,
			},
		):
			return
		entries = []
		for row in rows:
			if not row.debit and not row.credit:
				continue
			entries.append(
				frappe._dict(
					company=self.company,
					posting_date=self.report_date,
					voucher_type=self.doctype,
					voucher_no=self.name,
					account=row.account,
					account_currency=self.company_currency,
					debit=row.debit,
					credit=row.credit,
					debit_in_account_currency=row.debit,
					credit_in_account_currency=row.credit,
					debit_in_transaction_currency=row.debit,
					credit_in_transaction_currency=row.credit,
					transaction_currency=self.company_currency,
					transaction_exchange_rate=1,
					cost_center=row.cost_center,
					remarks=f"Sales VAT conversion for {self.voucher_no}",
					is_opening="No",
					against=row.reference_name,
				)
			)
		make_gl_entries(entries, merge_entries=False)

	def on_cancel(self):
		"""Reverse this voucher's persisted conversion; never reverse legacy payment GL here."""
		if frappe.db.exists(
			"GL Entry", {"voucher_type": self.doctype, "voucher_no": self.name, "is_cancelled": 0}
		):
			make_reverse_gl_entries(voucher_type=self.doctype, voucher_no=self.name)
			self.ignore_linked_doctypes = ("GL Entry", "Payment Ledger Entry")

	@frappe.whitelist()
	def get_accounting_ledger_filters(self):
		"""Open this voucher's GL when present, otherwise open its source ledger."""
		self.check_permission("read")
		if self.is_new() or self.docstatus not in (1, 2):
			frappe.throw(_("Submit the VAT Entry before viewing its accounting ledger."))
		posting_dates = frappe.get_all(
			"GL Entry",
			filters={"voucher_type": self.doctype, "voucher_no": self.name, "company": self.company},
			pluck="posting_date",
		)
		voucher_no = self.name
		show_cancelled = self.docstatus == 2
		if not posting_dates:
			source = frappe.get_doc(self.voucher_type, self.voucher_no)
			source.check_permission("read")
			voucher_no = source.name
			show_cancelled = source.docstatus == 2
			posting_dates = frappe.get_all(
				"GL Entry",
				filters={"voucher_type": source.doctype, "voucher_no": source.name, "company": self.company},
				pluck="posting_date",
			) or [source.posting_date]
		return {
			"voucher_no": voucher_no,
			"company": self.company,
			"from_date": min(posting_dates),
			"to_date": max(posting_dates),
			"categorize_by": "Categorize by Voucher (Consolidated)",
			"show_cancelled_entries": show_cancelled,
			"ignore_prepared_report": True,
		}
