import frappe
from frappe import _
from frappe.utils import flt

from erpnext_thailand_localization.mixins.document_mixin import DocumentMixin
from erpnext_thailand_localization.thai_wht.service.payment_entry import make_withholding_tax_entry


class PaymentEntryWHTMixin(DocumentMixin):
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
