from abc import abstractmethod

import frappe
from frappe.contacts.doctype.address.address import get_default_address
from frappe.utils import getdate

from erpnext_thailand_localization.data.abc import BaseImporter, Report


class SetupTransactions(BaseImporter):
	def __init__(self, *, company: str):
		super().__init__()
		self.company = company

	def make(self) -> Report:
		self.company_address = get_default_address("Company", self.company)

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

	def get_leaf_account(self, root_type: str, account_type: str | None = None) -> str:
		filters = {
			"company": self.company,
			"root_type": root_type,
			"is_group": 0,
			"disabled": 0,
		}
		if account_type:
			filters["account_type"] = account_type

		account = frappe.db.get_value("Account", filters, "name", order_by="lft asc")
		if not account and account_type:
			filters.pop("account_type")
			account = frappe.db.get_value("Account", filters, "name", order_by="lft asc")
		if not account:
			frappe.throw(f"No active {root_type} account exists for Company {self.company}.")
		return account

	def get_company_account(self, default_field: str, root_type: str, account_type: str) -> str:
		account = frappe.get_cached_value("Company", self.company, default_field)
		if account and not frappe.get_cached_value("Account", account, "is_group"):
			return account
		return self.get_leaf_account(root_type, account_type)
