from abc import abstractmethod

import frappe

from erpnext_thailand_localization.data.abc import BaseImporter


class SetupAccounting(BaseImporter):
	def __init__(self, *, company: str, company_abbr: str):
		super().__init__()
		self.company = company
		self.company_abbr = company_abbr

	def make(self):
		self.insert_missing_accounts()
		self.create_tax_template()
		self.update_company()
		return self.report

	@abstractmethod
	def insert_missing_accounts(self):
		raise NotImplementedError

	@abstractmethod
	def create_tax_template(self):
		raise NotImplementedError

	@abstractmethod
	def update_company(self):
		raise NotImplementedError

	def get_root_account(self, root_type: str) -> str:
		root_accounts = [
			account
			for account in frappe.get_all(
				"Account",
				filters={"company": self.company, "root_type": root_type, "is_group": 1},
				fields=["name", "account_name", "parent_account"],
				order_by="lft asc",
			)
			if not account.parent_account
		]
		if not root_accounts:
			frappe.throw(f"No {root_type} root account exists for Company {self.company}.")

		matching_root = next(
			(account for account in root_accounts if account.account_name == root_type),
			root_accounts[0],
		)
		return matching_root.name
