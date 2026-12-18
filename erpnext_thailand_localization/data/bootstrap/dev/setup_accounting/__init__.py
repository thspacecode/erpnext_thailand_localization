import frappe

from erpnext_thailand_localization.data.bootstrap.abc.setup_accounting import SetupAccounting


class SetupAccountingDev(SetupAccounting):
	def __init__(self):
		super().__init__(company="Dunder Mifflin", company_abbr="DM")

	def insert_missing_accounts(self) -> None:
		self.make_from_csv(
			"Account",
			"Account.csv",
			mode="insert_named",
			replacements={
				"asset_root": self.get_root_account("Asset"),
				"liability_root": self.get_root_account("Liability"),
				"expense_root": self.get_root_account("Expense"),
			},
		)

	def create_tax_template(self) -> None:
		self.delete_tax_templates()
		self.sales_template = self.make_vat_template("Sales", "Output VAT - DM")
		self.zero_sales_template = self.make_vat_template("Sales", "Output VAT - DM", rate=0)
		self.purchase_template = self.make_vat_template("Purchase", "Input VAT - DM")
		self.undue_sales_template = self.make_vat_template("Sales", "Undue Output VAT - DM", undue=True)
		self.undue_purchase_template = self.make_vat_template("Purchase", "Undue Input VAT - DM", undue=True)
		self.make_non_deductible_purchase_tax_template()
		self.make_exempt_item_tax_template()

	def update_company(self) -> None:
		company = frappe.get_doc("Company", self.company)
		company.update(
			{
				"tax_id": "0105555000001",
				"custom_enable_vat": 1,
				"custom_vat_payable_account": "VAT Payable - DM",
				"custom_non_deductible_purchase_vat_account": "Non-claimable VAT Non-deductible Expense - DM",
				"custom_vat_credit_carried_forward_account": "VAT Credit Carried Forward - DM",
				"custom_sales_vat_templates": [
					{"tax_template": self.sales_template.name},
					{"tax_template": self.zero_sales_template.name},
				],
				"custom_purchase_vat_templates": [{"tax_template": self.purchase_template.name}],
				"custom_enable_undue_sales_vat": 1,
				"custom_enable_undue_purchase_vat": 1,
				"custom_undue_sales_value_added_tax_account": "Undue Output VAT - DM",
				"custom_undue_purchase_value_added_tax_account": "Undue Input VAT - DM",
				"custom_undue_sales_value_added_tax_templates": [
					{"tax_template": self.undue_sales_template.name}
				],
				"custom_undue_purchase_value_added_tax_templates": [
					{"tax_template": self.undue_purchase_template.name}
				],
				"custom_enable_combined_vat_filing": 0,
				"custom_sales_value_added_tax_account": "Output VAT - DM",
				"custom_purchase_value_added_tax_account": "Input VAT - DM",
				"custom_thai_withholding_tax_category": "Juristic Person - Domestic",
				"custom_enable_sales_withholding_tax": 1,
				"custom_sales_withholding_tax_account": (
					f"Sales Withholding Tax Receivable - {self.company_abbr}"
				),
				"custom_enable_purchase_withholding_tax": 1,
				"custom_purchase_withholding_tax_pnd3_account": (
					f"Purchase Withholding Tax PND 3 Payable - {self.company_abbr}"
				),
				"custom_purchase_withholding_tax_pnd53_account": (
					f"Purchase Withholding Tax PND 53 Payable - {self.company_abbr}"
				),
			}
		)
		company.save()

	def delete_tax_templates(self) -> None:
		"""Replace setup-wizard templates only for the bootstrap Company."""
		for direction in ("Sales", "Purchase"):
			doctype = f"{direction} Taxes and Charges Template"
			for name in frappe.get_all(doctype, filters={"company": self.company}, pluck="name"):
				frappe.delete_doc(doctype, name)

	def make_vat_template(self, direction: str, account: str, *, undue: bool = False, rate: int = 7):
		return self.insert_record(
			f"{direction} Taxes and Charges Template",
			{
				"title": "Thai Undue VAT" if undue else ("Thai VAT 0%" if rate == 0 else "Thai VAT Regular"),
				"is_default": int(rate == 7 and (undue if direction == "Purchase" else not undue)),
				"company": self.company,
				"taxes": [
					{
						"charge_type": "On Net Total",
						"account_head": account,
						"description": f"VAT {rate}%",
						"rate": rate,
						"add_deduct_tax": "Add",
						"category": "Total",
					}
				],
			},
		)

	def make_non_deductible_purchase_tax_template(self):
		return self.insert_record(
			"Purchase Taxes and Charges Template",
			{
				"title": "Thai Non-Deductible VAT",
				"is_default": 0,
				"company": self.company,
				"taxes": [
					{
						"charge_type": "On Net Total",
						"account_head": "Non-claimable VAT Non-deductible Expense - DM",
						"description": "Non-deductible VAT 7%",
						"rate": 7,
						"add_deduct_tax": "Add",
						"category": "Total",
					}
				],
			},
		)

	def make_exempt_item_tax_template(self):
		self.insert_record(
			"Item Tax Template",
			{
				"title": "VAT Exempt",
				"company": self.company,
				"taxes": [
					{"tax_type": account, "tax_rate": 0, "not_applicable": 1}
					for account in ("Output VAT - DM", "Undue Output VAT - DM")
				],
			},
		)
