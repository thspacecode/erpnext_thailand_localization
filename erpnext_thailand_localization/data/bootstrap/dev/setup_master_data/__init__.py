from pathlib import Path

import frappe

from erpnext_thailand_localization.data.bootstrap.abc.setup_master_data import SetupMasterData


class SetupMasterDataDev(SetupMasterData):
	data_csv_path = Path(__file__).parent / "assets"

	def make(self):
		self.make_customer()
		self.make_supplier()
		self.set_thai_localization_settings()
		self.make_item()
		self.make_party_addresses()
		return self.report

	def make_customer(self) -> None:
		self.csv_loader("Customer")

	def make_supplier(self) -> None:
		self.csv_loader("Supplier")

	def set_thai_localization_settings(self) -> None:
		settings = frappe.get_doc("Thai Localization Settings")
		settings.revenue_department = "Revenue Department"
		settings.save()

	def make_item(self) -> None:
		self.set_service_undue_vat()
		self.csv_loader("Item")

	def set_service_undue_vat(self) -> None:
		"""Allow service Items to inherit undue VAT in both directions."""
		group = frappe.get_doc("Item Group", "Services")
		group.custom_allow_undue_sales_value_added_tax = "Allow"
		group.save()

	def make_party_addresses(self) -> None:
		self.csv_loader("Address")
