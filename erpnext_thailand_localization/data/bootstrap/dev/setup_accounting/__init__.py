import frappe

from erpnext_thailand_localization.data.bootstrap.abc.setup_accounting import SetupAccounting


class SetupAccountingDev(SetupAccounting):
	def __init__(self):
		super().__init__(company="Dunder Mifflin", company_abbr="DM")

	def make_account(self) -> None:
		self.make_from_csv(
			"Account",
			"Account.csv",
			mode="insert_named",
			replacements={
				"asset_root": self.get_root_account("Asset"),
				"liability_root": self.get_root_account("Liability"),
			},
		)

	def update_company(self) -> None:
		company = frappe.get_doc("Company", self.company)
		company.update(
			{
				"tax_id": "0105555000001",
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
