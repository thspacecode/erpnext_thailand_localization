from abc import abstractmethod

from frappe.utils import getdate

from erpnext_thailand_localization.data.abc import Report
from erpnext_thailand_localization.data.bootstrap.abc.bootstrap_step import BootstrapStep


class SetupTransactions(BootstrapStep):
	def make(self) -> Report:
		self.company_address = self.make_company_address()

		sales_invoices = self.make_sales_invoice()
		for invoice in sales_invoices:
			# Keep Vance Refrigeration as an unpaid sales invoice scenario.
			if invoice.customer == "Vance Refrigeration":
				continue
			payment_entry = self.make_payment_entry(invoice, invoice.posting_date)
			self.make_sales_withholding_tax_entry(invoice, payment_entry)

		purchase_invoices = self.make_purchase_invoice()
		purchase_entries = {}
		for invoice in purchase_invoices:
			# Keep one Aaron Grandy purchase invoice unpaid for payment-entry development.
			if invoice.bill_no == "AG-LEGAL-CONSULTING-UNPAID-001":
				continue
			payment_entry = self.make_payment_entry(invoice, invoice.posting_date)
			purchase_entries[invoice.bill_no] = self.make_purchase_withholding_tax_entry(payment_entry)

		two_months_ago = self.get_month_date(-2)
		period_key = getdate(two_months_ago).strftime("%Y-%m")
		self.make_pnd_filing(
			"PND3 Filing",
			two_months_ago,
			[purchase_entries[f"AG-LEGAL-CONSULTING-{period_key}"]],
		)
		self.make_pnd_filing(
			"PND53 Filing",
			two_months_ago,
			[purchase_entries[f"HPC-DELIVERY-SERVICE-{period_key}"]],
		)

		return self.report

	@abstractmethod
	def make_company_address(self):
		raise NotImplementedError

	@abstractmethod
	def make_sales_invoice(self):
		raise NotImplementedError

	@abstractmethod
	def make_purchase_invoice(self):
		raise NotImplementedError

	@abstractmethod
	def get_month_date(self, month_offset):
		raise NotImplementedError

	@abstractmethod
	def make_pnd_filing(self, doctype, tax_period, sources):
		raise NotImplementedError

	@abstractmethod
	def make_payment_entry(self, invoice, posting_date):
		raise NotImplementedError

	@abstractmethod
	def make_sales_withholding_tax_entry(self, invoice, payment_entry):
		raise NotImplementedError

	@abstractmethod
	def make_purchase_withholding_tax_entry(self, payment_entry):
		raise NotImplementedError
