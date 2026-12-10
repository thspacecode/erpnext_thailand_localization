import frappe

from erpnext_thailand_localization.data.bootstrap.abc.setup_master_data import SetupMasterData


class SetupMasterDataDev(SetupMasterData):
	def make_customer(self) -> None:
		self.make_from_csv("Customer", "Customer.csv", mode="insert_named")

	def make_supplier(self) -> None:
		self.make_from_csv("Supplier", "Supplier.csv", mode="insert_named")

	def set_thai_localization_settings(self) -> None:
		settings = frappe.get_doc("Thai Localization Settings")
		settings.revenue_department = "Revenue Department"
		settings.save()

	def make_item(self) -> None:
		self.set_service_undue_vat()
		self.make_from_csv("Item", "Item.csv", mode="insert_named")

	def set_service_undue_vat(self) -> None:
		"""Allow service Items to inherit undue VAT in both directions."""
		group = frappe.get_doc("Item Group", "Services")
		group.custom_allow_undue_sales_value_added_tax = "Allow"
		group.save()

	def make_party_addresses(self) -> None:
		self.make_from_csv("Address", "Address.csv", mode="insert_named")
