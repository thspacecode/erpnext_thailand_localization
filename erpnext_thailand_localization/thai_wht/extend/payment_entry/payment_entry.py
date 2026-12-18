import frappe
from frappe.utils import flt

from erpnext_thailand_localization.mixins.document_mixin import DocumentMixin
from erpnext_thailand_localization.thai_wht.service.payment_entry import make_withholding_tax_entry


class PaymentEntryWHTMixin(DocumentMixin):
	def on_submit(self):
		super().on_submit()
		self.create_withholding_tax_entry()

	def create_withholding_tax_entry(self):
		"""Create a draft certificate from eligible, unclaimed payment deductions."""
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
