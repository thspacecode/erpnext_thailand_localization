from abc import abstractmethod
from typing import TYPE_CHECKING, NotRequired, TypedDict

import frappe
from frappe.contacts.doctype.address.address import get_default_address
from frappe.utils import add_days, add_months, get_first_day, now_datetime

from erpnext_thailand_localization.data.abc import BaseImporter, Report
from erpnext_thailand_localization.thai_wht.override_whitelist_method.get_payment_entry import (
	get_payment_entry,
)

if TYPE_CHECKING:
	from erpnext.accounts.doctype.payment_entry.payment_entry import PaymentEntry
	from erpnext.accounts.doctype.purchase_invoice.purchase_invoice import PurchaseInvoice
	from erpnext.accounts.doctype.sales_invoice.sales_invoice import SalesInvoice
	from frappe.utils import DateTimeLikeObject

	type Invoice = SalesInvoice | PurchaseInvoice


class InvoiceItem(TypedDict):
	item_code: str
	qty: float
	rate: float
	price_list_rate: float
	item_tax_template: NotRequired[str]
	expense_account: NotRequired[str]


class SetupTransaction(BaseImporter):
	"""Share transaction setup and helpers between VAT and WHT bootstrap steps."""

	def __init__(self, *, company: str):
		super().__init__()
		self.company = company
		self.now = now_datetime()
		self.company_address = get_default_address("Company", self.company)

	@abstractmethod
	def make(self) -> Report:
		raise NotImplementedError

	def get_month_date(self, month_offset: int) -> "DateTimeLikeObject":
		return add_days(get_first_day(add_months(self.now, month_offset)), 14)

	@staticmethod
	def invoice_item(item_code: str, rate: float) -> InvoiceItem:
		return {
			"item_code": item_code,
			"qty": 1,
			"rate": rate,
			"price_list_rate": rate,
		}

	def make_payment_entry(
		self,
		invoice: "Invoice",
		posting_date: "DateTimeLikeObject",
	) -> "PaymentEntry":
		payment_entry = get_payment_entry(
			invoice.doctype,
			invoice.name,
			bank_account=self.get_company_account("default_cash_account", "Asset", "Cash"),
			reference_date=posting_date,
		)
		payment_entry.set_posting_time = 1
		payment_entry.posting_date = posting_date
		payment_entry.reference_no = f"MOCK-{invoice.name}"
		payment_entry.reference_date = posting_date
		payment_entry.custom_is_tax_invoice = int(
			invoice.doctype == "Sales Invoice" and invoice.taxes_and_charges == "Thai Undue VAT - DM"
		)
		payment_entry.insert()
		payment_entry.submit()
		self.record_change("created", payment_entry.doctype, payment_entry.name)
		return payment_entry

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
