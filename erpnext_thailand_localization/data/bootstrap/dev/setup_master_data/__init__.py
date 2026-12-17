import frappe

from erpnext_thailand_localization.data.bootstrap.abc.setup_master_data import SetupMasterData
from erpnext_thailand_localization.tests.factories import CompanyAddressFactory


class SetupMasterDataDev(SetupMasterData):
	def make_customer(self) -> None:
		self.make_from_csv("Customer", "Customer.csv", mode="insert_named")

	def make_supplier(self) -> None:
		self.make_from_csv("Supplier", "Supplier.csv", mode="insert_named")

	def make_item(self) -> None:
		self.make_from_csv("Item", "Item.csv", mode="insert_named")

	def make_party_addresses(self) -> None:
		self.make_from_csv("Address", "Address.csv", mode="insert_named")

	def set_company_detailed_address(self) -> None:
		detailed = frappe.get_doc(
			{
				"doctype": "Detailed Thai Address",
				"house_number": "1725",
				"road": "Slough Avenue",
				"subdistrict": "วัดราชบพิธ",
				"district": "พระนคร",
				"province": "กรุงเทพมหานคร",
				"postal_code": "10200",
			}
		).insert()
		self.record_change("created", detailed.doctype, detailed.name)
		address = CompanyAddressFactory.create(
			address_title="Dunder Mifflin",
			is_primary_address=1,
			custom_branch_code="00000",
			custom_detailed_thai_address=detailed.name,
			custom_managed_by_detailed_thai_address=1,
		)
		self.record_change("created", address.doctype, address.name)

	def set_item_tax_exempt(self) -> None:
		item = frappe.get_doc("Item", "DELIVERY-SERVICE")
		item.append("taxes", {"item_tax_template": "VAT Exempt - DM"})
		item.save()
		self.record_change("updated", item.doctype, item.name)
