import frappe
from frappe import _
from frappe.utils import flt

from erpnext_thailand_localization.mixins.document_mixin import DocumentMixin
from erpnext_thailand_localization.thai_wht.service.payment_entry import make_withholding_tax_entry


class PaymentEntryWHTMixin(DocumentMixin):
	def validate(self):
		self.validate_tax_payment_condition()
		super().validate()

	def validate_tax_payment_condition(self):
		"""Reject stale WHT rows and synchronize the payer-funded accounting row."""
		from erpnext_thailand_localization.thai_wht.service.withholding_tax import (
			calculate_tax_payment,
			get_payer_borne_tax_deductions,
		)

		condition = self.get("custom_tax_payment_condition") or "Withheld"
		rows = [row for row in self.deductions if row.get("custom_is_withholding_tax_entry")]
		for row in rows:
			if (row.get("custom_tax_payment_condition") or "Withheld") != condition:
				frappe.throw(_("Tax payment condition changed. Get Withholding Tax from References again."))
			agreed = row.get("custom_agreed_income")
			if agreed is None or (not agreed and condition == "Withheld"):
				agreed = row.custom_base_amount
			result = calculate_tax_payment(
				agreed, row.custom_tax_rate, condition, self.precision("amount", "deductions")
			)
			if (
				flt(row.amount) != result.wht_amount * (-1 if self.payment_type == "Pay" else 1)
				or flt(row.custom_base_amount) != result.taxable_income
				or flt(row.get("custom_payer_borne_tax")) != result.payer_borne_tax
			):
				frappe.throw(_("WHT amounts changed. Get Withholding Tax from References again."))
		self.set("deductions", [row for row in self.deductions if not row.get("custom_is_payer_borne_tax")])
		for adjustment in get_payer_borne_tax_deductions(self, rows):
			self.append("deductions", adjustment)

	def on_submit(self):
		super().on_submit()
		self.create_withholding_tax_entry()

	def before_cancel(self):
		super().before_cancel()
		self.cancel_withholding_tax_entries()

	def cancel_withholding_tax_entries(self):
		"""Cancel linked certificates only when this payment is their sole source."""
		rows = frappe.get_all(
			"Withholding Tax Entry Item",
			filters={
				"reference_doc_doctype": "Payment Entry",
				"reference_doc": self.name,
				"parenttype": ["in", ["Sales WHT Entry", "Purchase WHT Entry"]],
				"docstatus": 1,
			},
			fields=["parent", "parenttype"],
			distinct=True,
		)
		for row in rows:
			entry = frappe.get_doc(row.parenttype, row.parent, for_update=True)
			if any(
				item.reference_doc_doctype != "Payment Entry" or item.reference_doc != self.name
				for item in entry.items
			):
				frappe.throw(
					_(
						"Cancel WHT Entry {0} before cancelling this payment because it includes other sources."
					).format(frappe.bold(entry.name))
				)
			entry.cancel()

	def create_withholding_tax_entry(self):
		"""Create a submitted certificate from eligible, unclaimed payment deductions."""
		if self.docstatus != 1 or any(frappe.get_hooks("disable_auto_wht_entry")):
			return
		if (self.payment_type, self.party_type) not in (("Receive", "Customer"), ("Pay", "Supplier")):
			return
		if not any(
			row.custom_is_withholding_tax_entry
			and row.custom_income_type
			and flt(row.custom_base_amount) > 0
			and flt(row.custom_tax_rate) > 0
			for row in self.deductions
		):
			return

		sales = self.payment_type == "Receive"
		entry = make_withholding_tax_entry(
			source_name=self.name,
			target_doctype="Sales WHT Entry" if sales else "Purchase WHT Entry",
			payment_type=self.payment_type,
			party_type=self.party_type,
			party_field="customer" if sales else "supplier",
			address_field="customer_address" if sales else "supplier_address",
		)
		if entry.items:
			entry.insert()
			entry.submit()
